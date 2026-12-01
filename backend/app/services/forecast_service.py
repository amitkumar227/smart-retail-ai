from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
import uuid

import pandas as pd
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.storage import get_storage
from app.models.entities import Alert, Forecast, Inventory, Product, PurchaseOrder, SaleItem
from ml_engine.forecasting import generate_forecasts
from ml_engine.inventory import compute_inventory_recommendation
from ml_engine.training import train_business_forecaster


def run_forecast_and_inventory_refresh(
    db: Session,
    *,
    business_id: uuid.UUID,
    store_id: uuid.UUID,
    horizon_days: int = 7,
) -> dict:
    """Train tenant-isolated forecaster, persist model to MinIO, write Forecasts & Alerts."""
    items = db.execute(
        select(SaleItem).where(SaleItem.business_id == business_id, SaleItem.store_id == store_id)
    ).scalars().all()

    if not items:
        return {
            "status": "no_data",
            "model_name": None,
            "forecast_rows": 0,
            "alerts_generated": 0,
        }

    sales_df = pd.DataFrame(
        [
            {
                "product_id": str(it.product_id),
                "sale_date": it.sale_date,
                "quantity": float(it.quantity),
                "unit_price": float(it.unit_price),
            }
            for it in items
        ]
    )

    bundle = train_business_forecaster(sales_df)

    # Persist trained model artifact to MinIO/S3
    settings = get_settings()
    model_key = f"{business_id}/models/{store_id}/{bundle.model_version}.joblib"
    get_storage().put_bytes(settings.S3_MODELS_BUCKET, model_key, bundle.to_bytes())

    max_hist_date = max(it.sale_date for it in items)
    forecast_start = max_hist_date + timedelta(days=1)
    preds = generate_forecasts(bundle, sales_df, horizon_days=horizon_days, start_date=forecast_start)

    # Replace existing forecasts for this store
    db.execute(delete(Forecast).where(Forecast.business_id == business_id, Forecast.store_id == store_id))

    prod_7d_p50: dict[str, float] = defaultdict(float)
    prod_7d_p90: dict[str, float] = defaultdict(float)

    for idx_row, p in enumerate(preds):
        pid = uuid.UUID(p["product_id"])
        db.add(
            Forecast(
                business_id=business_id,
                store_id=store_id,
                product_id=pid,
                model_name=p["model_name"],
                model_version=p["model_version"],
                horizon_days=p["horizon_days"],
                forecast_date=p["forecast_date"],
                predicted_p50=Decimal(str(p["predicted_p50"])),
                predicted_p90=Decimal(str(p["predicted_p90"])),
                wmape=Decimal(str(p["wmape"])) if p["wmape"] is not None else None,
                mae=Decimal(str(p["mae"])) if p["mae"] is not None else None,
                history_days_used=p["history_days_used"],
                confidence_level=p["confidence_level"],
            )
        )
        if (p["forecast_date"] - forecast_start).days < 7:
            prod_7d_p50[p["product_id"]] += p["predicted_p50"]
            prod_7d_p90[p["product_id"]] += p["predicted_p90"]

    # Refresh inventory reorder points and alerts
    products = {
        p.id: p for p in db.execute(select(Product).where(Product.business_id == business_id)).scalars().all()
    }
    inventories = {
        inv.product_id: inv
        for inv in db.execute(
            select(Inventory).where(Inventory.business_id == business_id, Inventory.store_id == store_id)
        ).scalars().all()
    }
    open_pos = db.execute(
        select(PurchaseOrder).where(
            PurchaseOrder.business_id == business_id,
            PurchaseOrder.store_id == store_id,
            PurchaseOrder.status == "ordered",
        )
    ).scalars().all()
    po_by_prod: dict[uuid.UUID, float] = defaultdict(float)
    for po in open_pos:
        po_by_prod[po.product_id] += float(po.quantity_ordered)

    cutoff_30d = max_hist_date - timedelta(days=30)
    recent_30d_by_prod: dict[uuid.UUID, float] = defaultdict(float)
    for it in items:
        if it.sale_date >= cutoff_30d:
            recent_30d_by_prod[it.product_id] += float(it.quantity)

    # Clear unresolved automated alerts for this store before regenerating
    db.execute(
        delete(Alert).where(
            Alert.business_id == business_id,
            Alert.store_id == store_id,
            Alert.is_resolved.is_(False),
        )
    )

    alerts_count = 0
    for pid, prod in products.items():
        inv = inventories.get(pid)
        if inv is None:
            continue
        rec = compute_inventory_recommendation(
            product_id=str(pid),
            product_name=prod.name,
            current_stock=float(inv.current_stock),
            outstanding_po_qty=po_by_prod.get(pid, 0.0),
            lead_time_days=prod.lead_time_days,
            configured_safety_stock=float(prod.safety_stock),
            forecast_7d_p50=prod_7d_p50.get(str(pid), 0.0),
            forecast_7d_p90=prod_7d_p90.get(str(pid), 0.0),
            recent_30d_units=recent_30d_by_prod.get(pid, 0.0),
        )
        inv.reorder_point = Decimal(str(rec["reorder_point"]))
        if rec["alert_type"] is not None:
            db.add(
                Alert(
                    business_id=business_id,
                    store_id=store_id,
                    product_id=pid,
                    alert_type=rec["alert_type"],
                    severity=rec["severity"],
                    title=f"{prod.name}: {rec['status'].replace('_', ' ').title()}",
                    message=rec["recommendation"],
                )
            )
            alerts_count += 1

    db.flush()
    return {
        "status": "completed",
        "model_name": bundle.model_name,
        "model_version": bundle.model_version,
        "confidence_level": bundle.confidence_level,
        "history_days": bundle.history_days,
        "wmape": bundle.wmape,
        "mae": bundle.mae,
        "forecast_rows": len(preds),
        "alerts_generated": alerts_count,
    }
