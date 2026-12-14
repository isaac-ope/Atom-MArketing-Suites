"""Bounded, opt-in SMTP and social publishing. No implicit retries."""
import hashlib,json,re,smtplib,ssl
from email.message import EmailMessage
from email.headerregistry import Address
from urllib.parse import urlsplit
from typing import Literal
from pydantic import Field,SecretStr,model_validator
from app.core.config import settings
from app.services.growth import Contract,Short,http_url
from app.services.lifecycle import unsubscribe_token
from app.services import provider_data as pd

class SocialConnect(Contract):
    provider:Literal["facebook_page","mastodon"]
    account_id:str=Field(pattern=r"^[0-9]{1,30}$")
    access_token:SecretStr=Field(min_length=1,max_length=8192)

class Step(Contract):
    subject:str=Field(min_length=1,max_length=160)
    body:str=Field(min_length=1,max_length=10000)
    delay_hours:int=Field(ge=0,le=720)
    @model_validator(mode="after")
    def safe(self):
        if "\r" in self.subject or "\n" in self.subject:raise ValueError("Subject must be a single line")
        return self

class Journey(Contract):
    title:Short
    draft_id:Short
    draft_revision:int=Field(ge=1)
    contact_ids:list[Short]=Field(min_length=1,max_length=50)
    steps:list[Step]=Field(min_length=1,max_length=5)
    @model_validator(mode="after")
    def valid(self):
        if len(set(self.contact_ids))!=len(self.contact_ids):raise ValueError("Duplicate recipient")
        if any(b.delay_hours<=a.delay_hours for a,b in zip(self.steps,self.steps[1:])):
            raise ValueError("Journey delays must be strictly increasing")
        return self

class SocialPost(Contract):
    draft_id:Short
    draft_revision:int=Field(ge=1)
    connection_id:Short
    text:str=Field(min_length=1,max_length=3000)
    delay_hours:int=Field(default=0,ge=0,le=168)

class Approval(Contract):
    fingerprint:str=Field(pattern=r"^[a-f0-9]{64}$")
    decision:Literal["approve","cancel"]

def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def gate(org_id):
    return settings.marketing_delivery_enabled and org_id!="org-demo-001" and org_id in {x.strip() for x in settings.marketing_delivery_orgs.split(",")}

def mastodon_endpoint():
    value=settings.marketing_mastodon_base_url.rstrip("/")
    p=urlsplit(value)
    if p.scheme!="https" or not p.hostname or p.username or p.password or p.path or p.query or p.fragment or p.port not in (None,443):
        raise pd.ProviderError("Configure an approved HTTPS Mastodon instance")
    return value

def verify_connection(body):
    token=body.access_token.get_secret_value()
    headers={"Authorization":"Bearer "+token}
    with pd.client() as c:
        if body.provider=="facebook_page":
            url=pd.meta_url("me")
            r=pd.call(c,"GET",url,headers=headers,params={"fields":"id,name"})
            endpoint=pd.meta_url(body.account_id+"/feed")
            name=r.get("name")
        else:
            endpoint=mastodon_endpoint()
            r=pd.call(c,"GET",endpoint+"/api/v1/accounts/verify_credentials",headers=headers)
            name=r.get("acct")
        if str(r.get("id"))!=body.account_id or not isinstance(name,str) or not name:
            raise pd.ProviderError("Token does not identify selected publishing account")
        return name[:160],endpoint,pd.encrypt({"access_token":token})

def smtp_ready():
    return bool(settings.marketing_smtp_host and settings.marketing_smtp_from and settings.marketing_sender_address)

def send_email(contact,step,job_id):
    if not smtp_ready():raise ValueError("SMTP is not configured")
    sender=Address(addr_spec=settings.marketing_smtp_from)
    recipient=Address(addr_spec=contact.email_key)
    if sender.addr_spec!=settings.marketing_smtp_from or recipient.addr_spec!=contact.email_key:
        raise ValueError("Invalid sender or recipient")
    url=settings.frontend_url.rstrip("/")+"/unsubscribe/"+unsubscribe_token(contact.org_id,contact.id)
    message=EmailMessage()
    message["From"]=sender;message["To"]=recipient;message["Subject"]=step["subject"]
    message["Message-ID"]="<"+job_id+"@"+sender.domain+">"
    message["List-Unsubscribe"]="<"+url+">"
    message.set_content(step["body"]+"\n\n"+settings.marketing_sender_address+"\nUnsubscribe: "+url)
    # TLS only; a returned receipt means SMTP acceptance, not inbox delivery.
    with smtplib.SMTP_SSL(settings.marketing_smtp_host,settings.marketing_smtp_port,
                          timeout=20,context=ssl.create_default_context()) as smtp:
        if settings.marketing_smtp_username:
            smtp.login(settings.marketing_smtp_username,settings.marketing_smtp_password)
        refused=smtp.send_message(message,from_addr=sender.addr_spec,to_addrs=[recipient.addr_spec])
        if refused:raise RuntimeError("Recipient refused")
    return {"state":"smtp_accepted","message_id":str(message["Message-ID"]),"delivery_confirmed":False}

def publish_social(connection,text,job_id):
    headers={"Authorization":"Bearer "+pd.decrypt(connection.secret)["access_token"]}
    with pd.client() as c:
        if connection.provider=="facebook_page":
            # Never trust a changed configured API version or account destination.
            endpoint=pd.meta_url(connection.account_id+"/feed")
            if endpoint!=connection.endpoint:raise pd.ProviderError("Reconnect changed provider")
            identity=pd.call(c,"GET",pd.meta_url("me"),headers=headers,params={"fields":"id"})
            if str(identity.get("id"))!=connection.account_id:raise pd.ProviderError("Account changed")
            data=pd.call(c,"POST",endpoint,headers=headers,form={"message":text,"published":"true"})
            post_id=data["id"]
            if not re.fullmatch(r"[0-9_]{1,100}",str(post_id)):raise pd.ProviderError("Invalid post identifier")
            verify=pd.call(c,"GET",pd.meta_url(str(post_id)),headers=headers,params={"fields":"id,from"})
            if str(verify.get("id"))!=str(post_id) or str(verify.get("from",{}).get("id"))!=connection.account_id:
                raise pd.ProviderError("Post ownership not verified")
            return {"state":"published_verified","provider_post_id":str(post_id)}
        endpoint=mastodon_endpoint()
        if endpoint!=connection.endpoint:raise pd.ProviderError("Reconnect changed instance")
        identity=pd.call(c,"GET",endpoint+"/api/v1/accounts/verify_credentials",headers=headers)
        if str(identity.get("id"))!=connection.account_id:raise pd.ProviderError("Account changed")
        data=pd.call(c,"POST",endpoint+"/api/v1/statuses",headers={**headers,"Idempotency-Key":job_id},
                     form={"status":text,"visibility":"public"})
        post_id=pd.digits(str(data["id"]))
        verify=pd.call(c,"GET",endpoint+"/api/v1/statuses/"+post_id,headers=headers)
        if str(verify.get("id"))!=post_id or str(verify.get("account",{}).get("id"))!=connection.account_id:
            raise pd.ProviderError("Post ownership not verified")
        return {"state":"published_verified","provider_post_id":post_id}
