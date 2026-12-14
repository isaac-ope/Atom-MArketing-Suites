"""First-party contacts, immutable landing releases, and event receipts."""
from uuid import uuid4
from sqlalchemy import Column,String,Integer,BigInteger,Boolean,JSON,Text,UniqueConstraint,Index
from app.core.database import Base

def uid():
    return str(uuid4())

class Contact(Base):
    __tablename__="marketing_contacts"
    __table_args__=(UniqueConstraint("org_id","email_key",name="uq_marketing_contact_email"),)
    id=Column(String,primary_key=True,default=uid)
    org_id=Column(String,nullable=False,index=True)
    email_key=Column(String(254),nullable=False)
    name=Column(String(160),nullable=False,default="")
    stage=Column(String,nullable=False,default="lead")
    consent=Column(String,nullable=False,default="none")
    revision=Column(Integer,nullable=False,default=1)
    tags=Column(JSON,nullable=False,default=list)
    created_at=Column(BigInteger,nullable=False)
    updated_at=Column(BigInteger,nullable=False)

class ConsentEvent(Base):
    __tablename__="marketing_consent_events"
    id=Column(String,primary_key=True,default=uid)
    org_id=Column(String,nullable=False,index=True)
    contact_id=Column(String,nullable=False,index=True)
    status=Column(String,nullable=False)
    evidence=Column(Text,nullable=False)
    actor=Column(String,nullable=False)
    created_at=Column(BigInteger,nullable=False)

class LandingRelease(Base):
    __tablename__="marketing_landing_releases"
    id=Column(String,primary_key=True,default=uid)
    org_id=Column(String,nullable=False,index=True)
    slug=Column(String(80),nullable=False,unique=True)
    title=Column(String,nullable=False)
    revision=Column(Integer,nullable=False,default=1)
    variants=Column(JSON,nullable=False)
    privacy_url=Column(String,nullable=False)
    active=Column(Boolean,nullable=False,default=True)
    created_by=Column(String,nullable=False)
    created_at=Column(BigInteger,nullable=False)

class Exposure(Base):
    __tablename__="marketing_landing_exposures"
    __table_args__=(Index("ix_landing_exposure_release_time","release_id","created_at"),)
    id=Column(String,primary_key=True,default=uid)
    org_id=Column(String,nullable=False,index=True)
    release_id=Column(String,nullable=False)
    variant=Column(Integer,nullable=False)
    tags=Column(JSON,nullable=False)
    created_at=Column(BigInteger,nullable=False)
    converted_at=Column(BigInteger,nullable=True)

class Touch(Base):
    __tablename__="marketing_contact_touches"
    __table_args__=(UniqueConstraint("org_id","event_key",name="uq_contact_touch_key"),)
    id=Column(String,primary_key=True,default=uid)
    org_id=Column(String,nullable=False,index=True)
    contact_id=Column(String,nullable=False,index=True)
    event_key=Column(String,nullable=False)
    source=Column(String,nullable=False)
    medium=Column(String,nullable=False)
    campaign=Column(String,nullable=False)
    occurred_at=Column(BigInteger,nullable=False)
    provenance=Column(String,nullable=False)

class Conversion(Base):
    __tablename__="marketing_conversions"
    __table_args__=(UniqueConstraint("org_id","event_key",name="uq_marketing_conversion_key"),)
    id=Column(String,primary_key=True,default=uid)
    org_id=Column(String,nullable=False,index=True)
    contact_id=Column(String,nullable=False,index=True)
    event_key=Column(String,nullable=False)
    value_minor=Column(BigInteger,nullable=False)
    currency=Column(String(3),nullable=False)
    occurred_at=Column(BigInteger,nullable=False)
