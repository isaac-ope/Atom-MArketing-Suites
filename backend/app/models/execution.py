"""Explicit human-approved, non-retrying campaign pause intents."""
from uuid import uuid4
from sqlalchemy import Column,String,Integer,BigInteger,Boolean,JSON,Text,ForeignKey,UniqueConstraint,Index
from app.core.database import Base


def uid():
    return str(uuid4())


class ExecutionPolicy(Base):
    __tablename__="marketing_execution_policy"
    org_id=Column(String,primary_key=True)
    enabled=Column(Boolean,nullable=False,default=False)
    revision=Column(Integer,nullable=False,default=1)
    daily_limit=Column(Integer,nullable=False,default=1)
    dispatch_day=Column(String(10),nullable=True)
    dispatch_count=Column(Integer,nullable=False,default=0)
    active_intent=Column(String,nullable=True)
    changed_by=Column(String,nullable=False)
    changed_at=Column(BigInteger,nullable=False)


class ExecutionIntent(Base):
    __tablename__="marketing_execution_intents"
    __table_args__=(UniqueConstraint("org_id","request_key",name="uq_marketing_intent_request"),
                    Index("ix_marketing_intent_org_status","org_id","status"),)
    id=Column(String,primary_key=True,default=uid)
    org_id=Column(String,nullable=False)
    request_key=Column(String,nullable=False)
    request_digest=Column(String(64),nullable=False)
    connection_id=Column(String,ForeignKey("marketing_data_connections.id"),nullable=False)
    dataset_id=Column(String,ForeignKey("marketing_datasets.id"),nullable=False)
    campaign_id=Column(String,nullable=False)
    requested_by=Column(String,nullable=False)
    reviewed_by=Column(String,nullable=True)
    executed_by=Column(String,nullable=True)
    policy_revision=Column(Integer,nullable=False)
    connection_digest=Column(String(64),nullable=False)
    preview_fingerprint=Column(String(64),nullable=False)
    preview=Column(JSON,nullable=False)
    reason=Column(Text,nullable=False)
    status=Column(String,nullable=False,default="pending_review")
    created_at=Column(BigInteger,nullable=False)
    expires_at=Column(BigInteger,nullable=False)
    reviewed_at=Column(BigInteger,nullable=True)
    started_at=Column(BigInteger,nullable=True)
    finished_at=Column(BigInteger,nullable=True)
    result=Column(JSON,nullable=True)
