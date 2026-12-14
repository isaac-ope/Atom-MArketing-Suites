"""Tenant-owned growth artefacts and observed AI visibility evidence."""
from uuid import uuid4
from sqlalchemy import Column,String,Integer,BigInteger,JSON,UniqueConstraint,Index
from app.core.database import Base


def uid():
    return str(uuid4())


class BrandProfile(Base):
    __tablename__="growth_brand_profiles"
    org_id=Column(String,primary_key=True)
    revision=Column(Integer,nullable=False,default=1)
    payload=Column(JSON,nullable=False)
    updated_by=Column(String,nullable=False)
    updated_at=Column(BigInteger,nullable=False)


class GrowthArtifact(Base):
    __tablename__="growth_artifacts"
    __table_args__=(Index("ix_growth_artifact_org_type","org_id","kind","created_at"),)
    id=Column(String,primary_key=True,default=uid)
    org_id=Column(String,nullable=False)
    kind=Column(String,nullable=False)
    title=Column(String,nullable=False)
    revision=Column(Integer,nullable=False,default=1)
    brand_revision=Column(Integer,nullable=False)
    source=Column(String,nullable=False)
    payload=Column(JSON,nullable=False)
    status=Column(String,nullable=False,default="draft")
    created_by=Column(String,nullable=False)
    updated_by=Column(String,nullable=False)
    created_at=Column(BigInteger,nullable=False)
    updated_at=Column(BigInteger,nullable=False)


class GrowthRevision(Base):
    __tablename__="growth_revisions"
    __table_args__=(UniqueConstraint("artifact_id","revision",name="uq_growth_artifact_revision"),)
    id=Column(String,primary_key=True,default=uid)
    artifact_id=Column(String,nullable=False,index=True)
    org_id=Column(String,nullable=False,index=True)
    revision=Column(Integer,nullable=False)
    payload=Column(JSON,nullable=False)
    status=Column(String,nullable=False)
    actor=Column(String,nullable=False)
    created_at=Column(BigInteger,nullable=False)


class VisibilityStudy(Base):
    __tablename__="growth_visibility_studies"
    __table_args__=(UniqueConstraint("org_id","fingerprint",name="uq_growth_visibility_study"),)
    id=Column(String,primary_key=True,default=uid)
    org_id=Column(String,nullable=False,index=True)
    fingerprint=Column(String(64),nullable=False)
    title=Column(String,nullable=False)
    payload=Column(JSON,nullable=False)
    created_by=Column(String,nullable=False)
    created_at=Column(BigInteger,nullable=False)


class VisibilityProbe(Base):
    """Server-owned receipt for one explicitly requested model observation."""
    __tablename__="growth_visibility_probes"
    __table_args__=(UniqueConstraint("org_id","request_key",name="uq_visibility_probe_request"),)
    id=Column(String,primary_key=True,default=uid)
    org_id=Column(String,nullable=False,index=True)
    request_key=Column(String,nullable=False)
    input_fingerprint=Column(String(64),nullable=False)
    study_id=Column(String,nullable=True,index=True)
    status=Column(String,nullable=False,default="running")
    created_by=Column(String,nullable=False)
    created_at=Column(BigInteger,nullable=False)
