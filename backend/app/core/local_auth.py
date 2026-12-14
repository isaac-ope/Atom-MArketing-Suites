"""Local authentication for independent self-hosted installations.

No public signup, default password, external identity provider, or email service is required.
Operators provision accounts using the CLI. Passwords use Argon2id, and cookies
reference revocable server-side sessions.
"""
import hashlib
import hmac
import re
import secrets
import threading
import time
from argon2 import PasswordHasher, Type
from argon2.exceptions import VerifyMismatchError, VerificationError, InvalidHashError
from sqlalchemy import delete, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from app.core.config import settings
from app.models.local_auth import LocalCredential, LocalSession, LoginBucket
from app.models.user import User, Organization

HASHER = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2, hash_len=32, salt_len=16, type=Type.ID)
HASH_SLOTS = threading.BoundedSemaphore(2)
DUMMY_HASH = HASHER.hash(secrets.token_urlsafe(32))
SESSION_SECONDS = 3600


def email_key(value: str) -> str:
    value = value.strip().casefold()
    if len(value) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
        raise ValueError("Enter a valid email address")
    return value


def check_password_length(value: str, *, new=False):
    size = len(value.encode("utf-8"))
    if size > 1024 or size < (15 if new else 1):
        raise ValueError("Use a passphrase of at least 15 characters and no more than 1024 UTF-8 bytes")
    if new and len(value) < 15:
        raise ValueError("Use a passphrase of at least 15 characters")


def hash_password(value: str) -> str:
    check_password_length(value, new=True)
    with HASH_SLOTS:
        return HASHER.hash(value)


def verify_password(encoded: str, password: str) -> bool:
    check_password_length(password)
    if not HASH_SLOTS.acquire(timeout=2):
        return False
    try:
        return HASHER.verify(encoded, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False
    finally:
        HASH_SLOTS.release()


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def bucket_key(label: str, window: int) -> str:
    return hmac.new(settings.session_secret_key.encode(), f"{label}:{window}".encode(), hashlib.sha256).hexdigest()


def consume_bucket(db, label: str, *, seconds: int, limit: int, now: int) -> bool:
    """Atomic bounded increment on SQLite/PostgreSQL. Fail closed on other dialects."""
    window = now // seconds
    key = bucket_key(label, window)
    dialect = db.get_bind().dialect.name
    insert = pg_insert if dialect == "postgresql" else sqlite_insert if dialect == "sqlite" else None
    if insert is None:
        raise RuntimeError("Local authentication requires SQLite or PostgreSQL")
    stmt = insert(LoginBucket).values(key=key, attempts=1, expires_at=(window+1)*seconds)
    stmt = stmt.on_conflict_do_update(index_elements=[LoginBucket.key],
        set_={"attempts":LoginBucket.attempts+1}, where=LoginBucket.attempts<limit)
    result = db.execute(stmt)
    return result.rowcount == 1


def allow_login(db, email: str, now: int) -> bool:
    # Global bucket before account-specific bucket limits unbounded storage growth.
    db.execute(delete(LoginBucket).where(LoginBucket.expires_at <= now))
    global_ok = consume_bucket(db, "instance", seconds=60, limit=120, now=now)
    account_ok = global_ok and consume_bucket(db, "account:"+email, seconds=600, limit=5, now=now)
    db.commit()
    return account_ok


def authenticate(db, email: str, password: str):
    try:
        key = email_key(email)
        check_password_length(password)
    except ValueError:
        return None
    credential = db.query(LocalCredential).filter_by(email_key=key).first()
    current_hash = credential.password_hash if credential and credential.enabled else DUMMY_HASH
    valid = verify_password(current_hash, password)
    if not valid or not credential:
        return None
    db.refresh(credential)
    if not credential.enabled or credential.password_hash != current_hash:
        return None
    user = db.get(User, credential.user_id)
    if not user or user.org_id == "org-demo-001" or not db.get(Organization, user.org_id):
        return None
    return user, token_digest(current_hash)


def issue_session(db, user, credential_fingerprint: str, now=None) -> str:
    now = int(time.time()) if now is None else now
    token = secrets.token_urlsafe(32)
    db.execute(delete(LocalSession).where(LocalSession.expires_at <= now))
    db.add(LocalSession(digest=token_digest(token), user_id=user.id, org_id=user.org_id,
                        credential_fingerprint=credential_fingerprint, expires_at=now+SESSION_SECONDS, revoked=False))
    db.commit()
    return token


def valid_session(db, claims: dict, now=None) -> bool:
    now = int(time.time()) if now is None else now
    sid = claims.get("local_sid")
    if not isinstance(sid,str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}",sid):
        return False
    record = db.get(LocalSession,token_digest(sid))
    credential = db.get(LocalCredential,claims.get("user_id"))
    return bool(record and credential and credential.enabled and not record.revoked and record.expires_at>now
                and hmac.compare_digest(record.credential_fingerprint,token_digest(credential.password_hash))
                and record.user_id==claims.get("user_id") and record.org_id==claims.get("org_id"))


def revoke_session(db, token: str):
    if isinstance(token,str) and re.fullmatch(r"[A-Za-z0-9_-]{43}",token):
        db.execute(update(LocalSession).where(LocalSession.digest==token_digest(token)).values(revoked=True))
        db.commit()


def revoke_user_sessions(db, user_id: str):
    db.execute(update(LocalSession).where(LocalSession.user_id==user_id).values(revoked=True))
