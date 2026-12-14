"""Read-only native Google Ads and Meta Ads connections.
Fixed hosts, explicit OAuth credentials, strict timeouts and bounded responses.
"""
import json
import re
from datetime import date
import httpx
from cryptography.fernet import Fernet, InvalidToken
from app.core.config import settings
from app.services.evidence import DatasetInput, DailyRow

MAX_BYTES = 16 * 1024 * 1024
MAX_ROWS = 10000
NATIVE = {"google_ads", "meta_ads"}


class ProviderError(Exception):
    pass


def vault():
    try:
        return Fernet(settings.marketing_vault_key.encode("ascii"))
    except (ValueError, TypeError, UnicodeError):
        raise ProviderError("Configure MARKETING_VAULT_KEY before connecting a provider") from None


def encrypt(data):
    return vault().encrypt(json.dumps(data, separators=(",", ":")).encode()).decode()


def decrypt(data):
    try:
        return json.loads(vault().decrypt(data.encode()))
    except (ValueError, InvalidToken, TypeError):
        raise ProviderError("Stored credential is unavailable; reconnect the account") from None


def client():
    return httpx.Client(timeout=httpx.Timeout(25.0, connect=5.0), follow_redirects=False, trust_env=False)


def call(c, method, url, *, headers=None, params=None, payload=None, form=None, receipt=None):
    try:
        with c.stream(method, url, headers=headers, params=params, json=payload, data=form) as res:
            if receipt is not None:
                receipt.update(http_status=res.status_code, request_id=res.headers.get('request-id') or res.headers.get('x-fb-trace-id'))
            if not 200 <= res.status_code < 300:
                raise ProviderError(f"Provider request failed (HTTP {res.status_code})")
            buffer = bytearray()
            for chunk in res.iter_bytes():
                if len(buffer) + len(chunk) > MAX_BYTES:
                    raise ProviderError("Provider response too large; use a shorter range")
                buffer.extend(chunk)
            return json.loads(buffer)
    except ProviderError:
        raise
    except (httpx.HTTPError, ValueError, TypeError):
        raise ProviderError("Provider request unavailable or invalid") from None


def digits(value):
    if not re.fullmatch(r"[0-9]{1,30}", value or ""):
        raise ProviderError("Expected a numeric account identifier")
    return value


def google_headers(c, secret, config):
    if not settings.google_ads_developer_token:
        raise ProviderError("GOOGLE_ADS_DEVELOPER_TOKEN is required")
    token = secret.get("access_token")
    if secret.get("refresh_token"):
        if not settings.google_marketing_client_id or not settings.google_marketing_client_secret:
            raise ProviderError("Configure Google OAuth application credentials")
        response = call(c, "POST", "https://oauth2.googleapis.com/token", form={
            "grant_type": "refresh_token", "refresh_token": secret["refresh_token"],
            "client_id": settings.google_marketing_client_id,
            "client_secret": settings.google_marketing_client_secret})
        token = response.get("access_token")
    if not token:
        raise ProviderError("Google authorization unavailable")
    headers = {"Authorization": "Bearer " + token, "developer-token": settings.google_ads_developer_token}
    if config.get("manager_account"):
        headers["login-customer-id"] = digits(config["manager_account"])
    return headers


def google_rows(c, account, headers, query):
    version = settings.google_ads_api_version
    if not re.fullmatch(r"v[0-9]{1,3}", version):
        raise ProviderError("Invalid Google Ads API version")
    payload = call(c, "POST", f"https://googleads.googleapis.com/{version}/customers/{digits(account)}/googleAds:searchStream",
                   headers=headers, payload={"query": query})
    if not isinstance(payload, list):
        raise ProviderError("Unexpected Google Ads response")
    rows = [row for page in payload for row in page.get("results", [])]
    if len(rows) > MAX_ROWS:
        raise ProviderError("Provider row limit exceeded; split the date range")
    return rows


def meta_url(resource):
    version = settings.meta_ads_api_version
    if not re.fullmatch(r"v[0-9]{1,3}\.0", version):
        raise ProviderError("Configure a supported META_ADS_API_VERSION (vNN.0)")
    return f"https://graph.facebook.com/{version}/{resource}"


def meta_headers(secret):
    if not secret.get("access_token"):
        raise ProviderError("Meta access token required")
    return {"Authorization": "Bearer " + secret["access_token"]}


