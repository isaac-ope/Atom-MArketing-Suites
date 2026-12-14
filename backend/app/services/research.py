"""Native read-only organic/analytics APIs and bounded public competitor snapshots."""
from datetime import date
from urllib.parse import quote
from html.parser import HTMLParser
from typing import Literal
from pydantic import Field,SecretStr,model_validator
import hashlib,time
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from app.services.growth import Contract,Short,http_url
from app.services import provider_data as pd,website_scan as ws
from app.core.database import SessionLocal
from app.core.telemetry import record_transition
from app.models.research import CompetitorWatch,CompetitorRun,ResearchRecord
from app.models.user import User,Organization

class GoogleReport(Contract):
    source:Literal["search_console","ga4"]
    property_id:str=Field(min_length=1,max_length=2048)
    access_token:SecretStr=Field(min_length=1,max_length=8192)
    start_date:date
    end_date:date
    @model_validator(mode="after")
    def valid(self):
        if self.start_date>self.end_date or self.end_date>=date.today() or (self.end_date-self.start_date).days>90:
            raise ValueError("Choose a completed period of at most 91 days")
        if self.source=="ga4":
            if not self.property_id.isascii() or not self.property_id.isdigit() or len(self.property_id)>30:raise ValueError("Invalid numeric GA4 property")
        elif self.property_id.startswith("sc-domain:"):
            import re
            if not re.fullmatch(r"sc-domain:[A-Za-z0-9.-]+",self.property_id):raise ValueError("Invalid domain property")
        else:http_url(self.property_id)
        return self

def google_report(body):
    headers={"Authorization":"Bearer "+body.access_token.get_secret_value()}
    with pd.client() as c:
        if body.source=="search_console":
            url="https://www.googleapis.com/webmasters/v3/sites/"+quote(body.property_id,safe="")+"/searchAnalytics/query"
            base={"startDate":body.start_date.isoformat(),"endDate":body.end_date.isoformat(),"dataState":"final","type":"web"}
            totals=pd.call(c,"POST",url,headers=headers,payload={**base,"dimensions":[]}).get("rows",[])
            rows=pd.call(c,"POST",url,headers=headers,payload={**base,"dimensions":["query","page"],"rowLimit":5000}).get("rows",[])
            return {"source":"google_search_console","property":body.property_id,"period":[base["startDate"],base["endDate"]],
                "property_totals":totals,"keyword_page_rows":rows,"row_limit_reached":len(rows)>=5000,
                "limits":["Search Console exposes top rows and may omit anonymized queries. Grouped rows are not complete property totals. Position is an impression-weighted average, not a current SERP rank."]}
        url="https://analyticsdata.googleapis.com/v1beta/properties/"+pd.digits(body.property_id)+":runReport"
        metrics=["sessions","engagedSessions","keyEvents","totalRevenue"]
        data=pd.call(c,"POST",url,headers=headers,payload={
            "dateRanges":[{"startDate":body.start_date.isoformat(),"endDate":body.end_date.isoformat()}],
            "dimensions":[{"name":"sessionSourceMedium"},{"name":"sessionCampaignName"}],
            "metrics":[{"name":m} for m in metrics],"limit":"5000","offset":"0","keepEmptyRows":False})
        rows=data.get("rows",[]);count=int(data.get("rowCount",len(rows)))
        return {"source":"google_analytics_data_api","property":body.property_id,"period":[body.start_date.isoformat(),body.end_date.isoformat()],
            "dimension_headers":data.get("dimensionHeaders",[]),"metric_headers":data.get("metricHeaders",[]),
            "rows":rows,"row_count":count,"truncated":count>len(rows),"metadata":data.get("metadata",{}),
            "limits":["GA4 reports platform-defined session attribution, thresholding and privacy constraints; these are not causal effects. Never sum revenue across currencies."]}

class WatchInput(Contract):
    name:Short
    url:str=Field(min_length=8,max_length=2048)
    interval_hours:int=Field(default=24,ge=12,le=168)
    @model_validator(mode="after")
    def valid(self):
        http_url(self.url);ws.target(self.url);return self

