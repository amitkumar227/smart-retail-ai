from collections import defaultdict
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select

from app.api.deps import TenantContext, get_tenant_context, record_audit_log, require_min_role
from app.models.entities import Category, Forecast, Product, Store
from app.schemas.forecast import ForecastPoint, ForecastTriggerRequest, ProductForecastSummary
from app.services.forecast_service import run_forecast_and_inventory_refresh
from app.workers.tasks import run_forecast_async_task

router = APIRouter(prefix="/forecasts", tags=["AI Demand Forecasting"])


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


@router.post("/generate")
def generate_business_forecasts(
    payload: ForecastTriggerRequest,
    ctx: TenantContext = Depends(require_min_role("analyst")),
) -> dict:
    store_id = _resolve_store(ctx, payload.store_id)
    if payload.run_async:
        task = run_forecast_async_task.delay(str(ctx.business.id), str(store_id), payload.horizon_days)
        return {"status": "queued", "task_id": task.id}

    summary = run_forecast_and_inventory_refresh(
        ctx.db,
        business_id=ctx.business.id,
        store_id=store_id,
        horizon_days=payload.horizon_days,
    )
    record_audit_log(
        ctx.db,
        business_id=ctx.business.id,
        user_id=ctx.user.id,
        action="forecast.generate",
        resource_type="store",
        resource_id=str(store_id),
        metadata=summary,
    )
    return summary


@router.get("", response_model=list[ProductForecastSummary])
def list_forecasts(
    store_id: uuid.UUID | None = Query(default=None),
    product_id: uuid.UUID | None = Query(default=None),
    ctx: TenantContext = Depends(get_tenant_context),
) -> list[ProductForecastSummary]:
    resolved_store = _resolve_store(ctx, store_id)
    stmt = (
        select(Forecast)
        .where(Forecast.business_id == ctx.business.id, Forecast.store_id == resolved_store)
        .order_by(Forecast.forecast_date)
    )
    if product_id:
        stmt = stmt.where(Forecast.product_id == product_id)

    rows = ctx.db.execute(stmt).scalars().all()
    if not rows:
        return []

    products = {
        p.id: p for p in ctx.db.execute(select(Product).where(Product.business_id == ctx.business.id)).scalars().all()
    }
    categories = {
        c.id: c.name for c in ctx.db.execute(select(Category).where(Category.business_id == ctx.business.id)).scalars().all()
    }

    by_prod: dict[uuid.UUID, list[Forecast]] = defaultdict(list)
    for r in rows:
        by_prod[r.product_id].append(r)

    summaries: list[ProductForecastSummary] = []
    for pid, f_list in by_prod.items():
        prod = products.get(pid)
        if prod is None:
            continue
        head = f_list[0]
        total_p50 = round(sum(float(f.predicted_p50) for f in f_list), 2)
        total_p90 = round(sum(float(f.predicted_p90) for f in f_list), 2)
        summaries.append(
            ProductForecastSummary(
                product_id=pid,
                product_name=prod.name,
                category=categories.get(prod.category_id, "Uncategorized"),
                model_name=head.model_name,
                model_version=head.model_version,
                confidence_level=head.confidence_level,
                history_days_used=head.history_days_used,
                wmape=float(head.wmape) if head.wmape is not None else None,
                mae=float(head.mae) if head.mae is not None else None,
                total_predicted_p50=total_p50,
                total_predicted_p90=total_p90,
                daily_points=[
                    ForecastPoint(
                        forecast_date=f.forecast_date,
                        predicted_p50=float(f.predicted_p50),
                        predicted_p90=float(f.predicted_p90),
                    )
                    for f in f_list
                ],
                generated_at=head.created_at,
            )
        )

    return sorted(summaries, key=lambda x: x.total_predicted_p50, reverse=True)
