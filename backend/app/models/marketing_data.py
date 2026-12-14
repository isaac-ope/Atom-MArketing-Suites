"""Immutable, tenant-scoped provider evidence. Existing campaign tables remain intact."""
from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import Column, DateTime, String, Text, JSON, Boolean, ForeignKey, UniqueConstraint, Index
from app.core.database import Base


def uid():
    return str(uuid4())


def now():
    return datetime.now(timezone.utc)


class DataConnection(Base):
    __tablename__ = "marketing_data_connections"
    __table_args__ = (UniqueConstraint("org_id", "provider", "account_id", name="uq_marketing_data_account"),)
    id = Column(String, primary_key=True, default=uid)
    org_id = Column(String, nullable=False, index=True)
    provider = Column(String, nullable=False)
    account_id = Column(String, nullable=False)
    account_name = Column(String, nullable=False)
    currency = Column(String(3), nullable=True)
    attribution = Column(String, nullable=False)
    secret = Column(Text, nullable=False)
    configuration = Column(JSON, nullable=False)
    enabled = Column(Boolean, nullable=False, default=True)
    created_by = Column(String, nullable=False)
    verified_at = Column(DateTime(timezone=True), nullable=False, default=now)


class MarketingDataset(Base):
    __tablename__ = "marketing_datasets"
    __table_args__ = (
        UniqueConstraint("org_id", "fingerprint", name="uq_marketing_dataset_fingerprint"),
        Index("ix_marketing_data_org_created", "org_id", "created_at"),
    )
    id = Column(String, primary_key=True, default=uid)
    org_id = Column(String, nullable=False)
    connection_id = Column(String, ForeignKey("marketing_data_connections.id"), nullable=True)
    provider = Column(String, nullable=False)
    account_id = Column(String, nullable=False)
    currency = Column(String(3), nullable=False)
    attribution = Column(String, nullable=False)
    start_date = Column(String(10), nullable=False)
    end_date = Column(String(10), nullable=False)
    source = Column(String, nullable=False)
    fingerprint = Column(String(64), nullable=False)
    payload = Column(JSON, nullable=False)
    created_by = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=now)
