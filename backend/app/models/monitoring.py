"""Persistent schedule and run ledger. All scheduled operations are read-only."""
from uuid import uuid4
from sqlalchemy import Column, String, Integer, BigInteger, Boolean, JSON, ForeignKey, UniqueConstraint, Index
from app.core.database import Base


def uid():
    return str(uuid4())


class MarketingSchedule(Base):
    __tablename__="marketing_schedules"
    __table_args__=(Index("ix_marketing_schedule_due","enabled","next_run"),)
    id=Column(String,primary_key=True,default=uid)
    org_id=Column(String,nullable=False,index=True)
    created_by=Column(String,nullable=False)
    name=Column(String,nullable=False)
    connection_id=Column(String,ForeignKey("marketing_data_connections.id"),nullable=True)
    configuration=Column(JSON,nullable=False)
    interval_minutes=Column(Integer,nullable=False)
    enabled=Column(Boolean,nullable=False,default=True)
    next_run=Column(BigInteger,nullable=False)
    created_at=Column(BigInteger,nullable=False)


class MonitoringRun(Base):
    __tablename__="marketing_monitoring_runs"
    __table_args__=(UniqueConstraint("schedule_id","scheduled_for",name="uq_marketing_schedule_slot"),)
    id=Column(String,primary_key=True,default=uid)
    org_id=Column(String,nullable=False,index=True)
    schedule_id=Column(String,ForeignKey("marketing_schedules.id"),nullable=False,index=True)
    scheduled_for=Column(BigInteger,nullable=False)
    started_at=Column(BigInteger,nullable=False)
    finished_at=Column(BigInteger,nullable=True)
    status=Column(String,nullable=False,default="running")
    dataset_id=Column(String,ForeignKey("marketing_datasets.id"),nullable=True)
    result=Column(JSON,nullable=True)
