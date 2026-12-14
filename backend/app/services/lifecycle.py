"""Explicit CRM consent and descriptive attribution; no cross-device tracking."""
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field,model_validator
from datetime import datetime,timezone
from collections import defaultdict
from app.services.growth import Short,http_url,DraftContent,render_landing
from email.headerregistry import Address
from email.errors import HeaderParseError
from app.core.local_auth import email_key
import html,time,secrets
from itsdangerous import URLSafeTimedSerializer,BadSignature
from app.core.config import settings

class Contract(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True,allow_inf_nan=False)

Stage=Literal["lead","qualified","opportunity","customer","lost"]
class ContactInput(Contract):
    email:str=Field(min_length=3,max_length=254)
    name:str=Field(default="",max_length=160)
    tags:list[Short]=Field(default_factory=list,max_length=20)
    @model_validator(mode="after")
    def valid(self):
        self.email=email_key(self.email)
        try:
            address=Address(addr_spec=self.email)
            if address.addr_spec!=self.email:raise ValueError()
        except (ValueError,TypeError,HeaderParseError):raise ValueError("Enter a single valid email address") from None
        return self

class ContactEdit(Contract):
    expected_revision:int=Field(ge=1)
    name:str=Field(max_length=160)
    stage:Stage
    tags:list[Short]=Field(default_factory=list,max_length=20)

class ConsentInput(Contract):
    expected_revision:int=Field(ge=1)
    decision:Literal["confirmed","withdrawn"]
    evidence:str=Field(min_length=10,max_length=1000)
    # Confirmation means an operator possesses permission evidence, not inferred consent.

class PublishInput(Contract):
    draft_id:Short
    expected_revision:int=Field(ge=1)
    variant_draft_id:Short|None=None
    variant_revision:int|None=Field(default=None,ge=1)
    privacy_url:str=Field(min_length=8,max_length=2048)
    @model_validator(mode="after")
    def valid(self):
        http_url(self.privacy_url)
        if bool(self.variant_draft_id)!=bool(self.variant_revision) or self.variant_draft_id==self.draft_id:
            raise ValueError("Choose a distinct approved second variant or no variant")
        return self

class ReleaseState(Contract):
    expected_revision:int=Field(ge=1)
    active:bool

class TouchInput(Contract):
    contact_id:Short
    event_key:Short
    source:Short
    medium:Short
    campaign:Short
    occurred_at:int=Field(ge=1)

class ConversionInput(Contract):
    contact_id:Short
    event_key:Short
    value_minor:int=Field(ge=0,le=10**12)
    currency:str=Field(pattern=r"^[A-Z]{3}$")
    occurred_at:int=Field(ge=1)

def form_token(exposure_id):
    return URLSafeTimedSerializer(settings.session_secret_key,salt="landing-exposure-v1").dumps(exposure_id)

def read_form_token(token):
    try:
        value=URLSafeTimedSerializer(settings.session_secret_key,salt="landing-exposure-v1").loads(token,max_age=86400)
        return value if isinstance(value,str) else None
    except BadSignature:
        return None

def unsubscribe_token(org_id,contact_id):
    return URLSafeTimedSerializer(settings.session_secret_key,salt="marketing-unsubscribe-v1").dumps([org_id,contact_id])

def read_unsubscribe_token(token):
    try:
        value=URLSafeTimedSerializer(settings.session_secret_key,salt="marketing-unsubscribe-v1").loads(token)
        return value if isinstance(value,list) and len(value)==2 and all(isinstance(x,str) for x in value) else None
    except BadSignature:
        return None

def page_html(payload,slug,token,privacy_url):
    content=DraftContent.model_validate(payload)
    # Original render_landing escapes all text. Remove its export-only CSP form-action none.
    page=render_landing(content).replace("form-action &apos;none&apos;","form-action &apos;self&apos;")
    esc=html.escape
    form=('<section><h2>Get in touch</h2><form method="post" action="/p/'+esc(slug,quote=True)+'/lead">'
        '<input type="hidden" name="token" value="'+esc(token,quote=True)+'">'
        '<p><label>Name<br><input name="name" maxlength="160" autocomplete="name"></label></p>'
        '<p><label>Email<br><input type="email" name="email" maxlength="254" required autocomplete="email"></label></p>'
        '<p><label><input type="checkbox" name="marketing" value="yes"> I want to receive marketing emails. This is optional.</label></p>'
        '<p>See the <a rel="noreferrer" href="'+esc(privacy_url,quote=True)+'">privacy notice</a>.</p>'
        '<button type="submit">Send request</button></form></section>')
    # Keep the form within the semantic main element, before the footer.
    return page.replace("<footer>",form+"<footer>",1)

def attribution(conversions,touches,window_days):
    """First/last/linear observed touch models. Integer allocation conserves each conversion."""
    by_contact=defaultdict(list)
    for touch in touches:by_contact[touch.contact_id].append(touch)
    models={m:defaultdict(int) for m in ("first_touch","last_touch","linear")}
    unassigned=defaultdict(int);totals=defaultdict(int)
    for conv in conversions:
        totals[conv.currency]+=conv.value_minor
        candidates=sorted([t for t in by_contact[conv.contact_id] if conv.occurred_at-window_days*86400<=t.occurred_at<=conv.occurred_at],
                          key=lambda t:(t.occurred_at,t.id))
        if not candidates:
            unassigned[conv.currency]+=conv.value_minor
            continue
        def key(t):return (conv.currency,t.source,t.medium,t.campaign)
        models["first_touch"][key(candidates[0])]+=conv.value_minor
        models["last_touch"][key(candidates[-1])]+=conv.value_minor
        q,r=divmod(conv.value_minor,len(candidates))
        for i,t in enumerate(candidates):models["linear"][key(t)]+=q+(i<r)
    return {"models":{name:[{"currency":k[0],"source":k[1],"medium":k[2],"campaign":k[3],"value_minor":v}
                                for k,v in sorted(rows.items())] for name,rows in models.items()},
            "total_by_currency":dict(totals),"unattributed_by_currency":dict(unassigned),
            "conversion_count":len(conversions),"lookback_days":window_days,
            "limitations":["Observed-touch allocation, not causal lift.","No inferred identity, missing touch or cross-currency aggregation.",
                           "Imported conversion events are operator assertions, not verified provider sales."]}