def verify(provider, account, secret, config):
    try:
        with client() as c:
            if provider == "google_ads":
                rows = google_rows(c, account, google_headers(c, secret, config),
                                   "SELECT customer.id, customer.descriptive_name, customer.currency_code FROM customer LIMIT 1")
                if len(rows) != 1 or str(rows[0]["customer"]["id"]) != account:
                    raise ProviderError("Account identity could not be verified")
                customer = rows[0]["customer"]
                return customer.get("descriptiveName") or account, customer["currencyCode"]
            if provider == "meta_ads":
                customer = call(c, "GET", meta_url("act_" + digits(account)), headers=meta_headers(secret),
                                params={"fields": "account_id,name,currency"})
                if str(customer.get("account_id")) != account:
                    raise ProviderError("Account identity could not be verified")
                return customer.get("name") or account, customer["currency"]
    except (KeyError, TypeError, ValueError):
        raise ProviderError("Unexpected account metadata") from None
    raise ProviderError("Unsupported native provider")


def optional_metric(row, key):
    return row[key] if key in row else None


def fetch_dataset(connection, start: date, end: date):
    secret = decrypt(connection.secret)
    account, provider = connection.account_id, connection.provider
    config = connection.configuration
    first, last = start.isoformat(), end.isoformat()
    rows = []
    try:
        with client() as c:
            if provider == "google_ads":
                fields = ("campaign.id, campaign.name, campaign.status, customer.currency_code, segments.date, "
                          "metrics.impressions, metrics.clicks, metrics.conversions, metrics.cost_micros, metrics.conversions_value")
                query = f"SELECT {fields} FROM campaign WHERE segments.date BETWEEN '{first}' AND '{last}' LIMIT {MAX_ROWS+1}"
                for item in google_rows(c, account, google_headers(c, secret, config), query):
                    campaign, metrics = item["campaign"], item.get("metrics", {})
                    if item["customer"]["currencyCode"] != connection.currency:
                        raise ProviderError("Account currency changed; reconnect")
                    rows.append(DailyRow(day=item["segments"]["date"], campaign_id=str(campaign["id"]),
                                         campaign_name=campaign["name"], impressions=metrics.get("impressions", 0),
                                         clicks=metrics.get("clicks", 0), spend=float(metrics.get("costMicros", 0))/1e6,
                                         conversions=metrics.get("conversions", 0), conversion_value=metrics.get("conversionsValue", 0),
                                         status={"ENABLED":"active", "PAUSED":"paused"}.get(campaign.get("status"), "other")))
            elif provider == "meta_ads":
                action = config["conversion_action"]
                params = {"level":"campaign", "time_increment":1, "limit":500,
                          "time_range":json.dumps({"since":first,"until":last}),
                          "fields":"campaign_id,campaign_name,date_start,account_currency,impressions,clicks,spend,actions,action_values"}
                seen = set()
                while True:
                    result = call(c, "GET", meta_url("act_" + digits(account) + "/insights"), headers=meta_headers(secret), params=params)
                    for row in result.get("data", []):
                        if row["account_currency"] != connection.currency:
                            raise ProviderError("Account currency changed; reconnect")
                        def action_metric(key):
                            if key not in row:
                                return None
                            hits = [v["value"] for v in row[key] if v.get("action_type") == action]
                            if len(hits) > 1:
                                raise ProviderError("Ambiguous Meta conversion metrics")
                            return hits[0] if hits else 0
                        rows.append(DailyRow(day=row["date_start"], campaign_id=str(row["campaign_id"]),
                                             campaign_name=row["campaign_name"], impressions=row["impressions"],
                                             clicks=row["clicks"], spend=row["spend"],
                                             conversions=action_metric("actions"), conversion_value=action_metric("action_values")))
                        if len(rows) > MAX_ROWS:
                            raise ProviderError("Provider row limit exceeded; split the date range")
                    paging = result.get("paging", {})
                    if not paging.get("next"):
                        break
                    cursor = paging.get("cursors", {}).get("after")
                    if not cursor or cursor in seen or len(seen) >= 25:
                        raise ProviderError("Incomplete provider pagination; split the date range")
                    seen.add(cursor)
                    params["after"] = cursor
            else:
                raise ProviderError("Unsupported provider")
        if not rows:
            raise ProviderError("Provider returned no rows for the completed period")
        return DatasetInput(provider=provider, account_id=account, currency=connection.currency,
                            attribution=connection.attribution, start_date=start, end_date=end, rows=rows)
    except ProviderError:
        raise
    except (KeyError, TypeError, ValueError, OverflowError):
        raise ProviderError("Provider data failed the evidence contract; no dataset stored") from None


