"""Social media post models."""
import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, JSON, Text, Float, ForeignKey
from app.core.database import Base


def _utcnow():
    return datetime.now(timezone.utc)


class SocialPost(Base):
    __tablename__ = "social_posts"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    org_id = Column(String, nullable=False, index=True)
    title = Column(String(255), nullable=False)
    content = Column(Text, default="")
    platform = Column(String(50), nullable=False)  # instagram, linkedin, facebook, tiktok
    status = Column(String(20), default="draft")  # draft, scheduled, published, failed
    scheduled_at = Column(DateTime, nullable=True)
    published_at = Column(DateTime, nullable=True)

    engagement = Column(Float, default=0)
    reach = Column(Float, default=0)
    likes = Column(Float, default=0)
    shares = Column(Float, default=0)
    comments = Column(Float, default=0)

    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)


class SocialAccount(Base):
    __tablename__ = "social_accounts"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    org_id = Column(String, nullable=False, index=True)
    platform = Column(String(50), nullable=False)
    account_name = Column(String(255), default="")
    followers = Column(Float, default=0)
    engagement_rate = Column(Float, default=0)
    status = Column(String(20), default="connected")
    connected_at = Column(DateTime, default=_utcnow)
