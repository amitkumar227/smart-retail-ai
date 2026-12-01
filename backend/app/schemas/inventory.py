from datetime import date, datetime
import uuid
from pydantic import BaseModel, ConfigDict, Field


class ProductResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    category_id: uuid.UUID | None
    category_name: str = "Uncategorized"
    sku: str | None
    name: str
    unit_price: float
    cost_price: float | None
    lead_time_days: int
    safety_stock: int
    current_stock: float | None = None
    is_active: bool


class StockUpdateRequest(BaseModel):
    store_id: uuid.UUID | None = None
    current_stock: float = Field(ge=0)
    lead_time_days: int | None = Field(default=None, ge=1, le=180)
    safety_stock: int | None = Field(default=None, ge=0)
    note: str | None = Field(default=None, max_length=255)


class InventoryRecommendationItem(BaseModel):
    product_id: str
    product_name: str
    current_stock: float
    outstanding_po_qty: float
    avg_daily_demand: float
    expected_7d_demand: float
    upper_7d_demand_p90: float
    safety_stock: float
    reorder_point: float
    days_of_stock_remaining: float
    recommended_order_qty: float
    status: str
    alert_type: str | None
    severity: str
    recommendation: str


class PurchaseOrderCreate(BaseModel):
    store_id: uuid.UUID | None = None
    product_id: uuid.UUID
    quantity_ordered: float = Field(gt=0)
    expected_delivery_date: date | None = None


class PurchaseOrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    store_id: uuid.UUID
    product_id: uuid.UUID
    quantity_ordered: float
    status: str
    expected_delivery_date: date | None
    created_at: datetime


class AlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    store_id: uuid.UUID
    product_id: uuid.UUID | None
    alert_type: str
    severity: str
    title: str
    message: str
    is_resolved: bool
    created_at: datetime
