"""OpenSEO connectivity check; URL is operator configuration, never user input."""
import httpx
from app.core.config import settings


async def check_openseo_health():
    base=(settings.openseo_url or "").strip().rstrip("/")
    if not base:
        return {"configured":False,"reachable":False}
    try:
        async with httpx.AsyncClient(timeout=3.0,follow_redirects=False,trust_env=False) as client:
            async with client.stream("GET",base) as response:
                return {"configured":True,"reachable":200<=response.status_code<400,"status_code":response.status_code}
    except httpx.HTTPError:
        return {"configured":True,"reachable":False}
