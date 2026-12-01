from collections import defaultdict
from datetime import date, timedelta
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Category, Inventory, Product, Sale, SaleItem
from app.schemas.analytics import (
    BusinessInsight,
    CategoryMetric,
    DashboardAnalyticsResponse,
    KpiSummary,
    ProductMetric,
    SalesTrendPoint,
)


def compute_dashboard_analytics(
    db: Session,
    *,
    business_id: uuid.UUID,
    store_id: uuid.UUID | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    category_name: str | None = None,
    product_id: uuid.UUID | None = None,
) -> DashboardAnalyticsResponse:
    products = db.execute(select(Product).where(Product.business_id == business_id)).scalars().all()
    categories = {
        c.id: c.name for c in db.execute(select(Category).where(Category.business_id == business_id)).scalars().all()
    }
    prod_map = {p.id: p for p in products}

    inv_stmt = select(Inventory).where(Inventory.business_id == business_id)
    if store_id:
        inv_stmt = inv_stmt.where(Inventory.store_id == store_id)
    stock_by_prod: dict[uuid.UUID, float] = defaultdict(float)
    for inv in db.execute(inv_stmt).scalars().all():
        stock_by_prod[inv.product_id] += float(inv.current_stock)

    items_stmt = select(SaleItem).where(SaleItem.business_id == business_id)
    sales_stmt = select(Sale).where(Sale.business_id == business_id)
    if store_id:
        items_stmt = items_stmt.where(SaleItem.store_id == store_id)
        sales_stmt = sales_stmt.where(Sale.store_id == store_id)
    if start_date:
        items_stmt = items_stmt.where(SaleItem.sale_date >= start_date)
        sales_stmt = sales_stmt.where(Sale.sale_date >= start_date)
    if end_date:
        items_stmt = items_stmt.where(SaleItem.sale_date <= end_date)
        sales_stmt = sales_stmt.where(Sale.sale_date <= end_date)
    if product_id:
        items_stmt = items_stmt.where(SaleItem.product_id == product_id)

    items = db.execute(items_stmt).scalars().all()
    sales = db.execute(sales_stmt).scalars().all()

    if category_name:
        target_cat = category_name.lower()
        items = [
            it
            for it in items
            if it.product_id in prod_map
            and categories.get(prod_map[it.product_id].category_id, "Uncategorized").lower() == target_cat
        ]

    total_revenue = sum(float(it.line_total) for it in items)
    units_sold = sum(float(it.quantity) for it in items)

    # Order count uses actual transaction headers when available, else daily summary batches
    tx_sales = [s for s in sales if s.granularity == "transaction"]
    total_orders = len(tx_sales) if tx_sales else len(sales)

    cost_items = [it for it in items if it.cost_price is not None]
    has_cost_data = len(cost_items) > 0
    gross_profit: float | None = None
    if has_cost_data:
        gross_profit = round(
            sum(float(it.line_total) - (float(it.cost_price or 0) * float(it.quantity)) for it in cost_items),
            2,
        )

    prod_units: dict[uuid.UUID, float] = defaultdict(float)
    prod_rev: dict[uuid.UUID, float] = defaultdict(float)
    cat_units: dict[str, float] = defaultdict(float)
    cat_rev: dict[str, float] = defaultdict(float)
    cat_prods: dict[str, set[uuid.UUID]] = defaultdict(set)
    trend_rev: dict[date, float] = defaultdict(float)
    trend_units: dict[date, float] = defaultdict(float)
    trend_orders: dict[date, set[uuid.UUID]] = defaultdict(set)

    for it in items:
        qty = float(it.quantity)
        rev = float(it.line_total)
        prod_units[it.product_id] += qty
        prod_rev[it.product_id] += rev
        prod = prod_map.get(it.product_id)
        cat = categories.get(prod.category_id, "Uncategorized") if prod else "Uncategorized"
        cat_units[cat] += qty
        cat_rev[cat] += rev
        cat_prods[cat].add(it.product_id)
        trend_rev[it.sale_date] += rev
        trend_units[it.sale_date] += qty
        trend_orders[it.sale_date].add(it.sale_id)

    product_metrics: list[ProductMetric] = []
    for p in products:
        cat = categories.get(p.category_id, "Uncategorized")
        if category_name and cat.lower() != category_name.lower():
            continue
        if product_id and p.id != product_id:
            continue
        product_metrics.append(
            ProductMetric(
                product_id=str(p.id),
                product_name=p.name,
                category=cat,
                units_sold=round(prod_units.get(p.id, 0.0), 2),
                revenue=round(prod_rev.get(p.id, 0.0), 2),
                current_stock=round(stock_by_prod[p.id], 2) if p.id in stock_by_prod else None,
            )
        )

    best_sellers = sorted(product_metrics, key=lambda x: (x.units_sold, x.revenue), reverse=True)[:10]
    slow_movers = sorted(product_metrics, key=lambda x: (x.units_sold, x.revenue))[:10]

    sales_trend = [
        SalesTrendPoint(
            date=d,
            revenue=round(trend_rev[d], 2),
            units=round(trend_units[d], 2),
            orders=len(trend_orders[d]),
        )
        for d in sorted(trend_rev.keys())
    ]

    category_performance = sorted(
        [
            CategoryMetric(
                category=cat,
                revenue=round(cat_rev[cat], 2),
                units_sold=round(cat_units[cat], 2),
                product_count=len(cat_prods[cat]),
            )
            for cat in cat_rev.keys()
        ],
        key=lambda c: c.revenue,
        reverse=True,
    )

    insights = _generate_data_insights(
        items=items,
        category_performance=category_performance,
        prod_map=prod_map,
        has_cost_data=has_cost_data,
    )

    return DashboardAnalyticsResponse(
        kpis=KpiSummary(
            total_revenue=round(total_revenue, 2),
            total_orders=total_orders,
            total_products=len(products),
            units_sold=round(units_sold, 2),
            has_cost_data=has_cost_data,
            gross_profit=gross_profit,
        ),
        best_sellers=best_sellers,
        slow_movers=slow_movers,
        sales_trend=sales_trend,
        category_performance=category_performance,
        insights=insights,
    )


