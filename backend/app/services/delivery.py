"""Bounded, opt-in SMTP and social publishing. No implicit retries."""
import hashlib,json,re,smtplib,ssl
from email.message import EmailMessage
from email.headerregistry import Address
from urllib.parse import urlsplit,quote
from typing import Literal
from pydantic import Field,SecretStr,model_validator
from app.core.config import settings
from app.services.growth import Contract,Short,http_url
from app.services.lifecycle import unsubscribe_token
from app.services import provider_data as pd

class SocialConnect(Contract):
    provider:Literal["facebook_page","mastodon","linkedin_page","x"]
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
    media_id:Short|None=None
    media_alt:str|None=Field(default=None,max_length=1000)
    @model_validator(mode="after")
    def valid(self):
        if bool(self.media_id)!=bool(self.media_alt):raise ValueError("Select an image with alternative text, or no image")
        return self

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


def linkedin_headers(headers):
    version=settings.marketing_linkedin_api_version
    if not re.fullmatch(r"20[0-9]{2}(0[1-9]|1[0-2])",version):raise pd.ProviderError("Configure a supported LinkedIn API version")
    return {**headers,"LinkedIn-Version":version,"X-Restli-Protocol-Version":"2.0.0"}

def linkedin_identity(c,headers,account):
    urn="urn:li:organization:"+pd.digits(account)
    # The role-assignee finder is scoped to the authenticated member.
    for page in range(5):
        data=pd.call(c,"GET","https://api.linkedin.com/rest/organizationAcls",headers=headers,
                     params={"q":"roleAssignee","role":"ADMINISTRATOR","state":"APPROVED","start":page*100,"count":100})
        rows=data.get("elements",[])
        if any((x.get("organization") or x.get("organizationTarget"))==urn and x.get("role")=="ADMINISTRATOR" and x.get("state")=="APPROVED" for x in rows):
            org=pd.call(c,"GET","https://api.linkedin.com/rest/organizations/"+account,headers=headers)
            if str(org.get("id"))!=account:raise pd.ProviderError("LinkedIn organization mismatch")
            return org.get("localizedName") or "LinkedIn organization "+account
        if len(rows)<100:break
    raise pd.ProviderError("Approved organization administrator role not confirmed")

def x_identity(c,headers,account):
    if not settings.marketing_x_publishing_enabled:raise pd.ProviderError("X publishing is not enabled")
    data=pd.call(c,"GET","https://api.x.com/2/users/me",headers=headers).get("data",{})
    if str(data.get("id"))!=account:raise pd.ProviderError("X account mismatch")
    return data.get("username") or data.get("name") or account

def available_providers():
    result=["facebook_page","mastodon"]
    if settings.marketing_linkedin_api_version:result.append("linkedin_page")
    if settings.marketing_x_publishing_enabled:result.append("x")
    return result

def image_attachment(db,org,media_id):
    from app.models.media import MediaJob
    r=db.query(MediaJob).filter_by(id=media_id,org_id=org,kind="image",status="ready").first()
    if not r or r.mime not in ("image/jpeg","image/png","image/gif") or not r.content or len(r.content)>10*1024*1024:
        raise ValueError("Choose a ready JPEG, PNG or GIF image up to 10 MB")
    return r,hashlib.sha256(r.content).hexdigest()

def verify_connection(body):
    token=body.access_token.get_secret_value()
    headers={"Authorization":"Bearer "+token}
    with pd.client() as c:
        if body.provider=="linkedin_page":
            h=linkedin_headers(headers);name=linkedin_identity(c,h,body.account_id)
            return str(name)[:160],"https://api.linkedin.com/rest/posts",pd.encrypt({"access_token":token})
        if body.provider=="x":
            name=x_identity(c,headers,body.account_id)
            return str(name)[:160],"https://api.x.com/2/tweets",pd.encrypt({"access_token":token})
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

