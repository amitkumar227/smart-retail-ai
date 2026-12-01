from datetime import date, datetime
import uuid
from pydantic import BaseModel, Field


class ForecastTriggerRequest(BaseModel):
    store_id: uuid.UUID | None = None
    horizon_days: int = Field(default=7, ge=1, le=30)
    run_async: bool = False


class ForecastPoint(BaseModel):
    forecast_date: date
    predicted_p50: float
    predicted_p90: float


class ProductForecastSummary(BaseModel):
    product_id: uuid.UUID
    product_name: str
    category: str
    model_name: str
    model_version: str
    confidence_level: str
    history_days_used: int
    wmape: float | None
    mae: float | None
    total_predicted_p50: float
    total_predicted_p90: float
    daily_points: list[ForecastPoint]
    generated_at: datetime
