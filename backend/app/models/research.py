"""Immutable organic evidence, statistical model runs and competitor observations."""
from uuid import uuid4
from sqlalchemy import Column,String,BigInteger,Integer,Boolean,JSON,Index,UniqueConstraint
from app.core.database import Base
def uid():return str(uuid4())

class ResearchRecord(Base):
    __tablename__="marketing_research_records"
    __table_args__=(Index("ix_research_org_kind_date","org_id","kind","created_at"),)
    id=Column(String,primary_key=True,default=uid)
    org_id=Column(String,nullable=False)
    kind=Column(String,nullable=False)
    title=Column(String,nullable=False)
    payload=Column(JSON,nullable=False)
    created_at=Column(BigInteger,nullable=False)
    created_by=Column(String,nullable=False)

class CompetitorWatch(Base):
    __tablename__="marketing_competitor_watches"
    __table_args__=(Index("ix_competitor_due","enabled","next_run"),)
    id=Column(String,primary_key=True,default=uid)
    org_id=Column(String,nullable=False,index=True)
    name=Column(String,nullable=False)
    url=Column(String,nullable=False)
    interval_hours=Column(Integer,nullable=False)
    next_run=Column(BigInteger,nullable=False)
    created_by=Column(String,nullable=False)
    enabled=Column(Boolean,nullable=False,default=True)

class CompetitorRun(Base):
    __tablename__="marketing_competitor_runs"
    __table_args__=(UniqueConstraint("watch_id","scheduled_for",name="uq_competitor_slot"),)
    id=Column(String,primary_key=True,default=uid)
    org_id=Column(String,nullable=False,index=True)
    watch_id=Column(String,nullable=False,index=True)
    scheduled_for=Column(BigInteger,nullable=False)
    started_at=Column(BigInteger,nullable=False)
    status=Column(String,nullable=False)
    record_id=Column(String,nullable=True)
