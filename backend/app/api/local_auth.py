"""Standalone login endpoint; accounts are operator-provisioned."""
import time
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, SecretStr, ConfigDict
from sqlalchemy.orm import Session
from app.core.auth import make_session_cookie
from app.core.config import settings
from app.core.database import get_db
from app.core.local_auth import allow_login, authenticate, email_key, issue_session, SESSION_SECONDS
from app.api.marketing_intelligence import check_write_origin
from app.models.user import Organization

router = APIRouter(prefix="/auth",tags=["local-auth"])


class LoginInput(BaseModel):
    model_config=ConfigDict(extra="forbid")
    email:str=Field(min_length=3,max_length=254)
    password:SecretStr=Field(min_length=1,max_length=1024)


@router.post("/local-login")
def login_local(body:LoginInput,request:Request,db:Session=Depends(get_db)):
    if settings.auth_mode!="local":
        raise HTTPException(404,"Local authentication is not enabled")
    check_write_origin(request)
    try:
        key=email_key(body.email)
    except ValueError:
        raise HTTPException(401,"Email or password is incorrect") from None
    if not allow_login(db,key,int(time.time())):
        raise HTTPException(429,"Too many attempts. Try again later.")
    result=authenticate(db,key,body.password.get_secret_value())
    if not result:
        raise HTTPException(401,"Email or password is incorrect")
    user,fingerprint=result
    org=db.get(Organization,user.org_id)
    token=issue_session(db,user,fingerprint)
    claims={"user_id":user.id,"email":user.email,"name":user.name,"org_id":user.org_id,
            "org_name":org.name,"roles":user.roles,"local_sid":token}
    response=JSONResponse({"authenticated":True})
    response.set_cookie("session",make_session_cookie(claims),httponly=True,
                        samesite="lax",secure=not settings.debug,max_age=SESSION_SECONDS,path="/")
    return response
