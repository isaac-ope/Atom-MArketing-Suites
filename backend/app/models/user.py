"""User and organization models."""
import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, Boolean, JSON, Text
from app.core.database import Base


def _utcnow():
    return datetime.now(timezone.utc)


class Organization(Base):
    __tablename__ = "organizations"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)

    # Billing
    plan = Column(String(50), default="growth")
    billing_email = Column(String(255), default="")


class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True)  # SSO sub
    email = Column(String(255), nullable=False)
    name = Column(String(255), default="")
    org_id = Column(String, nullable=False)
    roles = Column(JSON, default=list)

    created_at = Column(DateTime, default=_utcnow)
    last_login = Column(DateTime, default=_utcnow)
    preferences = Column(JSON, default=dict)
    business_name = Column(String(255), default="")
    timezone = Column(String(50), default="UTC+01:00")
