from datetime import date, datetime, timedelta
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime


class TokenData(BaseModel):
    user_id: int
    role: str
    client_ids: List[UUID]


class UserOut(BaseModel):
    id: int
    email: EmailStr
    role: str
    org_id: int

    class Config:
        from_attributes = True


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class ClientOut(BaseModel):
    id: UUID
    name: str
    currency: str
    time_zone: str

    class Config:
        from_attributes = True


class CampaignOut(BaseModel):
    id: UUID
    client_account_id: UUID
    name: str
    channel: str
    status: str
    start_date: Optional[date] = None
    end_date: Optional[date] = None

    class Config:
        from_attributes = True


class MetricInput(BaseModel):
    date: date
    spend: float = 0
    clicks: int = 0
    impressions: int = 0
    conversions: float = 0
    revenue: Optional[float] = None
    custom_metrics: dict = Field(default_factory=dict)

    @field_validator("spend")
    def non_negative_money(cls, value: float) -> float:
        if value < 0:
            raise ValueError("spend must be non-negative")
        return value


class UploadBatchSummary(BaseModel):
    id: int
    status: str
    type: str
    client_account_id: UUID
    created_at: datetime

    class Config:
        from_attributes = True


class UploadBatchItemOut(BaseModel):
    id: int
    batch_id: int
    campaign_id: UUID
    date: date
    spend: float
    clicks: int
    impressions: int
    conversions: float
    revenue: Optional[float]
    custom_metrics: dict
    status: str
    errors: dict

    class Config:
        from_attributes = True


class BatchValidationResult(BaseModel):
    batch_id: int
    status: str
    errors: List[dict]


class MetricSnapshotOut(BaseModel):
    id: int
    campaign_id: UUID
    date: date
    spend: float
    clicks: int
    impressions: int
    conversions: float
    revenue: Optional[float]
    custom_metrics: dict
    source: str
    batch_id: Optional[int]

    class Config:
        from_attributes = True
