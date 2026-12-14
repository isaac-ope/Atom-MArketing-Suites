"""Private, durable conversation turns and bounded streaming read-only tools.

A turn is claimed once; interrupted remote calls are never automatically replayed.
The transport streams tool progress and (when enabled) actual model deltas.
"""
import asyncio,json,time,hashlib
from uuid import uuid4
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException,Request,Query
from fastapi.responses import StreamingResponse
from pydantic import Field,model_validator
from sqlalchemy import update,delete,func
from sqlalchemy.orm import Session
from app.core.database import get_db,SessionLocal
from app.core.telemetry import record_transition,dependency_span,emit
from app.core.local_auth import consume_bucket
from app.api.marketing_intelligence import current_member,check_write_origin,ChatRequest
from app.models.product import Conversation,ConversationTurn
from app.models.lifecycle import Contact,LandingRelease
from app.models.delivery import DeliveryJob
from app.models.growth import GrowthArtifact
from app.models.agents import AgentRun
from app.services.growth import Contract
from app.services import assistant,crowther_search

router=APIRouter(prefix="/api/conversations",tags=["conversations"])
STALE=300

class ThreadInput(Contract):
    title:str=Field(default="New conversation",min_length=1,max_length=160)
class TurnInput(Contract):
    request_key:str=Field(pattern=r"^[A-Za-z0-9_-]{12,80}$")
    prompt:str=Field(min_length=1,max_length=8000)
    mode:Literal["analysis","research","workspace"]="analysis"
    dataset_id:str|None=Field(default=None,max_length=100)
    use_model:bool=False
    @model_validator(mode="after")
    def valid(self):
        if self.mode=="research" and (len(self.prompt)>500 or len(self.prompt)<3 or self.use_model):
            raise ValueError("Research requires a public question of 3–500 characters; model commentary is not a second call")
        if self.mode!="analysis" and self.dataset_id:raise ValueError("Dataset selection applies to campaign analysis")
        return self

def thread_view(r):
    return {"id":r.id,"title":r.title,"revision":r.revision,"active_turn":r.active_turn,"created_at":r.created_at,"updated_at":r.updated_at}
def turn_view(r):
    return {"id":r.id,"sequence":r.sequence,"input":r.input,"status":r.status,"result":r.result,"created_at":r.created_at,"finished_at":r.finished_at}
def owned(db,m,id):
    r=db.query(Conversation).filter_by(id=id,org_id=m.org_id,owner_id=m.id).first()
    if not r:raise HTTPException(404,"Conversation not found")
    return r
def event(kind,data):
    return "event: "+kind+"\ndata: "+json.dumps(data,ensure_ascii=False,separators=(",",":"),allow_nan=False)+"\n\n"
def stream(gen):
    return StreamingResponse(gen,media_type="text/event-stream",headers={"Cache-Control":"no-store","X-Accel-Buffering":"no"})

def recover(db,r):
    if not r.active_turn:return
    t=db.query(ConversationTurn).filter_by(id=r.active_turn,thread_id=r.id,org_id=r.org_id,status="running").first()
    now=int(time.time())
    if t and now-t.created_at<=STALE:return
    old=r.active_turn
    n=db.execute(update(Conversation).where(Conversation.id==r.id,Conversation.active_turn==old).values(active_turn=None),execution_options={"synchronize_session":False})
    if n.rowcount:
        if t:
            db.execute(update(ConversationTurn).where(ConversationTurn.id==t.id,ConversationTurn.status=="running").values(status="interrupted",finished_at=now,result={"error":"Request interrupted; no automatic replay."}),execution_options={"synchronize_session":False})
            record_transition(db,r.org_id,"conversation",t.id,"interrupted",r.owner_id)
        db.commit();db.refresh(r)
    else:db.rollback();db.refresh(r)

@router.get("")
def threads(request:Request,limit:int=Query(50,ge=1,le=100),db:Session=Depends(get_db)):
    m=current_member(request,db)
    return {"items":[thread_view(r) for r in db.query(Conversation).filter_by(org_id=m.org_id,owner_id=m.id).order_by(Conversation.updated_at.desc(),Conversation.id).limit(limit).all()]}
