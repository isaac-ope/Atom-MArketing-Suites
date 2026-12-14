"""Tenant-owned generated media and external generation receipts."""
from uuid import uuid4
from sqlalchemy import Column,String,BigInteger,Text,LargeBinary,JSON,UniqueConstraint,Index
from app.core.database import Base
def uid():return str(uuid4())

class MediaJob(Base):
    __tablename__="marketing_media_jobs"
    __table_args__=(UniqueConstraint("org_id","request_key",name="uq_media_request"),)
    id=Column(String,primary_key=True,default=uid)
    org_id=Column(String,nullable=False,index=True)
    kind=Column(String,nullable=False)
    prompt=Column(Text,nullable=False)
    request_key=Column(String,nullable=False)
    fingerprint=Column(String(64),nullable=False)
    configuration_digest=Column(String(64),nullable=False)
    provider_id=Column(String,nullable=True)
    status=Column(String,nullable=False)
    created_by=Column(String,nullable=False)
    created_at=Column(BigInteger,nullable=False)
    receipt=Column(JSON,nullable=True)
    content=Column(LargeBinary,nullable=True)
    mime=Column(String,nullable=True)
    size=Column(BigInteger,nullable=True)
