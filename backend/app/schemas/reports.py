from datetime import datetime
from typing import Literal
import uuid
from pydantic import BaseModel, ConfigDict


class ReportGenerateRequest(BaseModel):
    report_type: Literal["sales_summary", "inventory", "forecast", "monthly"] = "sales_summary"
    format: Literal["csv", "xlsx", "pdf"] = "csv"
    store_id: uuid.UUID | None = None


class ReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    store_id: uuid.UUID | None
    report_type: str
    format: str
    s3_key: str
    created_at: datetime


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID | None
    action: str
    resource_type: str
    resource_id: str | None
    metadata_json: dict | None
    created_at: datetime
