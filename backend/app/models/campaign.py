"""Campaign and advertising models."""
import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Float, DateTime, JSON, Text, ForeignKey
from app.core.database import Base


def _utcnow():
    return datetime.now(timezone.utc)


class Campaign(Base):
    __tablename__ = "campaigns"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    org_id = Column(String, nullable=False, index=True)
    name = Column(String(255), nullable=False)
    platform = Column(String(50), nullable=False)  # google, meta, tiktok, linkedin
    status = Column(String(20), default="active")  # active, paused, completed
    budget_monthly = Column(Float, default=0)
    budget_currency = Column(String(3), default="USD")

    impressions = Column(Float, default=0)
    clicks = Column(Float, default=0)
    conversions = Column(Float, default=0)
    spend = Column(Float, default=0)
    revenue = Column(Float, default=0)

    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)


class AdAccount(Base):
    __tablename__ = "ad_accounts"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    org_id = Column(String, nullable=False, index=True)
    platform = Column(String(50), nullable=False)
    account_name = Column(String(255), nullable=False)
    connected = Column(DateTime, default=_utcnow)
    status = Column(String(20), default="connected")  # connected, pending, disconnected
