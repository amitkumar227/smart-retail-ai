from datetime import datetime
from typing import Any, Literal
import uuid
from pydantic import BaseModel, ConfigDict, Field

Granularity = Literal["transaction", "daily_summary", "inventory_snapshot"]


class UploadPreviewResponse(BaseModel):
    upload_id: uuid.UUID
    filename: str
    file_size_bytes: int
    columns: list[str]
    suggested_mapping: dict[str, str]
    pii_columns_flagged: list[str]
    suggested_granularity: Granularity
    row_count: int
    preview_rows: list[dict[str, Any]]
    saved_templates: list[dict[str, Any]] = []


class UploadCommitRequest(BaseModel):
    column_map: dict[str, str]
    granularity: Granularity = "daily_summary"
    date_format: str = "auto"
    replace_overlapping_dates: bool = False
    save_template_name: str | None = Field(default=None, max_length=140)
    run_async: bool = False


class UploadValidationResponse(BaseModel):
    is_valid: bool
    has_partial_valid: bool = False
    errors: list[dict[str, Any]]
    total_error_count: int = 0
    warnings: list[str]
    blocked_pii_columns: list[str]
    valid_row_count: int
    duplicate_in_file_count: int
    has_cost_price: bool


class UploadRecordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    store_id: uuid.UUID
    filename: str
    file_size_bytes: int
    granularity: str
    date_format: str
    status: str
    row_count: int
    inserted_rows: int
    duplicate_rows: int
    error_summary: dict[str, Any] | None
    created_at: datetime
    completed_at: datetime | None
