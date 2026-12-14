"""Mock data loader — seeds the database with realistic sample data."""
import uuid
from datetime import datetime, timezone, timedelta
from sqlalchemy.orm import Session

from app.models.user import Organization, User
from app.models.campaign import Campaign, AdAccount
from app.models.post import SocialPost, SocialAccount
from app.models.analytics import AnalyticsSnapshot, Keyword, WebsitePage, AiInsight, Activity, Notification
from app.core.database import SessionLocal


def _utcnow():
    return datetime.now(timezone.utc)


def _days_ago(n):
    return _utcnow() - timedelta(days=n)


def _hours_ago(n):
    return _utcnow() - timedelta(hours=n)


SAMPLE_ORG_ID = "org-demo-001"
SAMPLE_USER_ID = "demo-user-001"


def seed_database(db: Session):
    """Seed database with mock data if empty."""
    from sqlalchemy import func

    count = db.query(func.count(Organization.id)).scalar()
    if count and count > 0:
        return  # already seeded

    # --- Organization ---
    org = Organization(id=SAMPLE_ORG_ID, name="BrightWave Marketing", plan="growth")
    db.add(org)

    # --- User ---
    db.add(User(
        id=SAMPLE_USER_ID, email="damzy@brightwave.com", name="Damzy",
        org_id=SAMPLE_ORG_ID, roles=["app_admin", "user"],
        business_name="BrightWave Marketing", timezone="UTC+01:00",
    ))

    # --- Ad Accounts ---
    for plat, name in [("google","Google Ads"),("meta","Meta Ads"),("instagram","Instagram"),
                        ("linkedin","LinkedIn Ads"),("search_console","Google Search Console"),
                        ("analytics","Google Analytics")]:
        db.add(AdAccount(org_id=SAMPLE_ORG_ID, platform=plat, account_name=name, status="connected"))
    db.add(AdAccount(org_id=SAMPLE_ORG_ID, platform="tiktok", account_name="TikTok Ads", status="pending"))
    db.add(AdAccount(org_id=SAMPLE_ORG_ID, platform="shopify", account_name="Shopify", status="disconnected"))

    # --- Campaigns ---
    for name, plat, status, budget, impr, clk, conv, sp, rev in [
        ("Holiday Sale 2026","google","active",5000,215000,12800,847,3120,22464),
        ("Brand Awareness Q4","google","active",3200,142000,7200,420,1850,11100),
        ("Retargeting Flow","google","paused",2100,66000,3800,280,1450,8700),
        ("Social Campaign Q4","meta","active",2800,312000,8200,580,2400,10800),
        ("Professional Services","linkedin","active",1800,98000,3100,124,1200,4560),
        ("Content Promotion","linkedin","active",900,42000,1500,40,650,1950),
    ]:
        db.add(Campaign(org_id=SAMPLE_ORG_ID, name=name, platform=plat, status=status,
            budget_monthly=budget, impressions=impr, clicks=clk, conversions=conv,
            spend=sp, revenue=rev))

    # --- Social Posts ---
    for title, plat, status, eng, reach, likes, shares, comments, sched in [
        ("Behind-the-scenes video","instagram","published",1247,8300,892,45,310,None),
        ("Quarterly update","linkedin","published",843,12100,620,120,103,None),
        ("Product launch teaser","instagram","published",2156,14700,1540,89,527,None),
        ("Customer story","facebook","published",534,5200,380,42,112,None),
        ("Product feature highlight","instagram","scheduled",0,0,0,0,0,_utcnow()+timedelta(hours=18)),
        ("Industry insights article","linkedin","draft",0,0,0,0,0,None),
        ("Customer testimonial","facebook","draft",0,0,0,0,0,None),
        ("Holiday promotion","facebook","scheduled",0,0,0,0,0,_utcnow()+timedelta(days=5)),
        ("Year in review","linkedin","scheduled",0,0,0,0,0,_utcnow()+timedelta(days=8)),
    ]:
        db.add(SocialPost(org_id=SAMPLE_ORG_ID, title=title, content=title, platform=plat,
            status=status, engagement=eng, reach=reach, likes=likes, shares=shares,
            comments=comments, scheduled_at=sched,
            published_at=_days_ago(1) if status=="published" else None))

    # --- Social Accounts ---
    for plat, name, fol, er in [("instagram","BrightWave IG",12400,5.2),("linkedin","BrightWave LI",7200,3.8),
                                ("facebook","BrightWave FB",5000,2.1),("tiktok","BrightWave TT",0,0)]:
        db.add(SocialAccount(org_id=SAMPLE_ORG_ID, platform=plat, account_name=name, followers=fol, engagement_rate=er))

    # --- Analytics ---
    db.add(AnalyticsSnapshot(org_id=SAMPLE_ORG_ID, period="monthly",
        period_start=_days_ago(30), period_end=_utcnow(),
        total_ad_spend=12430, total_impressions=847000, total_clicks=24100,
        total_conversions=1847, total_website_visitors=43200, total_social_engagement=18600,
        total_revenue=84200, roas=6.8,
        spend_change_pct=8.2, impressions_change_pct=12.4, clicks_change_pct=-2.1,
        conversions_change_pct=5.6, visitors_change_pct=7.9, engagement_change_pct=15.3,
        revenue_change_pct=9.4, roas_change=1.2))

    # --- Keywords ---
    for kw, pos, prev, vol, url in [
        ("digital marketing services",3,2,8400,"/services/digital-marketing"),
        ("seo guide 2026",2,3,6100,"/blog/seo-guide-2026"),
        ("marketing agency pricing",5,4,4700,"/pricing"),
        ("social media management",4,5,5200,"/services/social-media"),
        ("content marketing strategy",6,6,3800,"/blog/content-strategy"),
        ("ppc advertising tips",7,9,2100,"/blog/ppc-tips"),
        ("email marketing automation",8,10,1800,"/services/email"),
    ]:
        db.add(Keyword(org_id=SAMPLE_ORG_ID, keyword=kw, current_position=pos,
            previous_position=prev, search_volume=vol, url=url))

    # --- Website Pages ---
    for title, url, status, views, pos in [
        ("Home","/","published",12400,1),("About","/about","published",3100,4),
        ("Services","/services","published",8400,3),
        ("Blog - SEO Guide 2026","/blog/seo-guide-2026","published",6100,2),
        ("Blog - New post","/blog/new-post","draft",0,0),
    ]:
        db.add(WebsitePage(org_id=SAMPLE_ORG_ID, title=title, url=url,
            status=status, views=views, avg_position=pos))

    # --- AI Insights ---
    for cat, sev, title, desc in [
        ("ads","positive","Google Ads performing well","Your Search campaign is 23% above ROAS target. Consider increasing budget."),
        ("ads","warning","Campaign needs attention","Meta Ads CPL increased 18% this week. Review audience targeting."),
        ("seo","info","SEO opportunity detected","18 keywords moved into positions 4-10. Publish new content to capture traffic."),
        ("social","positive","Content recommendation","Your blog traffic is up 34%. Create a follow-up post on related topics."),
    ]:
        db.add(AiInsight(org_id=SAMPLE_ORG_ID, category=cat, severity=sev, title=title, description=desc))

    # --- Activities ---
    for action, desc, cat, status, ts in [
        ("Campaign created","Holiday Sale 2026 on Google Ads","campaign","success",_hours_ago(2)),
        ("Post published","Product launch teaser on Instagram","social","success",_hours_ago(4)),
        ("SEO audit completed","Full site scan found 12 issues","seo","success",_hours_ago(6)),
        ("AI recommendation","New content opportunities identified","ai","success",_hours_ago(8)),
        ("Scheduled post failed","LinkedIn connection issue","social","error",_hours_ago(12)),
        ("Account connected","TikTok Ads integration","integration","success",_days_ago(1)),
    ]:
        db.add(Activity(org_id=SAMPLE_ORG_ID, action=action, description=desc,
            category=cat, status=status, created_at=ts))

    # --- Notifications ---
    db.add(Notification(org_id=SAMPLE_ORG_ID, title="New insights available",
        description="AI has identified 3 new marketing opportunities.", category="insight"))
    db.add(Notification(org_id=SAMPLE_ORG_ID, title="Campaign ending soon",
        description="Your 'Holiday Sale 2026' campaign budget is at 85%.", category="alert"))
    db.add(Notification(org_id=SAMPLE_ORG_ID, title="Connection issue",
        description="TikTok Ads integration needs re-authentication.", category="warning"))

    db.commit()
    print("Database seeded with mock data.")
