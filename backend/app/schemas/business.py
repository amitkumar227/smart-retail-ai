from datetime import datetime
from typing import Literal
import uuid
from pydantic import BaseModel, ConfigDict, EmailStr, Field

BusinessCategory = Literal["grocery", "clothing", "electronics", "pharmacy", "other"]
MemberRole = Literal["owner", "manager", "analyst", "staff"]


class BusinessCreate(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    category: BusinessCategory = "grocery"
    address: str | None = Field(default=None, max_length=500)
    currency: str = Field(default="INR", min_length=3, max_length=10)
    country_code: str = Field(default="IN", min_length=2, max_length=8)
    primary_store_name: str = Field(default="Main Branch", min_length=2, max_length=160)


class BusinessUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=180)
    category: BusinessCategory | None = None
    address: str | None = Field(default=None, max_length=500)
    currency: str | None = Field(default=None, min_length=3, max_length=10)
    country_code: str | None = Field(default=None, min_length=2, max_length=8)


class StoreCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    location: str | None = Field(default=None, max_length=255)


class StoreResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    name: str
    location: str | None
    is_primary: bool
    created_at: datetime


class MemberInvite(BaseModel):
    email: EmailStr
    role: MemberRole = "analyst"


class MemberResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    email: EmailStr
    full_name: str
    role: str
    created_at: datetime


class BusinessResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    category: str
    address: str | None
    currency: str
    country_code: str
    owner_user_id: uuid.UUID
    role: str = "owner"
    created_at: datetime
    stores: list[StoreResponse] = []