@router.post("",status_code=201)
def create(body:ThreadInput,request:Request,db:Session=Depends(get_db)):
    check_write_origin(request);m=current_member(request,db)
    if db.query(Conversation).filter_by(org_id=m.org_id,owner_id=m.id).count()>=200:raise HTTPException(409,"Conversation limit reached; delete an old thread")
    now=int(time.time());r=Conversation(org_id=m.org_id,owner_id=m.id,title=body.title,created_at=now,updated_at=now)
    db.add(r);db.commit();return thread_view(r)
@router.get("/{thread_id}")
def detail(thread_id:str,request:Request,db:Session=Depends(get_db)):
    m=current_member(request,db);r=owned(db,m,thread_id);recover(db,r)
    return {"thread":thread_view(r),"turns":[turn_view(t) for t in db.query(ConversationTurn).filter_by(org_id=m.org_id,thread_id=r.id).order_by(ConversationTurn.sequence).limit(100).all()]}
@router.put("/{thread_id}")
def rename(thread_id:str,body:ThreadInput,request:Request,db:Session=Depends(get_db)):
    check_write_origin(request);m=current_member(request,db);r=owned(db,m,thread_id)
    db.execute(update(Conversation).where(Conversation.id==r.id,Conversation.owner_id==m.id).values(title=body.title,updated_at=int(time.time())),execution_options={"synchronize_session":False})
    db.commit();db.refresh(r);return thread_view(r)
@router.delete("/{thread_id}")
def remove(thread_id:str,request:Request,db:Session=Depends(get_db)):
    check_write_origin(request);m=current_member(request,db);r=owned(db,m,thread_id);recover(db,r)
    # Acquire a write lock on the thread before deleting child rows. No new turn may claim it.
    n=db.execute(update(Conversation).where(Conversation.id==r.id,Conversation.active_turn.is_(None)).values(active_turn="deleting"),execution_options={"synchronize_session":False})
    if n.rowcount!=1:db.rollback();raise HTTPException(409,"Conversation has an active request")
    db.execute(delete(ConversationTurn).where(ConversationTurn.thread_id==r.id,ConversationTurn.org_id==m.org_id))
    db.execute(delete(Conversation).where(Conversation.id==r.id,Conversation.owner_id==m.id))
    db.commit();return {"deleted":True}

def workspace(db,m):
    groups=[]
    for title,model,column,module in [("Contact stages",Contact,Contact.stage,"crm"),("Content drafts",GrowthArtifact,GrowthArtifact.status,"drafts"),
        ("Landing page releases",LandingRelease,LandingRelease.active,"pages"),("Delivery jobs",DeliveryJob,DeliveryJob.status,"delivery"),("Agent runs",AgentRun,AgentRun.status,"agents")]:
        counts=db.query(column,func.count()).filter(model.org_id==m.org_id).group_by(column).all()
        groups.append({"title":title,"module":module,"counts":[{"state":str(s),"count":n} for s,n in counts]})
    return {"reply":"Here are the current workspace record counts. No personal contact fields or provider credentials were read.",
            "workspace":groups,"execution":"not_performed"}

def finalize(org,owner,thread,turn,status,result):
    with SessionLocal() as db:
        n=db.execute(update(ConversationTurn).where(ConversationTurn.id==turn,ConversationTurn.thread_id==thread,ConversationTurn.org_id==org,ConversationTurn.status=="running")
                    .values(status=status,result=result,finished_at=int(time.time())),execution_options={"synchronize_session":False})
        if n.rowcount!=1:db.rollback();return False
        db.execute(update(Conversation).where(Conversation.id==thread,Conversation.org_id==org,Conversation.owner_id==owner,Conversation.active_turn==turn)
                   .values(active_turn=None,updated_at=int(time.time())),execution_options={"synchronize_session":False})
        record_transition(db,org,"conversation",turn,status,owner);db.commit();return True

