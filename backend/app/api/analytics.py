from datetime import date, timedelta
import uuid

from fastapi import APIRouter, Depends, Query

from app.api.deps import TenantContext, get_tenant_context
from app.schemas.analytics import DashboardAnalyticsResponse
from app.services.analytics_service import compute_dashboard_analytics

router = APIRouter(prefix="/analytics", tags=["Business Analytics"])


@router.get("/dashboard", response_model=DashboardAnalyticsResponse)
def get_dashboard_analytics(
    preset: str | None = Query(default=None, pattern="^(today|7d|30d|90d|all)$"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    store_id: uuid.UUID | None = Query(default=None),
    category: str | None = Query(default=None),
    product_id: uuid.UUID | None = Query(default=None),
    ctx: TenantContext = Depends(get_tenant_context),
) -> DashboardAnalyticsResponse:
    resolved_start = start_date
    resolved_end = end_date
    today = date.today()

    if preset == "today":
        resolved_start = today
        resolved_end = today
    elif preset == "7d":
        resolved_start = today - timedelta(days=7)
    elif preset == "30d":
        resolved_start = today - timedelta(days=30)
    elif preset == "90d":
        resolved_start = today - timedelta(days=90)

    return compute_dashboard_analytics(
        ctx.db,
        business_id=ctx.business.id,
        store_id=store_id,
        start_date=resolved_start,
        end_date=resolved_end,
        category_name=category,
        product_id=product_id,
    )
