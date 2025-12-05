from datetime import datetime, date
from typing import Optional
from uuid import uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()

ROLE_ADMIN = "admin"
ROLE_CLIENT = "client"


class Org(Base):
    __tablename__ = "org"

    id = Column(BigInteger, primary_key=True)
    name = Column(Text, nullable=False)
    status = Column(Text, nullable=False, server_default=text("'active'"))
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))


class AppUser(Base):
    __tablename__ = "app_user"

    id = Column(BigInteger, primary_key=True)
    org_id = Column(BigInteger, ForeignKey("org.id"), nullable=False)
    role = Column(Text, nullable=False)
    email = Column(String, nullable=False, unique=True)
    password_hash = Column(Text, nullable=False)
    mfa_secret = Column(Text)
    status = Column(Text, nullable=False, server_default=text("'active'"))
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))

    org = relationship("Org")


class ClientAccount(Base):
    __tablename__ = "client_account"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    org_id = Column(BigInteger, ForeignKey("org.id"), nullable=False)
    name = Column(Text, nullable=False)
    time_zone = Column(Text, nullable=False, server_default=text("'UTC'"))
    currency = Column(Text, nullable=False, server_default=text("'USD'"))
    external_ref = Column(Text)
    poc = Column(Text)
    status = Column(Text, nullable=False, server_default=text("'active'"))
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))

    org = relationship("Org")


class UserClientAccount(Base):
    __tablename__ = "user_client_account"
    __table_args__ = (UniqueConstraint("user_id", "client_account_id", name="user_client_account_unique"),)

    user_id = Column(BigInteger, ForeignKey("app_user.id", ondelete="CASCADE"), primary_key=True)
    client_account_id = Column(UUID(as_uuid=True), ForeignKey("client_account.id", ondelete="CASCADE"), primary_key=True)

    user = relationship("AppUser")
    client_account = relationship("ClientAccount")


class Campaign(Base):
    __tablename__ = "campaign"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    client_account_id = Column(UUID(as_uuid=True), ForeignKey("client_account.id"), nullable=False)
    name = Column(Text, nullable=False)
    channel = Column(Text, nullable=False, server_default=text("'search'"))
    objective = Column(Text)
    status = Column(Text, nullable=False, server_default=text("'active'"))
    external_ref = Column(Text)
    start_date = Column(Date)
    end_date = Column(Date)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))

    client = relationship("ClientAccount")


class BudgetPlan(Base):
    __tablename__ = "budget_plan"

    id = Column(BigInteger, primary_key=True)
    campaign_id = Column(UUID(as_uuid=True), ForeignKey("campaign.id"), nullable=False)
    period_start = Column(Date, nullable=False)
    period_end = Column(Date, nullable=False)
    planned_amount = Column(Numeric(18, 2), nullable=False)
    pacing_mode = Column(Text, nullable=False, server_default=text("'linear'"))
    notes = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))

    __table_args__ = (CheckConstraint("period_end >= period_start", name="budget_plan_dates"),)


class UploadBatch(Base):
    __tablename__ = "upload_batch"

    id = Column(BigInteger, primary_key=True)
    user_id = Column(BigInteger, ForeignKey("app_user.id"), nullable=False)
    client_account_id = Column(UUID(as_uuid=True), ForeignKey("client_account.id"), nullable=False)
    type = Column(Text, nullable=False)
    status = Column(Text, nullable=False, server_default=text("'draft'"))
    error_log = Column(JSONB, server_default=text("'[]'::jsonb"))
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))

    user = relationship("AppUser")
    client = relationship("ClientAccount")


class UploadBatchItem(Base):
    __tablename__ = "upload_batch_item"
    __table_args__ = (UniqueConstraint("batch_id", "campaign_id", "date", name="upload_batch_item_unique"),)

    id = Column(BigInteger, primary_key=True)
    batch_id = Column(BigInteger, ForeignKey("upload_batch.id", ondelete="CASCADE"), nullable=False)
    campaign_id = Column(UUID(as_uuid=True), ForeignKey("campaign.id"), nullable=False)
    date = Column(Date, nullable=False)
    spend = Column(Numeric(18, 2), nullable=False, server_default=text("0"))
    clicks = Column(Integer, nullable=False, server_default=text("0"))
    impressions = Column(BigInteger, nullable=False, server_default=text("0"))
    conversions = Column(Numeric(18, 4), nullable=False, server_default=text("0"))
    revenue = Column(Numeric(18, 2))
    custom_metrics = Column(JSONB, server_default=text("'{}'::jsonb"))
    status = Column(Text, nullable=False, server_default=text("'pending'"))
    errors = Column(JSONB, server_default=text("'{}'::jsonb"))
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))

    batch = relationship("UploadBatch")
    campaign = relationship("Campaign")


class MetricSnapshot(Base):
    __tablename__ = "metric_snapshot"
    __table_args__ = (UniqueConstraint("campaign_id", "date", name="metric_snapshot_unique"),)

    id = Column(BigInteger, primary_key=True)
    campaign_id = Column(UUID(as_uuid=True), ForeignKey("campaign.id"), nullable=False)
    date = Column(Date, nullable=False)
    spend = Column(Numeric(18, 2), nullable=False, server_default=text("0"))
    clicks = Column(Integer, nullable=False, server_default=text("0"))
    impressions = Column(BigInteger, nullable=False, server_default=text("0"))
    conversions = Column(Numeric(18, 4), nullable=False, server_default=text("0"))
    revenue = Column(Numeric(18, 2))
    custom_metrics = Column(JSONB, server_default=text("'{}'::jsonb"))
    source = Column(Text, nullable=False, server_default=text("'manual'"))
    batch_id = Column(BigInteger, ForeignKey("upload_batch.id"))
    created_by = Column(BigInteger, ForeignKey("app_user.id"))
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))

    campaign = relationship("Campaign")
    batch = relationship("UploadBatch")


class ReportConfig(Base):
    __tablename__ = "report_config"

    id = Column(BigInteger, primary_key=True)
    client_account_id = Column(UUID(as_uuid=True), ForeignKey("client_account.id"), nullable=False)
    title = Column(Text, nullable=False)
    components = Column(JSONB, nullable=False)
    date_range = Column(JSONB, nullable=False)
    filters = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    visibility = Column(Text, nullable=False, server_default=text("'published'"))
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"))

    client = relationship("ClientAccount")


class AuditLog(Base):
    __tablename__ = "audit_log"

    id = Column(BigInteger, primary_key=True)
    user_id = Column(BigInteger, ForeignKey("app_user.id"))
    entity_type = Column(Text, nullable=False)
    entity_id = Column(Text, nullable=False)
    action = Column(Text, nullable=False)
    diff = Column(JSONB)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"))

    user = relationship("AppUser")
