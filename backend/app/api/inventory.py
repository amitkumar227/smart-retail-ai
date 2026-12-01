from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select

from app.api.deps import TenantContext, get_tenant_context, record_audit_log, require_min_role
from app.models.entities import Alert, Forecast, Inventory, Product, PurchaseOrder, SaleItem, Store
from app.schemas.inventory import (
    AlertResponse,
    InventoryRecommendationItem,
    PurchaseOrderCreate,
    PurchaseOrderResponse,
)
from ml_engine.inventory import compute_inventory_recommendation

router = APIRouter(prefix="/inventory", tags=["Inventory Intelligence"])


def _resolve_store(ctx: TenantContext, store_id: uuid.UUID | None) -> uuid.UUID:
    if store_id is not None:
        store = ctx.db.execute(
            select(Store).where(Store.id == store_id, Store.business_id == ctx.business.id)
        ).scalar_one_or_none()
        if store is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Store not found")
        return store.id
    primary = ctx.db.execute(
        select(Store).where(Store.business_id == ctx.business.id).order_by(Store.is_primary.desc())
    ).scalars().first()
    if primary is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No store configured")
    return primary.id


@router.get("/recommendations", response_model=list[InventoryRecommendationItem])
def get_inventory_recommendations(
    store_id: uuid.UUID | None = Query(default=None),
    ctx: TenantContext = Depends(get_tenant_context),
) -> list[InventoryRecommendationItem]:
    resolved_store = _resolve_store(ctx, store_id)
    products = ctx.db.execute(select(Product).where(Product.business_id == ctx.business.id)).scalars().all()
    inventories = {
        inv.product_id: inv
        for inv in ctx.db.execute(
            select(Inventory).where(Inventory.business_id == ctx.business.id, Inventory.store_id == resolved_store)
        ).scalars().all()
    }
    forecasts = ctx.db.execute(
        select(Forecast)
        .where(Forecast.business_id == ctx.business.id, Forecast.store_id == resolved_store)
        .order_by(Forecast.forecast_date)
    ).scalars().all()

    f_by_prod: dict[uuid.UUID, list[Forecast]] = defaultdict(list)
    for f in forecasts:
        if len(f_by_prod[f.product_id]) < 7:
            f_by_prod[f.product_id].append(f)

    open_pos = ctx.db.execute(
        select(PurchaseOrder).where(
            PurchaseOrder.business_id == ctx.business.id,
            PurchaseOrder.store_id == resolved_store,
            PurchaseOrder.status == "ordered",
        )
    ).scalars().all()
    po_map: dict[uuid.UUID, float] = defaultdict(float)
    for po in open_pos:
        po_map[po.product_id] += float(po.quantity_ordered)

    cutoff_30 = date.today() - timedelta(days=30)
    recent_items = ctx.db.execute(
        select(SaleItem).where(
            SaleItem.business_id == ctx.business.id,
            SaleItem.store_id == resolved_store,
            SaleItem.sale_date >= cutoff_30,
        )
    ).scalars().all()
    recent_map: dict[uuid.UUID, float] = defaultdict(float)
    for it in recent_items:
        recent_map[it.product_id] += float(it.quantity)

    recs: list[InventoryRecommendationItem] = []
    for p in products:
        inv = inventories.get(p.id)
        if inv is None:
            continue
        f_list = f_by_prod.get(p.id, [])
        p50_7d = sum(float(f.predicted_p50) for f in f_list)
        p90_7d = sum(float(f.predicted_p90) for f in f_list)
        rec = compute_inventory_recommendation(
            product_id=str(p.id),
            product_name=p.name,
            current_stock=float(inv.current_stock),
            outstanding_po_qty=po_map.get(p.id, 0.0),
            lead_time_days=p.lead_time_days,
            configured_safety_stock=float(p.safety_stock),
            forecast_7d_p50=p50_7d,
            forecast_7d_p90=p90_7d,
            recent_30d_units=recent_map.get(p.id, 0.0),
        )
        recs.append(InventoryRecommendationItem(**rec))

    priority = {"out_of_stock": 0, "reorder_soon": 1, "slow_mover": 2, "overstock": 3, "healthy": 4}
    return sorted(recs, key=lambda r: (priority.get(r.status, 5), r.days_of_stock_remaining))


@router.get("/alerts", response_model=list[AlertResponse])
def list_alerts(
    include_resolved: bool = Query(default=False),
    ctx: TenantContext = Depends(get_tenant_context),
) -> list[AlertResponse]:
    stmt = select(Alert).where(Alert.business_id == ctx.business.id).order_by(Alert.created_at.desc())
    if not include_resolved:
        stmt = stmt.where(Alert.is_resolved.is_(False))
    rows = ctx.db.execute(stmt).scalars().all()
    return [AlertResponse.model_validate(a) for a in rows]


@router.post("/alerts/{alert_id}/resolve", response_model=AlertResponse)
def resolve_alert(
    alert_id: uuid.UUID,
    ctx: TenantContext = Depends(require_min_role("staff")),
) -> AlertResponse:
    alert = ctx.db.execute(
        select(Alert).where(Alert.id == alert_id, Alert.business_id == ctx.business.id)
    ).scalar_one_or_none()
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")
    alert.is_resolved = True
    return AlertResponse.model_validate(alert)


@router.get("/purchase-orders", response_model=list[PurchaseOrderResponse])
def list_purchase_orders(ctx: TenantContext = Depends(get_tenant_context)) -> list[PurchaseOrderResponse]:
    pos = ctx.db.execute(
        select(PurchaseOrder).where(PurchaseOrder.business_id == ctx.business.id).order_by(PurchaseOrder.created_at.desc())
    ).scalars().all()
    return [PurchaseOrderResponse.model_validate(po) for po in pos]


@router.post("/purchase-orders", response_model=PurchaseOrderResponse, status_code=status.HTTP_201_CREATED)
def create_purchase_order(
    payload: PurchaseOrderCreate,
    ctx: TenantContext = Depends(require_min_role("manager")),
) -> PurchaseOrderResponse:
    store_id = _resolve_store(ctx, payload.store_id)
    prod = ctx.db.execute(
        select(Product).where(Product.id == payload.product_id, Product.business_id == ctx.business.id)
    ).scalar_one_or_none()
    if prod is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")

    po = PurchaseOrder(
        business_id=ctx.business.id,
        store_id=store_id,
        product_id=prod.id,
        quantity_ordered=Decimal(str(payload.quantity_ordered)),
        status="ordered",
        expected_delivery_date=payload.expected_delivery_date,
    )
    ctx.db.add(po)
    ctx.db.flush()
    record_audit_log(
        ctx.db,
        business_id=ctx.business.id,
        user_id=ctx.user.id,
        action="purchase_order.create",
        resource_type="purchase_order",
        resource_id=str(po.id),
    )
    return PurchaseOrderResponse.model_validate(po)