class PageSummary(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.title=[];self.headings=[];self.description="";self.active=None;self.buf=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="meta" and (a.get("name") or "").lower()=="description":self.description=(a.get("content") or "")[:1000]
        if tag in ("title","h1","h2"):self.active=tag;self.buf=[]
    def handle_data(self,data):
        if self.active and sum(map(len,self.buf))<1000:self.buf.append(data[:1000])
    def handle_endtag(self,tag):
        if tag==self.active:
            value=" ".join(" ".join(self.buf).split())[:500]
            if tag=="title":self.title.append(value)
            elif len(self.headings)<30:self.headings.append(value)
            self.active=None;self.buf=[]

def snapshot(url):
    if not ws.LIMIT.acquire(blocking=False):raise ws.ScanRejected("Scanner capacity reached")
    try:
        final,status,ms,body=ws.fetch(url)
        if not body:raise ws.ScanRejected("No public HTML observed")
        p=PageSummary();p.feed(body);p.close()
        content={"title":" ".join(p.title)[:500],"description":p.description,"headings":p.headings}
        return {"source":"public_html_observation","url":final,"status":status,"response_headers_ms":ms,
                "observed":content,"content_hash":hashlib.sha256(body.encode()).hexdigest(),
                "limits":["Single fetched HTML response; dynamic content, private metrics, search rank and competitor revenue are not observed. HTML hash changes may be non-substantive."]}
    finally:ws.LIMIT.release()

def competitor_tick():
    now=int(time.time())
    with SessionLocal() as db:
        db.execute(update(CompetitorRun).where(CompetitorRun.status=="running",CompetitorRun.started_at<now-900).values(status="interrupted"))
        w=db.query(CompetitorWatch).filter(CompetitorWatch.enabled.is_(True),CompetitorWatch.next_run<=now).order_by(CompetitorWatch.next_run).first()
        if not w:db.commit();return False
        slot=w.next_run
        result=db.execute(update(CompetitorWatch).where(CompetitorWatch.id==w.id,CompetitorWatch.next_run==slot,CompetitorWatch.enabled.is_(True))
            .values(next_run=now+w.interval_hours*3600),execution_options={"synchronize_session":False})
        if result.rowcount!=1:db.rollback();return False
        run=CompetitorRun(org_id=w.org_id,watch_id=w.id,scheduled_for=slot,started_at=now,status="running");db.add(run)
        try:
            db.flush();record_transition(db,w.org_id,'competitor',run.id,'claimed');db.commit()
        except IntegrityError:db.rollback();return False
        try:
            member=db.query(User).filter_by(id=w.created_by,org_id=w.org_id).first()
            if not member or "app_admin" not in (member.roles or []) or not db.get(Organization,w.org_id):
                run.status="cancelled";db.commit();return True
            data=snapshot(w.url);db.refresh(w);db.refresh(run)
            if not w.enabled or run.status!="running":run.status="cancelled";db.commit();return True
            prior=db.query(CompetitorRun).filter(CompetitorRun.watch_id==w.id,CompetitorRun.org_id==w.org_id,CompetitorRun.status=="succeeded").order_by(CompetitorRun.started_at.desc()).first()
            prev=db.get(ResearchRecord,prior.record_id) if prior and prior.record_id else None
            data["previous_record_id"]=prev.id if prev else None
            data["changed_fields"]=[k for k,v in data["observed"].items() if prev and prev.payload["observed"].get(k)!=v]
            row=ResearchRecord(org_id=w.org_id,kind="competitor",title=w.name,payload=data,created_by=w.created_by,created_at=now)
            db.add(row);db.flush();run.record_id=row.id;run.status="succeeded";record_transition(db,w.org_id,'competitor',run.id,'succeeded');db.commit()
        except Exception:
            db.rollback();db.execute(update(CompetitorRun).where(CompetitorRun.id==run.id,CompetitorRun.status=="running").values(status="failed"));db.commit()
        return True
