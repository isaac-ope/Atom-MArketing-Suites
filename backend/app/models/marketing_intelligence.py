"""Persistent audit evidence and manually reviewed recommendations."""
import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, ForeignKey, JSON, String, Text, Index
from app.core.database import Base


def new_id():
    return str(uuid.uuid4())


def utcnow():
    return datetime.now(timezone.utc)


class MarketingAudit(Base):
    __tablename__ = "marketing_audits"
    id = Column(String, primary_key=True, default=new_id)
    org_id = Column(String, nullable=False, index=True)
    created_by = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    parameters = Column(JSON, nullable=False)
    report = Column(JSON, nullable=False)


class MarketingRecommendation(Base):
    __tablename__ = "marketing_recommendations"
    __table_args__ = (Index("ix_marketing_review_org_status", "org_id", "status"),)
    id = Column(String, primary_key=True, default=new_id)
    audit_id = Column(String, ForeignKey("marketing_audits.id"), nullable=False, index=True)
    org_id = Column(String, nullable=False)
    campaign_id = Column(String, nullable=False)
    kind = Column(String, nullable=False)
    reason = Column(Text, nullable=False)
    evidence = Column(JSON, nullable=False)
    status = Column(String, nullable=False, default="pending")
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    decided_at = Column(DateTime(timezone=True), nullable=True)
    decided_by = Column(String, nullable=True)
