"""Analytics and report models."""
import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Float, DateTime, JSON, Text, Boolean
from app.core.database import Base


def _utcnow():
    return datetime.now(timezone.utc)


class AnalyticsSnapshot(Base):
    """Periodic snapshot of overall marketing metrics."""
    __tablename__ = "analytics_snapshots"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    org_id = Column(String, nullable=False, index=True)
    period = Column(String(20), nullable=False)  # daily, weekly, monthly
    period_start = Column(DateTime, nullable=False)
    period_end = Column(DateTime, nullable=False)

    # Overall
    total_ad_spend = Column(Float, default=0)
    total_impressions = Column(Float, default=0)
    total_clicks = Column(Float, default=0)
    total_conversions = Column(Float, default=0)
    total_website_visitors = Column(Float, default=0)
    total_social_engagement = Column(Float, default=0)
    total_revenue = Column(Float, default=0)
    roas = Column(Float, default=0)

    # Changes vs previous
    spend_change_pct = Column(Float, default=0)
    impressions_change_pct = Column(Float, default=0)
    clicks_change_pct = Column(Float, default=0)
    conversions_change_pct = Column(Float, default=0)
    visitors_change_pct = Column(Float, default=0)
    engagement_change_pct = Column(Float, default=0)
    revenue_change_pct = Column(Float, default=0)
    roas_change = Column(Float, default=0)

    created_at = Column(DateTime, default=_utcnow)


class Keyword(Base):
    """SEO keyword tracking."""
    __tablename__ = "keywords"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    org_id = Column(String, nullable=False, index=True)
    keyword = Column(String(255), nullable=False)
    current_position = Column(Float, default=0)
    previous_position = Column(Float, default=0)
    search_volume = Column(Float, default=0)
    url = Column(String(500), default="")
    category = Column(String(100), default="")
    created_at = Column(DateTime, default=_utcnow)


class WebsitePage(Base):
    """Website pages for SEO/website management."""
    __tablename__ = "website_pages"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    org_id = Column(String, nullable=False, index=True)
    title = Column(String(255), nullable=False)
    url = Column(String(500), nullable=False)
    status = Column(String(20), default="published")  # published, draft
    views = Column(Float, default=0)
    avg_position = Column(Float, default=0)
    last_updated = Column(DateTime, default=_utcnow)
    created_at = Column(DateTime, default=_utcnow)


class AiInsight(Base):
    """AI-generated marketing insights."""
    __tablename__ = "ai_insights"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    org_id = Column(String, nullable=False, index=True)
    category = Column(String(50), nullable=False)  # ads, seo, social, general
    severity = Column(String(20), default="info")  # positive, warning, info
    title = Column(String(255), nullable=False)
    description = Column(Text, default="")
    action_url = Column(String(500), default="")
    created_at = Column(DateTime, default=_utcnow)
    read = Column(Boolean, default=False)


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    org_id = Column(String, nullable=False, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, default="")
    category = Column(String(50), default="system")
    read = Column(Boolean, default=False)
    created_at = Column(DateTime, default=_utcnow)


class Activity(Base):
    """Recent activity log."""
    __tablename__ = "activities"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    org_id = Column(String, nullable=False, index=True)
    action = Column(String(50), nullable=False)
    description = Column(String(500), default="")
    category = Column(String(50), default="system")
    status = Column(String(20), default="success")  # success, error
    created_at = Column(DateTime, default=_utcnow)