def _generate_data_insights(
    *,
    items: list[SaleItem],
    category_performance: list[CategoryMetric],
    prod_map: dict[uuid.UUID, Product],
    has_cost_data: bool,
) -> list[BusinessInsight]:
    insights: list[BusinessInsight] = []
    if not items:
        insights.append(
            BusinessInsight(
                type="onboarding",
                severity="info",
                title="Upload sales records to unlock insights",
                description="Import a CSV or Excel sales file in Upload Data to generate real performance trends and demand insights.",
            )
        )
        return insights

    if category_performance:
        top_cat = category_performance[0]
        total_rev = sum(c.revenue for c in category_performance) or 1.0
        share = round((top_cat.revenue / total_rev) * 100, 1)
        insights.append(
            BusinessInsight(
                type="top_category",
                severity="info",
                title=f"Top performing category: {top_cat.category}",
                description=f"{top_cat.category} accounts for {share}% of revenue ({top_cat.units_sold:.0f} units sold).",
            )
        )

    # Weekend vs weekday velocity comparison
    daily_units: dict[date, float] = defaultdict(float)
    for it in items:
        daily_units[it.sale_date] += float(it.quantity)
    weekend_vals = [u for d, u in daily_units.items() if d.weekday() >= 5]
    weekday_vals = [u for d, u in daily_units.items() if d.weekday() < 5]
    if weekend_vals and weekday_vals:
        wknd_avg = sum(weekend_vals) / len(weekend_vals)
        wkdy_avg = sum(weekday_vals) / len(weekday_vals)
        if wkdy_avg > 0:
            pct_diff = round(((wknd_avg - wkdy_avg) / wkdy_avg) * 100, 1)
            if pct_diff >= 10:
                insights.append(
                    BusinessInsight(
                        type="weekend_demand",
                        severity="info",
                        title="Weekend demand surge detected",
                        description=f"Average daily unit sales are {pct_diff}% higher on weekends ({wknd_avg:.1f} vs {wkdy_avg:.1f} units/day). Schedule restocks ahead of Friday.",
                    )
                )
            elif pct_diff <= -10:
                insights.append(
                    BusinessInsight(
                        type="weekday_demand",
                        severity="info",
                        title="Weekday demand leads weekend sales",
                        description=f"Weekday daily sales ({wkdy_avg:.1f} units/day) outpace weekends ({wknd_avg:.1f} units/day).",
                    )
                )

    # Detect declining SKUs (recent 7 days vs prior 7 days)
    max_d = max(daily_units.keys())
    recent_start = max_d - timedelta(days=6)
    prev_start = max_d - timedelta(days=13)
    if min(daily_units.keys()) <= prev_start:
        recent_sku: dict[uuid.UUID, float] = defaultdict(float)
        prev_sku: dict[uuid.UUID, float] = defaultdict(float)
        for it in items:
            if it.sale_date >= recent_start:
                recent_sku[it.product_id] += float(it.quantity)
            elif prev_start <= it.sale_date < recent_start:
                prev_sku[it.product_id] += float(it.quantity)

        declining: list[tuple[str, float]] = []
        for pid, prev_qty in prev_sku.items():
            if prev_qty >= 5:
                cur_qty = recent_sku.get(pid, 0.0)
                drop = ((prev_qty - cur_qty) / prev_qty) * 100
                if drop >= 30 and pid in prod_map:
                    declining.append((prod_map[pid].name, round(drop, 0)))

        if declining:
            top_name, drop_pct = sorted(declining, key=lambda x: x[1], reverse=True)[0]
            insights.append(
                BusinessInsight(
                    type="declining_sku",
                    severity="warning",
                    title=f"Declining demand: {top_name}",
                    description=f"{top_name} sales fell {drop_pct:.0f}% over the last 7 days compared to the prior week.",
                )
            )

    if not has_cost_data:
        insights.append(
            BusinessInsight(
                type="cost_data_missing",
                severity="info",
                title="Revenue tracked — profit requires cost price",
                description="Your uploaded files do not include purchase/cost prices yet. Map a Cost Price column to unlock gross margin analytics.",
            )
        )

    return insights
