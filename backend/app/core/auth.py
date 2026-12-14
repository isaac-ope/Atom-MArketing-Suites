"""Crowther SSO authentication — OIDC PKCE flow."""
import secrets
import hashlib
import base64
from datetime import datetime, timedelta, timezone

import httpx
from jose import jwk, jwt
from jose.utils import base64url_decode
from fastapi import HTTPException, Request
from itsdangerous import URLSafeTimedSerializer, BadData

from app.core.config import settings

# Cache for JWKS keys
_jwks_cache = {"keys": None, "fetched_at": None}


def _pkce_challenge(verifier: str) -> str:
    """S256 PKCE challenge from verifier."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def make_pkce_pair():
    """Generate a PKCE code_verifier and challenge."""
    verifier = secrets.token_urlsafe(64)
    challenge = _pkce_challenge(verifier)
    return verifier, challenge


def make_state() -> str:
    """Generate a random state value."""
    return secrets.token_urlsafe(32)


def make_authorize_url(state: str, challenge: str, nonce: str) -> str:
    """Build the Crowther SSO authorize URL."""
    params = (
        f"?response_type=code"
        f"&client_id={settings.sso_client_id}"
        f"&redirect_uri={settings.sso_redirect_uri}"
        f"&scope=openid+profile+email+offline_access"
        f"&state={state}"
        f"&nonce={nonce}"
        f"&code_challenge={challenge}"
        f"&code_challenge_method=S256"
    )
    return f"{settings.sso_issuer}/oauth2/authorize{params}"


async def exchange_code(code: str, verifier: str, nonce: str) -> dict:
    """Exchange authorization code for tokens and return user claims."""
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{settings.sso_issuer}/oauth2/token",
            auth=(settings.sso_client_id, settings.sso_client_secret),
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": settings.sso_redirect_uri,
                "code_verifier": verifier,
            },
        )
    if resp.status_code != 200:
        raise HTTPException(400, f"Token exchange failed: {resp.text}")

    tokens = resp.json()
    id_token = tokens.get("id_token", "")
    claims = _validate_id_token(id_token, nonce)
    return {
        "user": {
            "id": claims["sub"],
            "email": claims.get("email", ""),
            "name": claims.get("name", claims.get("preferred_username", "User")),
            "org_id": claims.get("org_id", ""),
            "org_name": claims.get("org_name", ""),
            "roles": claims.get("roles", []),
        },
        "access_token": tokens["access_token"],
        "refresh_token": tokens.get("refresh_token", ""),
        "expires_in": tokens.get("expires_in", 900),
    }


def _validate_id_token(id_token: str, expected_nonce: str) -> dict:
    """Validate the ID token and return claims."""
    _fetch_jwks()
    headers = jwt.get_unverified_header(id_token)
    kid = headers.get("kid")
    if not kid:
        raise HTTPException(400, "ID token missing kid header")

    key = None
    for k in _jwks_cache["keys"]:
        if k.get("kid") == kid:
            key = k
            break
    if not key:
        raise HTTPException(400, "Unknown signing key kid")

    try:
        claims = jwt.decode(
            id_token,
            jwk.construct(key).to_pem().decode(),
            algorithms=["RS256"],
            audience=settings.sso_client_id,
            issuer=settings.sso_issuer,
            options={"verify_at_hash": False},
        )
    except Exception as e:
        raise HTTPException(401, f"ID token validation failed: {e}")

    # Verify nonce
    if claims.get("nonce") != expected_nonce:
        raise HTTPException(401, "ID token nonce mismatch")

    return claims


def _fetch_jwks():
    """Fetch and cache JWKS keys."""
    now = datetime.now(timezone.utc)
    if _jwks_cache["keys"] and _jwks_cache["fetched_at"]:
        if (now - _jwks_cache["fetched_at"]) < timedelta(hours=1):
            return

    import httpx
    resp = httpx.get(f"{settings.sso_issuer}/.well-known/jwks.json")
    if resp.status_code == 200:
        _jwks_cache["keys"] = resp.json().get("keys", [])
        _jwks_cache["fetched_at"] = now


def validate_access_token(token: str) -> dict:
    """Validate an access token for our API. Returns payload or raises."""
    _fetch_jwks()
    headers = jwt.get_unverified_header(token)
    kid = headers.get("kid")
    if not kid:
        raise HTTPException(401, "Token missing kid")

    key = None
    for k in _jwks_cache["keys"]:
        if k.get("kid") == kid:
            key = k
            break
    if not key:
        raise HTTPException(401, "Unknown signing key")

    try:
        payload = jwt.decode(
            token,
            jwk.construct(key).to_pem().decode(),
            algorithms=["RS256"],
            audience=f"api://atom-marketing-suite",
            issuer=settings.sso_issuer,
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(401, "Token expired")
    except jwt.JWTClaimsError as e:
        raise HTTPException(401, f"Token claims error: {e}")
    except Exception as e:
        raise HTTPException(401, f"Token invalid: {e}")

    return payload


# Session serializer for signed cookies
_serializer = URLSafeTimedSerializer(settings.session_secret_key, salt="session")


def make_session_cookie(data: dict) -> str:
    """Create a signed session cookie value."""
    return _serializer.dumps(data)


def read_session_cookie(cookie: str) -> dict | None:
    """Read and verify a signed session cookie."""
    try:
        return _serializer.loads(cookie, max_age=86400 * 7)  # 7 days
    except BadData:
        return None


def make_dev_session() -> str:
    """Create a dev session cookie for testing without SSO."""
    from app.mock_data.seed import SAMPLE_ORG_ID, SAMPLE_USER_ID
    data = {
        "user_id": SAMPLE_USER_ID,
        "email": "damzy@brightwave.com",
        "name": "Damzy",
        "org_id": SAMPLE_ORG_ID,
        "org_name": "BrightWave Marketing",
        "roles": ["app_admin", "user"],
        "refresh_token": "",
    }
    return _serializer.dumps(data)
