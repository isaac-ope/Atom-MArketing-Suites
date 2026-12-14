"""Main API router with all data endpoints — sync SQLAlchemy."""
from typing import Optional
from fastapi import APIRouter, Request, HTTPException, Depends
from sqlalchemy.orm import Session

from app.core.auth import read_session_cookie
from app.core.database import get_db
from app.models.campaign import Campaign, AdAccount
from app.models.post import SocialPost, SocialAccount
from app.models.analytics import (
    AnalyticsSnapshot, Keyword, WebsitePage, AiInsight, Activity, Notification
)

router = APIRouter(prefix="/api", tags=["api"])


def _get_org(request: Request) -> str:
    cookie = request.cookies.get("session", "")
    if not cookie:
        raise HTTPException(401, "Not authenticated")
    session = read_session_cookie(cookie)
    if not session:
        raise HTTPException(401, "Session expired")
    return session.get("org_id", "")


def _get_user(request: Request) -> dict:
    cookie = request.cookies.get("session", "")
    session = read_session_cookie(cookie) if cookie else None
    if not session:
        raise HTTPException(401, "Not authenticated")
    return session


# =========================================================================
# Dashboard
# =========================================================================

@router.get("/dashboard/summary")
def dashboard_summary(request: Request, db: Session = Depends(get_db)):
    org_id = _get_org(request)
    snap = db.query(AnalyticsSnapshot).filter(
        AnalyticsSnapshot.org_id == org_id
    ).order_by(AnalyticsSnapshot.created_at.desc()).first()

    accounts = db.query(AdAccount).filter(AdAccount.org_id == org_id).all()
    insights = db.query(AiInsight).filter(
        AiInsight.org_id == org_id
    ).order_by(AiInsight.created_at.desc()).limit(4).all()
    activities = db.query(Activity).filter(
        Activity.org_id == org_id
    ).order_by(Activity.created_at.desc()).limit(6).all()

    def _snap(s):
        return {
            "ad_spend": s.total_ad_spend, "impressions": s.total_impressions,
            "clicks": s.total_clicks, "conversions": s.total_conversions,
            "website_visitors": s.total_website_visitors,
            "social_engagement": s.total_social_engagement,
            "revenue": s.total_revenue, "roas": s.roas,
            "changes": {
                "spend": s.spend_change_pct, "impressions": s.impressions_change_pct,
                "clicks": s.clicks_change_pct, "conversions": s.conversions_change_pct,
                "visitors": s.visitors_change_pct, "engagement": s.engagement_change_pct,
                "revenue": s.revenue_change_pct, "roas": s.roas_change,
            },
        }

    return {
        "summary": _snap(snap) if snap else {
            "ad_spend": 0, "impressions": 0, "clicks": 0, "conversions": 0,
            "website_visitors": 0, "social_engagement": 0, "revenue": 0,
            "roas": 0, "changes": {},
        },
        "connected_accounts": [
            {"name": a.account_name, "platform": a.platform,
             "status": "connected" if a.status == "connected"
                       else "pending" if a.status == "pending" else "disconnected"}
            for a in accounts
        ],
        "insights": [{"title": i.title, "description": i.description,
                       "category": i.category, "severity": i.severity} for i in insights],
        "activities": [{"action": a.action, "description": a.description,
                        "category": a.category, "status": a.status,
                        "time": a.created_at.isoformat() if a.created_at else ""}
                       for a in activities],
    }


# =========================================================================
# Campaigns / Advertising
# =========================================================================

@router.get("/campaigns")
def list_campaigns(request: Request, platform: Optional[str] = None,
                   db: Session = Depends(get_db)):
    org_id = _get_org(request)
    q = db.query(Campaign).filter(Campaign.org_id == org_id)
    if platform:
        q = q.filter(Campaign.platform == platform)
    campaigns = q.order_by(Campaign.created_at.desc()).all()
    return [
        {"id": c.id, "name": c.name, "platform": c.platform,
         "status": c.status, "budget": c.budget_monthly,
         "impressions": c.impressions, "clicks": c.clicks,
         "conversions": c.conversions, "spend": c.spend,
         "revenue": c.revenue,
         "roas": round(c.revenue / c.spend, 1) if c.spend else 0}
        for c in campaigns
    ]