def publish_social(connection,text,job_id,attachment=None):
    headers={"Authorization":"Bearer "+pd.decrypt(connection.secret)["access_token"]}
    with pd.client() as c:
        if connection.provider=="linkedin_page":
            if attachment or connection.endpoint!="https://api.linkedin.com/rest/posts":raise pd.ProviderError("Unsupported LinkedIn attachment or endpoint")
            h=linkedin_headers(headers);linkedin_identity(c,h,connection.account_id)
            urn="urn:li:organization:"+connection.account_id;receipt={}
            pd.call(c,"POST",connection.endpoint,headers=h,payload={"author":urn,"commentary":text,"visibility":"PUBLIC",
                "distribution":{"feedDistribution":"MAIN_FEED","targetEntities":[],"thirdPartyDistributionChannels":[]},
                "lifecycleState":"PUBLISHED","isReshareDisabledByAuthor":False},receipt=receipt,allow_empty=True)
            post_id=receipt.get("restli_id") or ""
            if not re.fullmatch(r"urn:li:(share|ugcPost):[0-9]{1,30}",post_id):raise pd.ProviderError("LinkedIn post identifier unavailable")
            verified=pd.call(c,"GET",connection.endpoint+"/"+quote(post_id,safe=""),headers=h,params={"viewContext":"AUTHOR"})
            if verified.get("id")!=post_id or verified.get("author")!=urn or verified.get("lifecycleState")!="PUBLISHED":raise pd.ProviderError("LinkedIn publication not verified")
            return {"state":"published_verified","provider_post_id":post_id}
        if connection.provider=="x":
            if attachment or connection.endpoint!="https://api.x.com/2/tweets":raise pd.ProviderError("Unsupported X attachment or endpoint")
            x_identity(c,headers,connection.account_id)
            created=pd.call(c,"POST",connection.endpoint,headers=headers,payload={"text":text})
            post_id=pd.digits(str(created.get("data",{}).get("id","")))
            verified=pd.call(c,"GET",connection.endpoint+"/"+post_id,headers=headers,params={"tweet.fields":"author_id"}).get("data",{})
            if str(verified.get("id"))!=post_id or str(verified.get("author_id"))!=connection.account_id:raise pd.ProviderError("X publication not verified")
            return {"state":"published_verified","provider_post_id":post_id}
        if connection.provider=="facebook_page":
            # Never trust a changed configured API version or account destination.
            endpoint=pd.meta_url(connection.account_id+"/feed")
            if endpoint!=connection.endpoint:raise pd.ProviderError("Reconnect changed provider")
            identity=pd.call(c,"GET",pd.meta_url("me"),headers=headers,params={"fields":"id"})
            if str(identity.get("id"))!=connection.account_id:raise pd.ProviderError("Account changed")
            if attachment:
                content,mime,alt=attachment
                photo=pd.call(c,"POST",pd.meta_url(connection.account_id+"/photos"),headers=headers,
                    form={"caption":text,"published":"true","alt_text_custom":alt},
                    files={"source":("image."+{"image/jpeg":"jpg","image/png":"png","image/gif":"gif"}[mime],content,mime)})
                post_id=photo.get("post_id")
                if not post_id:raise pd.ProviderError("Published photo post identifier unavailable")
            else:
                data=pd.call(c,"POST",endpoint,headers=headers,form={"message":text,"published":"true"})
                post_id=data["id"]
            if not re.fullmatch(r"[0-9_]{1,100}",str(post_id)):raise pd.ProviderError("Invalid post identifier")
            verify=pd.call(c,"GET",pd.meta_url(str(post_id)),headers=headers,params={"fields":"id,from"})
            if str(verify.get("id"))!=str(post_id) or str(verify.get("from",{}).get("id"))!=connection.account_id:
                raise pd.ProviderError("Post ownership not verified")
            return {"state":"published_verified","provider_post_id":str(post_id)}
        if connection.provider!='mastodon' or attachment:raise pd.ProviderError('Unsupported publishing adapter or attachment')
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


def social_metrics(connection,post_id):
    """Read counters only for a verified post owned by the connected account."""
    if not connection.enabled:raise pd.ProviderError("Publishing account disconnected")
    headers={"Authorization":"Bearer "+pd.decrypt(connection.secret)["access_token"]}
    def counts(raw,keys):
        return {key:(raw.get(key) if type(raw.get(key)) is int and raw[key]>=0 else None) for key in keys}
    with pd.client() as c:
        if connection.provider=="x":
            if connection.endpoint!="https://api.x.com/2/tweets":raise pd.ProviderError("Reconnect changed endpoint")
            x_identity(c,headers,connection.account_id)
            r=pd.call(c,"GET",connection.endpoint+"/"+pd.digits(post_id),headers=headers,params={"tweet.fields":"author_id,public_metrics"}).get("data",{})
            if str(r.get("id"))!=post_id or str(r.get("author_id"))!=connection.account_id:raise pd.ProviderError("Post ownership not confirmed")
            metrics=counts(r.get("public_metrics") or {},("like_count","reply_count","retweet_count","quote_count","impression_count","bookmark_count"))
        elif connection.provider=="mastodon":
            endpoint=mastodon_endpoint()
            if endpoint!=connection.endpoint:raise pd.ProviderError("Reconnect changed instance")
            identity=pd.call(c,"GET",endpoint+"/api/v1/accounts/verify_credentials",headers=headers)
            if str(identity.get("id"))!=connection.account_id:raise pd.ProviderError("Account changed")
            r=pd.call(c,"GET",endpoint+"/api/v1/statuses/"+pd.digits(post_id),headers=headers)
            if str(r.get("id"))!=post_id or str(r.get("account",{}).get("id"))!=connection.account_id:raise pd.ProviderError("Post ownership not confirmed")
            metrics=counts(r,("favourites_count","replies_count","reblogs_count","quotes_count"))
        elif connection.provider=="facebook_page":
            if not re.fullmatch(r"[0-9_]{1,100}",post_id) or connection.endpoint!=pd.meta_url(connection.account_id+"/feed"):raise pd.ProviderError("Reconnect changed endpoint")
            identity=pd.call(c,"GET",pd.meta_url("me"),headers=headers,params={"fields":"id"})
            if str(identity.get("id"))!=connection.account_id:raise pd.ProviderError("Account changed")
            r=pd.call(c,"GET",pd.meta_url(post_id),headers=headers,params={"fields":"id,from,reactions.limit(0).summary(true),comments.limit(0).summary(true),shares"})
            if str(r.get("id"))!=post_id or str(r.get("from",{}).get("id"))!=connection.account_id:raise pd.ProviderError("Post ownership not confirmed")
            metrics={name:counts((r.get(edge) or {}).get("summary") or {},("total_count",))["total_count"] for name,edge in (("reactions","reactions"),("comments","comments"))}
            metrics["shares"]=counts(r.get("shares") or {},("count",))["count"]
        else:raise pd.ProviderError("Post-level counters not implemented for this provider")
    return {"provider":connection.provider,"account_id":connection.account_id,"provider_post_id":post_id,"metrics":metrics,
            "limits":["Provider-reported cumulative counters observed at collection time. Missing counters are unknown, not zero.",
                      "Do not sum snapshots, compare unlike network definitions as equivalent, or infer revenue from engagement."]}