def campaign_observation(connection, campaign_id):
    """Verify campaign ownership and current configured status against the selected account."""
    campaign_id=digits(campaign_id)
    secret=decrypt(connection.secret)
    try:
        with client() as c:
            if connection.provider=="google_ads":
                rows=google_rows(c,connection.account_id,google_headers(c,secret,connection.configuration),
                    f"SELECT campaign.id, campaign.name, campaign.status FROM campaign WHERE campaign.id = {campaign_id} LIMIT 1")
                if len(rows)!=1 or str(rows[0]["campaign"]["id"])!=campaign_id:
                    raise ProviderError("Campaign not found in verified account")
                campaign=rows[0]["campaign"]
                return {"campaign_id":campaign_id,"name":campaign["name"],"status":campaign["status"],
                        "account_id":connection.account_id,"provider":connection.provider}
            if connection.provider=="meta_ads":
                data=call(c,"GET",meta_url(campaign_id),headers=meta_headers(secret),params={"fields":"id,account_id,name,status"})
                if str(data.get("id"))!=campaign_id or str(data.get("account_id"))!=connection.account_id:
                    raise ProviderError("Campaign not found in verified account")
                return {"campaign_id":campaign_id,"name":data["name"],"status":data["status"],
                        "account_id":connection.account_id,"provider":connection.provider}
    except (KeyError,TypeError,ValueError):
        raise ProviderError("Invalid campaign observation") from None
    raise ProviderError("Unsupported provider")


def google_pause_payload(connection,campaign_id):
    return {"operations":[{"updateMask":"status","update":{
        "resourceName":f"customers/{digits(connection.account_id)}/campaigns/{digits(campaign_id)}",
        "status":"PAUSED"}}],"partialFailure":False}


def google_campaign_mutate_url(connection):
    version=settings.google_ads_api_version
    if not re.fullmatch(r"v[0-9]{1,3}",version):
        raise ProviderError("Invalid Google Ads API version")
    return f"https://googleads.googleapis.com/{version}/customers/{digits(connection.account_id)}/campaigns:mutate"


def validate_pause(connection,campaign_id,expected_status):
    observation=campaign_observation(connection,campaign_id)
    if observation["status"]!=expected_status or expected_status not in ("ACTIVE","ENABLED"):
        raise ProviderError("Campaign status changed; a fresh preview is required")
    if connection.provider=="google_ads":
        with client() as c:
            call(c,"POST",google_campaign_mutate_url(connection),
                 headers=google_headers(c,decrypt(connection.secret),connection.configuration),
                 payload={**google_pause_payload(connection,campaign_id),"validateOnly":True})
        return "google_validate_only_passed"
    if connection.provider=="meta_ads":
        return "meta_ownership_and_status_verified_no_dry_run"
    raise ProviderError("Unsupported provider")


def dispatch_pause(connection,campaign_id):
    """One mutation attempt; callers MUST reconcile uncertainty, never blindly retry."""
    receipt={}
    secret=decrypt(connection.secret)
    with client() as c:
        if connection.provider=="google_ads":
            result=call(c,"POST",google_campaign_mutate_url(connection),
                        headers=google_headers(c,secret,connection.configuration),
                        payload=google_pause_payload(connection,campaign_id),receipt=receipt)
            resources=[row.get("resourceName") for row in result.get("results",[])]
            expected=f"customers/{connection.account_id}/campaigns/{campaign_id}"
            if expected not in resources:
                raise ProviderError("Mutation acknowledgement did not identify the campaign")
        elif connection.provider=="meta_ads":
            result=call(c,"POST",meta_url(digits(campaign_id)),headers=meta_headers(secret),
                        form={"status":"PAUSED"},receipt=receipt)
            if result.get("success") is not True:
                raise ProviderError("Provider did not acknowledge mutation")
        else:
            raise ProviderError("Unsupported provider")
    return receipt