@router.get("/campaigns/summary")
def campaign_summary(request: Request, platform: Optional[str] = None,
                     db: Session = Depends(get_db)):
    org_id = _get_org(request)
    q = db.query(Campaign).filter(Campaign.org_id == org_id)
    if platform:
        q = q.filter(Campaign.platform == platform)
    campaigns = q.all()
    totals = {"impressions": 0, "clicks": 0, "conversions": 0, "spend": 0, "revenue": 0}
    for c in campaigns:
        for k in totals:
            totals[k] += getattr(c, k, 0)
    return {
        **totals,
        "roas": round(totals["revenue"] / totals["spend"], 1) if totals["spend"] else 0,
        "campaigns_count": len(campaigns),
        "active_count": sum(1 for c in campaigns if c.status == "active"),
    }


# =========================================================================
# Social Media Posts
# =========================================================================

@router.get("/social/posts")
def list_posts(request: Request, status: Optional[str] = None,
               db: Session = Depends(get_db)):
    org_id = _get_org(request)
    q = db.query(SocialPost).filter(SocialPost.org_id == org_id)
    if status:
        q = q.filter(SocialPost.status == status)
    posts = q.order_by(SocialPost.created_at.desc()).all()
    return [
        {"id": p.id, "title": p.title, "content": p.content,
         "platform": p.platform, "status": p.status,
         "engagement": p.engagement, "reach": p.reach,
         "likes": p.likes, "shares": p.shares, "comments": p.comments,
         "scheduled_at": p.scheduled_at.isoformat() if p.scheduled_at else None,
         "published_at": p.published_at.isoformat() if p.published_at else None}
        for p in posts
    ]


@router.get("/social/accounts")
def social_accounts(request: Request, db: Session = Depends(get_db)):
    org_id = _get_org(request)
    accounts = db.query(SocialAccount).filter(SocialAccount.org_id == org_id).all()
    return [{"platform": a.platform, "name": a.account_name,
             "followers": a.followers, "engagement_rate": a.engagement_rate,
             "status": a.status} for a in accounts]


# =========================================================================
# SEO
# =========================================================================

@router.get("/seo/overview")
def seo_overview(request: Request, db: Session = Depends(get_db)):
    org_id = _get_org(request)
    keywords = db.query(Keyword).filter(Keyword.org_id == org_id).all()
    pages = db.query(WebsitePage).filter(WebsitePage.org_id == org_id).all()
    total_traffic = sum(p.views for p in pages)
    avg_pos = sum(k.current_position for k in keywords) / len(keywords) if keywords else 0
    return {
        "organic_traffic": total_traffic, "keywords_tracked": len(keywords),
        "avg_position": round(avg_pos, 1), "site_health": 87,
        "issues": {"critical": 4, "warnings": 5, "opportunities": 3},
        "top_pages": [{"url": p.url, "title": p.title, "views": p.views,
                        "position": p.avg_position}
                       for p in sorted(pages, key=lambda x: x.views, reverse=True)[:5]],
        "keywords": [{"keyword": k.keyword, "position": k.current_position,
                       "previous": k.previous_position, "volume": k.search_volume,
                       "change": k.previous_position - k.current_position}
                      for k in sorted(keywords, key=lambda x: x.current_position)[:10]],
    }


