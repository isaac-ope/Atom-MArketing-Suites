"""Durable, read-only marketing agent definitions, runs and step checkpoints."""
from uuid import uuid4
from sqlalchemy import Column,String,BigInteger,Integer,Boolean,JSON,UniqueConstraint,Index,ForeignKey
from app.core.database import Base
def uid():return str(uuid4())
class AgentDefinition(Base):
    __tablename__="marketing_agents"
    __table_args__=(Index("ix_agent_schedule","enabled","next_run"),)
    id=Column(String,primary_key=True,default=uid)
    org_id=Column(String,nullable=False,index=True)
    name=Column(String,nullable=False)
    configuration=Column(JSON,nullable=False)
    created_by=Column(String,nullable=False)
    enabled=Column(Boolean,nullable=False,default=True)
    interval_minutes=Column(Integer,nullable=True)
    next_run=Column(BigInteger,nullable=True)
    active_run=Column(String,nullable=True)
    created_at=Column(BigInteger,nullable=False)

class AgentRun(Base):
    __tablename__="marketing_agent_runs"
    __table_args__=(UniqueConstraint("agent_id","request_key",name="uq_agent_run_key"),
                    Index("ix_agent_queue","status","created_at"),)
    id=Column(String,primary_key=True,default=uid)
    org_id=Column(String,nullable=False,index=True)
    agent_id=Column(String,ForeignKey("marketing_agents.id"),nullable=False,index=True)
    request_key=Column(String,nullable=False)
    configuration=Column(JSON,nullable=False)
    status=Column(String,nullable=False,default="queued")
    origin=Column(JSON,nullable=False)
    requested_by=Column(String,nullable=False)
    created_at=Column(BigInteger,nullable=False)
    started_at=Column(BigInteger,nullable=True)
    lease_until=Column(BigInteger,nullable=True)
    finished_at=Column(BigInteger,nullable=True)

class AgentCheckpoint(Base):
    __tablename__="marketing_agent_checkpoints"
    __table_args__=(UniqueConstraint("run_id","step_index",name="uq_agent_step"),)
    id=Column(String,primary_key=True,default=uid)
    org_id=Column(String,nullable=False,index=True)
    run_id=Column(String,ForeignKey("marketing_agent_runs.id"),nullable=False,index=True)
    step_index=Column(Integer,nullable=False)
    kind=Column(String,nullable=False)
    status=Column(String,nullable=False,default="queued")
    result=Column(JSON,nullable=True)
    started_at=Column(BigInteger,nullable=True)
    finished_at=Column(BigInteger,nullable=True)
