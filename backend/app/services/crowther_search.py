"""Tenant-keyed client for the actual Crowther Search /v1 contracts.

Keys come from deployment secrets, not browser requests. Do not share one key
among unrelated organisations, and do not request private collections using a
generic application key. Public web evidence remains excerpts, not fact checks.
"""
import json
from urllib.parse import urlsplit
from typing import Literal
from pydantic import Field
from app.core.config import settings
from app.services.growth import Contract,Short,http_url
from app.services import provider_data as pd
from app.core.telemetry import dependency_span

class ResearchInput(Contract):
    title:Short
    category:Literal["companies","competitors","markets","news","pricing"]
    query:str=Field(min_length=3,max_length=500)
    confirm_search:Literal[True]

def config(org):
    try:
        if not org or org=="org-demo-001":raise ValueError()
        base=settings.marketing_crowther_search_url.rstrip("/")
        p=urlsplit(base)
        if p.scheme!="https" or not p.hostname or p.username or p.password or p.query or p.fragment:
            raise ValueError()
        keys=json.loads(settings.marketing_crowther_search_org_keys)
        key=keys[org]
        if not isinstance(key,str) or not key or list(keys.values()).count(key)!=1:raise ValueError()
        return base,key
    except (ValueError,TypeError,KeyError,AttributeError):raise pd.ProviderError("Crowther Search requires an organisation-specific key and HTTPS endpoint") from None

def configured(org):
    try:config(org);return True
    except pd.ProviderError:return False

def call(org,path,payload):
    base,key=config(org)
    with dependency_span("crowther_search","POST"),pd.client() as c:
        return pd.call(c,"POST",base+path,headers={"Authorization":"Bearer "+key,"Accept":"application/json"},payload=payload)

def research(org,body):
    data=call(org,"/v1/research/search",{"category":body.category,"text":body.query,"match":"most","limit":10})
    meta=data.get("meta",{})
    state=meta.get("status")
    if state not in ("complete","partial","no_matches"):raise ValueError("Unconfirmed search state")
    results=[]
    for result in data.get("results",[])[:10]:
        url=result["url"];http_url(url)
        results.append({"title":str(result.get("title",""))[:300],"url":url,"snippet":str(result.get("snippet",""))[:1500],
            "engines":result.get("engines",[]),"rank":result.get("rank")})
    return {"source":"crowther_search","category":body.category,"query":body.query,"status":state,
            "results":results,"meta":meta,"limitations":["Source excerpts and engine ranks, not verified facts or traffic estimates.","Partial source failures remain visible."]}

def answer_observation(request,org):
    model="Crowther Search (writer version not reported)"
    try:
        if len(request.prompt.text)>500:raise ValueError("Search prompt exceeds documented limit")
        data=call(org,"/v1/search",{"query":request.prompt.text,"depth":"standard","max_results":8,"max_tokens":4000,
            "include":["passages","answer"],"deadline_ms":20000})
        answer=data.get("answer",{})
        if answer.get("status")!="generated" or not isinstance(answer.get("text"),str):raise ValueError("No generated answer")
        sources={r["id"]:r["url"] for r in data.get("results",[]) if isinstance(r,dict) and isinstance(r.get("id"),str)}
        cites=[]
        # The service's citations contract identifies source IDs; reject unknown sources.
        for c in answer.get("citations",[]):
            source_id=c if isinstance(c,str) else c.get("id") or c.get("source_id")
            if source_id not in sources:raise ValueError("Unresolved citation")
            url=sources[source_id];http_url(url)
            if isinstance(c,dict) and c.get("url") not in (None,url):raise ValueError("Citation URL mismatch")
            if url not in cites:cites.append(url)
        if not cites:raise ValueError("No checked citations")
        return request.study(model,"answered",answer["text"],cites)
    except (pd.ProviderError,ValueError,TypeError,KeyError,AttributeError,IndexError):
        return request.study(model,"failed")


class AnswerInput(Contract):
    query:str=Field(min_length=3,max_length=500)
    confirm_search:Literal[True]

def parse_answer(data):
    """Keep source evidence even when a generated answer cannot be validated."""
    if not isinstance(data,dict) or not isinstance(data.get("results"),list):raise ValueError("Invalid search result")
    sources={}
    for result in data["results"][:8]:
        key=result.get("id")
        if not isinstance(key,str) or not key or len(key)>32 or key in sources:raise ValueError("Invalid source identifier")
        url=result["url"];http_url(url)
        sources[key]={"id":key,"url":url,"title":str(result.get("title",""))[:300],"snippet":str(result.get("snippet",""))[:600],
                      "evidence":str(result.get("evidence","unknown"))[:80]}
    raw=data.get("answer") or {}
    state=raw.get("status","unavailable")
    if state not in ("generated","insufficient_evidence","unavailable"):state="unavailable"
    text=None;cites=[]
    if state=="generated":
        try:
            if not isinstance(raw.get("text"),str) or not raw["text"].strip() or len(raw["text"])>16000:raise ValueError()
            for c in raw.get("citations",[]):
                if not isinstance(c,dict) or c.get("id") not in sources or c.get("url")!=sources[c["id"]]["url"]:raise ValueError()
                if c["id"] not in cites:cites.append(c["id"])
            if not cites:raise ValueError()
            for claim in raw.get("claims",[]):
                if not claim.get("citation_ids") or any(i not in cites for i in claim["citation_ids"]):raise ValueError()
            text=raw["text"]
        except (ValueError,TypeError,KeyError,AttributeError):
            state="citation_validation_failed";cites=[]
    meta=data.get("meta") or {}
    return {"source":"crowther_search","query":str(data.get("query",""))[:500],"answer_status":state,"answer":text,
            "citation_ids":cites,"results":list(sources.values()),"partial":bool(meta.get("partial") or meta.get("deadline_hit")),
            "limitations":["Citations identify returned pages, not independent factual verification.","No advertising or publishing action was taken."]}

def answer(org,body):
    data=call(org,"/v1/search",{"query":body.query,"depth":"standard","max_results":8,"max_tokens":4000,
        "include":["passages","answer"],"deadline_ms":20000})
    result=parse_answer(data);result["query"]=body.query
    return result