@router.get("/seo/keywords")
def list_keywords(request: Request, db: Session = Depends(get_db)):
    org_id = _get_org(request)
    keywords = db.query(Keyword).filter(Keyword.org_id == org_id)\
                  .order_by(Keyword.current_position).all()
    top_3 = sum(1 for k in keywords if k.current_position <= 3)
    top_10 = sum(1 for k in keywords if k.current_position <= 10)
    avg = sum(k.current_position for k in keywords) / len(keywords) if keywords else 0
    return {
        "top_3": top_3, "top_10": top_10, "top_30": len(keywords),
        "avg_position": round(avg, 1),
        "keywords": [{"keyword": k.keyword, "position": k.current_position,
                       "previous": k.previous_position, "volume": k.search_volume,
                       "url": k.url} for k in keywords],
    }


@router.get("/seo/engine-status")
async def seo_engine_status(request: Request):
    """Report connectivity to the OpenSEO engine container."""
    _get_org(request)
    from app.services.openseo_client import check_openseo_health
    return await check_openseo_health()


# =========================================================================
# Website
# =========================================================================

@router.get("/website/pages")
def website_pages(request: Request, db: Session = Depends(get_db)):
    org_id = _get_org(request)
    pages = db.query(WebsitePage).filter(WebsitePage.org_id == org_id)\
              .order_by(WebsitePage.views.desc()).all()
    return [{"id": p.id, "title": p.title, "url": p.url, "status": p.status,
             "views": p.views, "position": p.avg_position,
             "last_updated": p.last_updated.isoformat() if p.last_updated else None}
            for p in pages]


@router.get("/website/performance")
def website_performance(request: Request):
    _get_org(request)
    return {"lcp": 2.1, "fid": 42, "cls": 0.08, "uptime": 99.8,
            "total_pages": 24, "monthly_visitors": 43200,
            "avg_load_time": 1.8, "bounce_rate": 34}


# =========================================================================
# AI Visibility
# =========================================================================

@router.get("/ai-visibility/overview")
def ai_visibility(request: Request):
    _get_org(request)
    return {"ai_mentions": 342, "sentiment": "Positive", "sentiment_pct": 86,
            "chatgpt_mentions": 124, "gemini_mentions": 89,
            "total_citations": 86, "citation_accuracy": 94,
            "citation_directories": 12, "citation_discrepancies": 5}


# =========================================================================
# Analytics & Reports
# =========================================================================

@router.get("/analytics/history")
def analytics_history(request: Request, db: Session = Depends(get_db)):
    org_id = _get_org(request)
    snaps = db.query(AnalyticsSnapshot).filter(AnalyticsSnapshot.org_id == org_id)\
               .order_by(AnalyticsSnapshot.created_at.desc()).limit(12).all()
    return [{"period": s.period, "period_start": s.period_start.isoformat(),
             "period_end": s.period_end.isoformat(), "spend": s.total_ad_spend,
             "impressions": s.total_impressions, "clicks": s.total_clicks,
             "conversions": s.total_conversions, "revenue": s.total_revenue,
             "roas": s.roas} for s in snaps]


# =========================================================================
# Integrations
# =========================================================================

@router.get("/integrations")
def get_integrations(request: Request, db: Session = Depends(get_db)):
    org_id = _get_org(request)
    accounts = db.query(AdAccount).filter(AdAccount.org_id == org_id).all()
    return [{"platform": a.platform, "name": a.account_name, "status": a.status}
            for a in accounts]


# =========================================================================
# Notifications
# =========================================================================

@router.get("/notifications")
def get_notifications(request: Request, db: Session = Depends(get_db)):
    org_id = _get_org(request)
    notifs = db.query(Notification).filter(Notification.org_id == org_id)\
               .order_by(Notification.created_at.desc()).limit(10).all()
    unread = sum(1 for n in notifs if not n.read)
    return {"unread_count": unread, "items": [
        {"id": n.id, "title": n.title, "description": n.description,
         "category": n.category, "read": n.read,
         "created_at": n.created_at.isoformat() if n.created_at else None}
        for n in notifs
    ]}


# =========================================================================
# Billing
# =========================================================================

