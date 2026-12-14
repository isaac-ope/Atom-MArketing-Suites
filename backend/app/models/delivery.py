"""Immutable delivery plans, separately approved and durably queued."""
from uuid import uuid4
from sqlalchemy import Column,String,Integer,BigInteger,Boolean,JSON,Text,UniqueConstraint,Index
from app.core.database import Base
def uid():return str(uuid4())

class SocialConnection(Base):
    __tablename__="marketing_social_connections"
    __table_args__=(UniqueConstraint("org_id","provider","account_id",name="uq_social_account"),)
    id=Column(String,primary_key=True,default=uid)
    org_id=Column(String,nullable=False,index=True)
    provider=Column(String,nullable=False)
    account_id=Column(String,nullable=False)
    name=Column(String,nullable=False)
    secret=Column(Text,nullable=False)
    endpoint=Column(String,nullable=False)
    enabled=Column(Boolean,nullable=False,default=True)
    created_at=Column(BigInteger,nullable=False)

class DeliveryPlan(Base):
    __tablename__="marketing_delivery_plans"
    id=Column(String,primary_key=True,default=uid)
    org_id=Column(String,nullable=False,index=True)
    kind=Column(String,nullable=False)
    title=Column(String,nullable=False)
    payload=Column(JSON,nullable=False)
    fingerprint=Column(String(64),nullable=False)
    status=Column(String,nullable=False,default="pending_review")
    requested_by=Column(String,nullable=False)
    reviewed_by=Column(String,nullable=True)
    created_at=Column(BigInteger,nullable=False)
    approved_at=Column(BigInteger,nullable=True)

class DeliveryJob(Base):
    __tablename__="marketing_delivery_jobs"
    __table_args__=(UniqueConstraint("plan_id","recipient_key","step",name="uq_delivery_plan_recipient_step"),
                    Index("ix_delivery_due","status","due_at"),)
    id=Column(String,primary_key=True,default=uid)
    org_id=Column(String,nullable=False,index=True)
    plan_id=Column(String,nullable=False,index=True)
    recipient_key=Column(String,nullable=False)
    step=Column(Integer,nullable=False)
    due_at=Column(BigInteger,nullable=False)
    status=Column(String,nullable=False,default="queued")
    started_at=Column(BigInteger,nullable=True)
    finished_at=Column(BigInteger,nullable=True)
    receipt=Column(JSON,nullable=True)
