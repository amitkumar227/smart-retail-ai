from datetime import date
from pydantic import BaseModel


class KpiSummary(BaseModel):
    total_revenue: float
    total_orders: int
    total_products: int
    units_sold: float
    has_cost_data: bool
    gross_profit: float | None = None


class ProductMetric(BaseModel):
    product_id: str
    product_name: str
    category: str
    units_sold: float
    revenue: float
    current_stock: float | None = None


class SalesTrendPoint(BaseModel):
    date: date
    revenue: float
    units: float
    orders: int


class CategoryMetric(BaseModel):
    category: str
    revenue: float
    units_sold: float
    product_count: int


class BusinessInsight(BaseModel):
    type: str
    severity: str
    title: str
    description: str


class DashboardAnalyticsResponse(BaseModel):
    kpis: KpiSummary
    best_sellers: list[ProductMetric]
    slow_movers: list[ProductMetric]
    sales_trend: list[SalesTrendPoint]
    category_performance: list[CategoryMetric]
    insights: list[BusinessInsight]
