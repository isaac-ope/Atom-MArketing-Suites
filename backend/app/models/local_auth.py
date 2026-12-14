"""Persistent local account credentials, revocable sessions and rate-limit buckets."""
from sqlalchemy import Column, String, Integer, BigInteger, Boolean, Index, ForeignKey
from app.core.database import Base


class LocalCredential(Base):
    __tablename__ = "local_credentials"
    user_id = Column(String, ForeignKey("users.id"), primary_key=True)
    email_key = Column(String(254), nullable=False, unique=True)
    password_hash = Column(String(512), nullable=False)
    enabled = Column(Boolean, nullable=False, default=True)
    updated_at = Column(BigInteger, nullable=False)


class LocalSession(Base):
    __tablename__ = "local_sessions"
    __table_args__ = (Index("ix_local_session_expiry", "expires_at"),)
    digest = Column(String(64), primary_key=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    org_id = Column(String, nullable=False)
    credential_fingerprint = Column(String(64), nullable=False)
    expires_at = Column(BigInteger, nullable=False)
    revoked = Column(Boolean, nullable=False, default=False)


class LoginBucket(Base):
    __tablename__ = "local_login_buckets"
    __table_args__ = (Index("ix_local_bucket_expiry", "expires_at"),)
    key = Column(String(64), primary_key=True)
    attempts = Column(Integer, nullable=False)
    expires_at = Column(BigInteger, nullable=False)
