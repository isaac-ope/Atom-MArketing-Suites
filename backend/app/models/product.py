"""Additive product workspace tables; no changes to existing table schemas."""
from uuid import uuid4
from sqlalchemy import Column,String,Integer,BigInteger,JSON,Text,ForeignKey,Index,UniqueConstraint
from app.core.database import Base

def uid():return str(uuid4())

class Conversation(Base):
    __tablename__="marketing_conversations"
    __table_args__=(Index("ix_conversation_owner_updated","org_id","owner_id","updated_at"),)
    id=Column(String,primary_key=True,default=uid)
    org_id=Column(String,nullable=False)
    owner_id=Column(String,nullable=False)
    title=Column(String(160),nullable=False)
    revision=Column(Integer,nullable=False,default=0)
    active_turn=Column(String,nullable=True)
    created_at=Column(BigInteger,nullable=False)
    updated_at=Column(BigInteger,nullable=False)

class ConversationTurn(Base):
    __tablename__="marketing_conversation_turns"
    __table_args__=(UniqueConstraint("thread_id","request_key",name="uq_chat_turn_key"),
                    UniqueConstraint("thread_id","sequence",name="uq_chat_turn_sequence"),
                    Index("ix_chat_turn_org_thread","org_id","thread_id","sequence"))
    id=Column(String,primary_key=True,default=uid)
    thread_id=Column(String,ForeignKey("marketing_conversations.id"),nullable=False)
    org_id=Column(String,nullable=False)
    sequence=Column(Integer,nullable=False)
    request_key=Column(String,nullable=False)
    digest=Column(String(64),nullable=False)
    input=Column(JSON,nullable=False)
    status=Column(String,nullable=False,default="running")
    result=Column(JSON,nullable=True)
    created_at=Column(BigInteger,nullable=False)
    finished_at=Column(BigInteger,nullable=True)

class CampaignPlan(Base):
    __tablename__="marketing_campaign_plans"
    __table_args__=(Index("ix_campaign_plan_org_updated","org_id","updated_at"),)
    id=Column(String,primary_key=True,default=uid)
    org_id=Column(String,nullable=False)
    revision=Column(Integer,nullable=False,default=1)
    payload=Column(JSON,nullable=False)
    status=Column(String,nullable=False,default="draft")
    created_by=Column(String,nullable=False)
    updated_by=Column(String,nullable=False)
    created_at=Column(BigInteger,nullable=False)
    updated_at=Column(BigInteger,nullable=False)