def run_turn(request,org,owner,thread,turn,body):
    settled=False
    try:
        yield event("progress",{"stage":"reading_evidence","turn_id":turn,"tool":body.mode})
        with SessionLocal() as db:
            m=current_member(request,db)
            if (m.org_id,m.id)!=(org,owner):raise HTTPException(403,"Conversation identity changed")
            if body.mode=="research":
                from app.api.research import research_answer
                result=research_answer(crowther_search.AnswerInput(query=body.prompt,confirm_search=True),request,db)
            elif body.mode=="workspace":result=workspace(db,m)
            else:
                from app.api.routes import agent_chat
                result=asyncio.run(agent_chat(ChatRequest(prompt=body.prompt,dataset_id=body.dataset_id,use_model=False),request,db))
            previous=[]
            use_model=body.use_model and body.mode!="research" and bool(result.get("evidence") or result.get("workspace"))
            model_status="not_requested"
            if use_model:
                if not assistant.endpoint():model_status="not_configured"
                elif not consume_bucket(db,"assistant-model:"+org,seconds=86400,limit=30,now=int(time.time())):
                    db.rollback();model_status="quota_reached"
                else:
                    rows=db.query(ConversationTurn).filter(ConversationTurn.thread_id==thread,ConversationTurn.org_id==org,ConversationTurn.status=="succeeded").order_by(ConversationTurn.sequence.desc()).limit(6).all()
                    previous=[{"question":t.input["prompt"][:1200],"previous_reply":(t.result or {}).get("model_commentary","")[:1800] if (t.result or {}).get("model_commentary") else (t.result or {}).get("reply","")[:1000]} for t in reversed(rows) if t.input["mode"]==body.mode and t.input.get("dataset_id")==body.dataset_id]
                    db.commit();model_status="ready"
        if model_status=="ready":
            yield event("progress",{"stage":"model_analysis","tool":"configured_model"})
            text=""
            try:
                for chunk in assistant.stream_commentary(body.prompt,{"current":result.get("evidence") or result.get("workspace"),"previous_turns":previous}):
                    text+=chunk;yield event("delta",{"text":chunk})
                result["model_commentary"]=text;result["source"]="deterministic_with_model_commentary";model_status="completed"
            except Exception as exc:
                emit("conversation.model_failed",error_type=type(exc).__name__)
                model_status="unavailable"
        if body.mode!="research":result["model_status"]=model_status
        if len(json.dumps(result,ensure_ascii=False,allow_nan=False))>500000:raise ValueError("Bounded result exceeded")
        settled=finalize(org,owner,thread,turn,"succeeded",result)
        if not settled:raise RuntimeError("Turn no longer active")
        yield event("result",{"turn_id":turn,"mode":body.mode,"result":result})
    except GeneratorExit:raise
    except Exception as exc:
        msg=str(exc.detail) if isinstance(exc,HTTPException) and isinstance(exc.detail,str) else "Request could not be completed. Inspect operation history."
        emit("conversation.turn_failed",error_type=type(exc).__name__)
        if not settled:settled=finalize(org,owner,thread,turn,"failed",{"error":msg})
        yield event("error",{"turn_id":turn,"message":msg})
    finally:
        if not settled:finalize(org,owner,thread,turn,"interrupted",{"error":"Stream interrupted; no automatic replay."})

@router.post("/{thread_id}/turns")
def turn(thread_id:str,body:TurnInput,request:Request,db:Session=Depends(get_db)):
    check_write_origin(request);m=current_member(request,db);r=owned(db,m,thread_id);recover(db,r)
    payload=body.model_dump();fingerprint=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
    old=db.query(ConversationTurn).filter_by(thread_id=r.id,org_id=m.org_id,request_key=body.request_key).first()
    if old:
        if old.digest!=fingerprint:raise HTTPException(409,"Request key reused with different inputs")
        if old.status=="running":raise HTTPException(409,"Request already running; reload conversation")
        if old.status=="succeeded":return stream(iter([event("result",{"turn_id":old.id,"mode":old.input["mode"],"result":old.result})]))
        raise HTTPException(409,"Request already completed unsuccessfully; inspect the thread before creating another turn")
    if r.revision>=100:raise HTTPException(409,"Conversation is full; start a new conversation")
    uid=str(uuid4());now=int(time.time());revision=r.revision
    n=db.execute(update(Conversation).where(Conversation.id==r.id,Conversation.org_id==m.org_id,Conversation.owner_id==m.id,
        Conversation.revision==revision,Conversation.active_turn.is_(None))
        .values(revision=revision+1,active_turn=uid,updated_at=now,title=body.prompt[:160] if revision==0 and r.title=="New conversation" else r.title),execution_options={"synchronize_session":False})
    if n.rowcount!=1:db.rollback();raise HTTPException(409,"Another request is active; reload conversation")
    db.add(ConversationTurn(id=uid,thread_id=r.id,org_id=m.org_id,sequence=revision+1,request_key=body.request_key,digest=fingerprint,input=payload,created_at=now))
    record_transition(db,m.org_id,"conversation",uid,"running",m.id);db.commit()
    return stream(run_turn(request,m.org_id,m.id,r.id,uid,body))