@router.get("/billing")
def get_billing(request: Request):
    _get_org(request)
    return {"plan": "Growth Plan", "monthly_cost": 149, "next_billing": "2027-01-15",
            "usage": {
                "ai_queries": {"used": 4200, "limit": 10000, "pct": 42},
                "posts": {"used": 180, "limit": 1000, "pct": 18},
                "storage": {"used": 3.1, "limit": 10, "unit": "GB", "pct": 31},
            }}


# =========================================================================
# Settings
# =========================================================================

@router.get("/settings")
def get_settings(request: Request):
    session = _get_user(request)
    return {"business_name": "BrightWave Marketing",
            "email": session.get("email", ""), "timezone": "UTC+01:00"}


# =========================================================================
# Phase 3: Website Scan, AI Agent Chat, Integrations & Billing Actions
# =========================================================================

@router.post("/scan")
async def website_scan(request: Request):
    """Run a 5-point Ryze-style website diagnostic scan."""
    _get_org(request)
    body = await request.json()
    url = str(body.get("url", "https://brightwave.com"))
    from app.services.openseo_client import run_website_scan
    return await run_website_scan(url)


@router.post("/agent/chat")
async def agent_chat(request: Request, db: Session = Depends(get_db)):
    """AI Marketing Agent endpoint — uses OpenRouter if configured, else DB context."""
    org_id = _get_org(request)
    body = await request.json()
    prompt = str(body.get("prompt", "")).strip()
    if not prompt:
        raise HTTPException(400, "Prompt is required")

    from app.core.config import settings
    if settings.openrouter_api_key:
        import httpx
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    "https://openrouter.ai/api/v1/chat/completions",
                    headers={"Authorization": f"Bearer {settings.openrouter_api_key}"},
                    json={
                        "model": settings.openrouter_model,
                        "messages": [
                            {"role": "system", "content": "You are Atom, an autonomous AI marketing assistant. Keep answers concise, actionable, and grounded in marketing metrics."},
                            {"role": "user", "content": prompt},
                        ],
                    },
                )
                if resp.status_code < 400:
                    data = resp.json()
                    content = data["choices"][0]["message"]["content"]
                    return {"source": "openrouter", "reply": content, "approval": None}
        except Exception:
            pass

    campaigns = db.query(Campaign).filter(Campaign.org_id == org_id).count()
    keywords = db.query(Keyword).filter(Keyword.org_id == org_id).count()
    return {
        "source": "workspace-context",
        "reply": (
            f"I analysed your workspace ({campaigns} active campaigns, {keywords} tracked keywords) for: **{prompt}**.\n"
            "• **Top opportunity:** Google Search Brand is outperforming ROAS targets.\n"
            "• **Next action:** Connect `OPENROUTER_API_KEY` in `.env` for live LLM reasoning."
        ),
        "approval": None,
    }


@router.post("/integrations/{provider}/toggle")
def toggle_integration(provider: str, request: Request, db: Session = Depends(get_db)):
    """Toggle an integration connection state in the workspace."""
    org_id = _get_org(request)
    acct = db.query(AdAccount).filter(
        AdAccount.org_id == org_id, AdAccount.platform == provider
    ).first()
    if acct:
        acct.status = "disconnected" if acct.status == "connected" else "connected"
        db.commit()
        return {"provider": provider, "status": acct.status}
    return {"provider": provider, "status": "connected"}


@router.post("/billing/plan")
async def update_billing_plan(request: Request, db: Session = Depends(get_db)):
    """Update workspace subscription plan."""
    org_id = _get_org(request)
    body = await request.json()
    plan = str(body.get("plan", "growth")).lower()
    from app.models.user import Organization
    org = db.query(Organization).filter(Organization.id == org_id).first()
    if org:
        org.plan = plan
        db.commit()
    return {"org_id": org_id, "plan": plan, "status": "updated"}
