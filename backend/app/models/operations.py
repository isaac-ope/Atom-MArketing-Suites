"""Minimal durable operation events and per-replica worker heartbeat records."""
from uuid import uuid4
from sqlalchemy import Column,String,BigInteger,Integer,Index,UniqueConstraint
from app.core.database import Base

class OperationEvent(Base):
    __tablename__="marketing_operation_events"
    __table_args__=(Index("ix_ops_org_time","org_id","created_at","id"),
                    Index("ix_ops_entity","org_id","entity_kind","entity_id","created_at"),)
    id=Column(String(36),primary_key=True,default=lambda:str(uuid4()))
    org_id=Column(String,nullable=False)
    actor_id=Column(String,nullable=True)
    entity_kind=Column(String(40),nullable=False)
    entity_id=Column(String(100),nullable=True)
    outcome=Column(String(40),nullable=False)
    route=Column(String(180),nullable=True)
    method=Column(String(10),nullable=True)
    status_code=Column(Integer,nullable=True)
    elapsed_ms=Column(Integer,nullable=True)
    request_id=Column(String(32),nullable=True)
    trace_id=Column(String(32),nullable=True)
    created_at=Column(BigInteger,nullable=False,index=True)

class WorkerHeartbeat(Base):
    __tablename__="marketing_worker_heartbeats"
    __table_args__=(UniqueConstraint("service","instance",name="uq_worker_instance"),)
    id=Column(String(36),primary_key=True,default=lambda:str(uuid4()))
    service=Column(String(40),nullable=False,index=True)
    instance=Column(String(36),nullable=False)
    seen_at=Column(BigInteger,nullable=False,index=True)
