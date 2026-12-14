"""Atom Connect's published lease-bound read API; no credential copying or background writes."""
import json
from urllib.parse import urlsplit
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException,Request
from pydantic import Field,SecretStr
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.config import settings
from app.api.marketing_intelligence import current_member,check_write_origin
from app.services.growth import Contract
from app.services import provider_data as pd

router=APIRouter(prefix="/api/ecosystem",tags=["atom-connect"])
# IDs from Dotunbey/atom-connect provider action definitions, not invented connector APIs.
ALLOWED={
    "google_ads":{"list_accessible_customers","search"},
    "google_analytics":{"list_account_summaries","get_property","run_report"},
    "google_search_console":{"list_sites","get_site","query_search_analytics","inspect_url","list_sitemaps"},
    "tiktok_business":{"list_advertisers","get_advertiser","list_campaigns","get_report"},
    "linkedin_pages":{"list_organizations","get_organization","list_posts","get_follower_statistics","get_share_statistics"},
}
class Lease(Contract):
    lease:SecretStr=Field(min_length=10,max_length=16384)
class ReadAction(Lease):
    provider_id:str=Field(min_length=1,max_length=80)
    action_id:str=Field(min_length=1,max_length=80)
    input:dict=Field(default_factory=dict)

def endpoint(value):
    p=urlsplit(value)
    if p.scheme!="https" or not p.hostname or p.username or p.password or p.query or p.fragment:
        raise ValueError("HTTPS operator endpoint required")
    return value.rstrip("/")

def lease_headers(member,lease):
    if settings.auth_mode!="crowther_sso" or member.org_id=="org-demo-001":
        raise HTTPException(403,"Crowther identity is required")
    try:
        base=endpoint(settings.marketing_atom_connect_url)
        introspection=endpoint(settings.marketing_atom_connect_introspection_url)
        tenancy=json.loads(settings.marketing_atom_connect_tenancies)[member.org_id]
        if not isinstance(tenancy,str) or not tenancy:raise ValueError()
    except (ValueError,KeyError,TypeError):raise HTTPException(503,"Configure the Atom Connect endpoint and verified organisation-to-tenancy mapping") from None
    token=lease.get_secret_value()
    if token.startswith("dev:"):raise HTTPException(401,"Development identity rejected")
    headers={"Authorization":"Bearer "+token}
    verify_headers=dict(headers)
    if settings.marketing_atom_connect_introspection_token:
        verify_headers["X-Atom-Connect-Service-Token"]=settings.marketing_atom_connect_introspection_token
    try:
        with pd.client() as c:data=pd.call(c,"POST",introspection,headers=verify_headers)
    except pd.ProviderError:raise HTTPException(401,"Crowther lease could not be verified") from None
    if (str(data.get("user_id") or data.get("userId") or "")!=member.id
        or str(data.get("organization_id") or data.get("organizationId") or "")!=member.org_id
        or str(data.get("tenancy_id") or data.get("tenancyId") or "")!=tenancy
        or not (data.get("lease_id") or data.get("leaseId"))):
        raise HTTPException(403,"Crowther lease does not match this user and tenancy")
    return base,headers
@router.get("/capabilities")
def capabilities(request:Request,db:Session=Depends(get_db)):
    m=current_member(request,db)
    # Directory links are constructed only from operator configuration, never a user URL.
    try:
        base=endpoint(settings.marketing_atom_connect_url)
        endpoint(settings.marketing_atom_connect_introspection_url)
        tenancy=json.loads(settings.marketing_atom_connect_tenancies)[m.org_id]
        configured=settings.auth_mode=="crowther_sso" and m.org_id!="org-demo-001" and isinstance(tenancy,str) and bool(tenancy)
    except (ValueError,KeyError,TypeError):
        configured=False;base=None
    return {"configured":configured,"directory_url":base+"/" if configured else None,
        "connect_urls":{p:base+"/connect/"+p for p in ALLOWED} if configured else {},
        "read_actions":{p:sorted(a) for p,a in ALLOWED.items()},"writes":False}
@router.post("/connections")
def connections(body:Lease,request:Request,db:Session=Depends(get_db)):
    check_write_origin(request);m=current_member(request,db);base,headers=lease_headers(m,body.lease)
    try:
        with pd.client() as c:r=pd.call(c,"GET",base+"/v1/connections",headers=headers)
    except pd.ProviderError:raise HTTPException(502,"Atom Connect connection lookup failed") from None
    # Return only metadata necessary to choose a marketing connector.
    return {"connections":[{"provider_id":x.get("provider_id"),"status":x.get("status"),"id":x.get("id")}
        for x in r.get("connections",[]) if x.get("provider_id") in ALLOWED]}
@router.post("/read")
def read(body:ReadAction,request:Request,db:Session=Depends(get_db)):
    check_write_origin(request);m=current_member(request,db)
    if body.action_id not in ALLOWED.get(body.provider_id,set()) or len(json.dumps(body.input))>20000:
        raise HTTPException(403,"Only bounded, approved read action types are available")
    base,headers=lease_headers(m,body.lease)
    try:
        with pd.client() as c:data=pd.call(c,"POST",base+"/v1/actions/execute",headers=headers,payload={
            "provider_id":body.provider_id,"action_id":body.action_id,"input":body.input})
    except pd.ProviderError:raise HTTPException(502,"Atom Connect read action failed") from None
    # Provider output is not persisted or disclosed to other workspace members.
    return {"source":"atom_connect","provider_id":body.provider_id,"action_id":body.action_id,"result":data}


class ConnectionCommand(Lease):
    provider_id:str=Field(min_length=1,max_length=80)
    command:Literal["refresh","disconnect"]

@router.post("/states")
def states(body:Lease,request:Request,db:Session=Depends(get_db)):
    check_write_origin(request);m=current_member(request,db);base,headers=lease_headers(m,body.lease)
    try:
        with pd.client() as c:r=pd.call(c,"GET",base+"/v1/connector-states",headers=headers)
    except pd.ProviderError:raise HTTPException(502,"Atom Connect status lookup failed") from None
    raw=r.get("connectors",{}) if isinstance(r,dict) else {}
    if not isinstance(raw,dict):raise HTTPException(502,"Unexpected Atom Connect status response")
    return {"connectors":{p:{"status":str(v.get("status","unknown"))[:80],"account_label":str(v.get("account_label") or "")[:200],
        "last_checked_at":str(v.get("last_checked_at") or "")[:80]} for p,v in raw.items() if p in ALLOWED and isinstance(v,dict)}}

@router.post("/connection-command")
def connection_command(body:ConnectionCommand,request:Request,db:Session=Depends(get_db)):
    check_write_origin(request);m=current_member(request,db)
    if body.provider_id not in ALLOWED:raise HTTPException(403,"Unsupported marketing connector")
    base,headers=lease_headers(m,body.lease)
    try:
        with pd.client() as c:r=pd.call(c,"POST",base+"/v1/connections/"+body.command,headers=headers,payload={"provider_id":body.provider_id})
    except pd.ProviderError:raise HTTPException(502,"Connector command outcome unconfirmed; inspect connector status before repeating") from None
    if not isinstance(r,dict) or r.get("provider_id")!=body.provider_id:raise HTTPException(502,"Unexpected connector command response")
    return {"provider_id":body.provider_id,"status":str(r.get("status","unknown"))[:80],"ok":r.get("ok") is True,
        "remote_revocation":r.get("remote_revocation") if r.get("remote_revocation") in ("confirmed","not_required_or_unconfirmed") else None}
