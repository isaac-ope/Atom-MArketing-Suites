"""Reproducible GEO studies. API, local model and consumer observations stay separate."""
import hashlib,json,re,unicodedata
import httpx
from app.core.config import settings
from datetime import datetime,timezone
from collections import defaultdict
from typing import Annotated,Literal
from urllib.parse import urlsplit
from pydantic import Field,model_validator
from app.services.growth import Contract,Short,http_url

Alias=Annotated[str,Field(min_length=2,max_length=100)]
Citation=Annotated[str,Field(min_length=8,max_length=2048)]


def norm(s):
    return unicodedata.normalize("NFKC",s).casefold().strip()


class Entity(Contract):
    name:Short
    aliases:list[Alias]=Field(default_factory=list,max_length=10)
    domains:list[Short]=Field(default_factory=list,max_length=10)

    @model_validator(mode="after")
    def valid(self):
        for domain in self.domains:
            if not re.fullmatch(r"[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+",domain):
                raise ValueError("Enter plain domains without URLs or paths")
        return self


class Prompt(Contract):
    id:str=Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    text:str=Field(min_length=3,max_length=1500)
    intent:Literal["discovery","comparison","use_case","brand","informational"]


class Observation(Contract):
    prompt_id:str=Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    engine:Short
    model:Short
    surface:Literal["consumer","search_api","model_api","local_model"]
    locale:Short
    sample:int=Field(ge=1,le=100)
    observed_at:datetime
    status:Literal["answered","failed","blocked"]
    answer:str|None=Field(default=None,max_length=12000)
    citations:list[Citation]|None=Field(default=None,max_length=100)

    @model_validator(mode="after")
    def valid(self):
        if self.observed_at.tzinfo is None or self.observed_at>datetime.now(timezone.utc):
            raise ValueError("Observation requires a past, timezone-aware timestamp")
        self.observed_at=self.observed_at.astimezone(timezone.utc)
        if self.status=="answered" and not (self.answer and self.answer.strip()):
            raise ValueError("Answered observations require raw answer text")
        if self.status!="answered" and (self.answer or self.citations is not None):
            raise ValueError("Failed observations cannot contain an answer or citations")
        if self.citations is not None:
            for c in self.citations:
                http_url(c)
        return self


class Study(Contract):
    title:Short
    brand:Entity
    competitors:list[Entity]=Field(default_factory=list,max_length=10)
    prompts:list[Prompt]=Field(min_length=1,max_length=100)
    observations:list[Observation]=Field(min_length=1,max_length=500)

    @model_validator(mode="after")
    def valid(self):
        entities=[self.brand]+self.competitors
        names=set();aliases={};domains={}
        for e in entities:
            name=norm(e.name)
            if name in names:
                raise ValueError("Duplicate entity name")
            names.add(name)
            for alias in {norm(e.name),*(norm(x) for x in e.aliases)}:
                if len(alias)<2 or (alias in aliases and aliases[alias]!=name):
                    raise ValueError("Entity aliases must be distinct and unambiguous")
                aliases[alias]=name
            for domain in e.domains:
                domain=domain.lower()
                if any((domain==d or domain.endswith("."+d) or d.endswith("."+domain)) and owner!=name for d,owner in domains.items()):
                    raise ValueError("Overlapping domains across tracked entities")
                domains[domain]=name
        prompts={p.id for p in self.prompts}
        if len(prompts)!=len(self.prompts):
            raise ValueError("Duplicate prompt identifier")
        seen=set()
        for o in self.observations:
            if o.prompt_id not in prompts:
                raise ValueError("Observation references an unknown prompt")
            key=(o.prompt_id,norm(o.engine),norm(o.model),o.surface,norm(o.locale),o.sample)
            if key in seen:
                raise ValueError("Duplicate observation sample")
            seen.add(key)
        return self


def canonical(study):
    data=study.model_dump(mode="json")
    data["prompts"].sort(key=lambda p:p["id"])
    data["observations"].sort(key=lambda o:(o["prompt_id"],norm(o["engine"]),norm(o["model"]),o["surface"],norm(o["locale"]),o["sample"]))
    return data


def fingerprint(study):
    return hashlib.sha256(json.dumps(canonical(study),ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def mentioned(entity,text):
    value=norm(text)
    aliases={norm(entity.name),*(norm(a) for a in entity.aliases)}
    # Word-boundary literal matches; no sentiment or recommendation inferred.
    return any(re.search(r"(?<!\w)"+re.escape(alias)+r"(?!\w)",value) for alias in aliases)


def belongs(entity,domain):
    return any(domain==d.lower() or domain.endswith("."+d.lower()) for d in entity.domains)


def fraction(n,d):
    return round(n/d,6) if d else None


def analyze(study):
    prompts={p.id:p for p in study.prompts}
    entities=[study.brand]+study.competitors
    groups=defaultdict(list)
    for o in study.observations:
        p=prompts[o.prompt_id]
        # Never combine different surfaces, model versions, locales, or intent categories.
        groups[(norm(o.engine),norm(o.model),o.surface,norm(o.locale),p.intent)].append(o)
    result=[]
    for (engine,model,surface,locale,intent),rows in sorted(groups.items()):
        answered=[r for r in rows if r.status=="answered"]
        explicit=[r for r in answered if r.citations is not None]
        mentions={e.name:0 for e in entities}
        cited={e.name:0 for e in entities}
        domain_counts=defaultdict(int)
        for row in answered:
            for e in entities:
                mentions[e.name]+=int(mentioned(e,row.answer))
            if row.citations is not None:
                hosts={urlsplit(url).hostname.lower().rstrip(".") for url in row.citations}
                for host in hosts:
                    domain_counts[host]+=1
                for e in entities:
                    cited[e.name]+=int(any(belongs(e,h) for h in hosts))
        denominator=sum(mentions.values())
        result.append({"engine":engine,"model":model,"surface":surface,"locale":locale,"intent":intent,
                       "attempted":len(rows),"answered":len(answered),"citation_observed":len(explicit),
                       "distinct_prompts":len({r.prompt_id for r in answered}),"response_coverage":fraction(len(answered),len(rows)),
                       "entities":[{"name":e.name,"mentioned_responses":mentions[e.name],
                           "mention_rate":fraction(mentions[e.name],len(answered)),
                           "tracked_mention_share":fraction(mentions[e.name],denominator),
                           "cited_responses":cited[e.name],"citation_rate":fraction(cited[e.name],len(explicit)) if e.domains else None}
                           for e in entities],
                       "citation_domains":[{"domain":h,"responses":n,"tracked_brand":belongs(study.brand,h),
                           "tracked_competitor":any(belongs(e,h) for e in study.competitors)}
                           for h,n in sorted(domain_counts.items(),key=lambda a:(-a[1],a[0]))[:100]]})
    return {"version":"observed-geo/1","source":"user_supplied_observations","fingerprint":fingerprint(study),
            "groups":result,"observation_count":len(study.observations),
            "limitations":["Observations are supplied by the operator; platform origin is not independently verified.",
              "An API or local model is not the consumer search experience.",
              "Rates are per observed response, not estimated market share or sentiment.",
              "Missing citations stay unknown; an explicit empty list means no citations were observed.",
              "Literal brand mentions are not necessarily recommendations; generic aliases may yield false positives.",
              "Prompt intents are kept separate to avoid mixing branded prompts with discovery prompts."]}


class ProbeRequest(Contract):
    title:Short
    brand:Entity
    competitors:list[Entity]=Field(default_factory=list,max_length=10)
    prompt:Prompt
    locale:Short
    request_key:str=Field(pattern=r"^[a-zA-Z0-9_-]{12,80}$")
    confirm_model_call:Literal[True]
    provider:Literal['model_api','openai_search','crowther_search']='model_api'

    def study(self, model, status, answer=None, citations=None):
        return Study(title=self.title,brand=self.brand,competitors=self.competitors,
            prompts=[self.prompt],observations=[Observation(prompt_id=self.prompt.id,
                engine={"openai_search":"OpenAI search API","crowther_search":"Crowther Search","model_api":"Configured model endpoint"}[self.provider],model=model,surface="search_api" if self.provider!="model_api" else "model_api",
                locale=self.locale,sample=1,observed_at=datetime.now(timezone.utc),
                status=status,answer=answer,citations=citations)])


def probes_enabled():
    return bool(settings.marketing_visibility_probes_enabled and settings.marketing_model_base_url
                and settings.marketing_model_name)


def available_providers(org_id):
    providers=['model_api'] if probes_enabled() and org_id!='org-demo-001' else []
    if (settings.marketing_visibility_probes_enabled and settings.marketing_openai_search_key and settings.marketing_openai_search_model
        and org_id!='org-demo-001' and org_id in {v.strip() for v in settings.marketing_search_orgs.split(',')}):
        providers.append('openai_search')
    from app.services.crowther_search import configured
    if settings.marketing_visibility_probes_enabled and configured(org_id):providers.append('crowther_search')
    return providers

def model_for(provider):
    if provider=='crowther_search':return 'Crowther Search (writer version not reported)'
    return settings.marketing_openai_search_model if provider=='openai_search' else settings.marketing_model_name

def collect_model_answer(request,org_id=None):
    """Send only the selected prompt, never the tracked brand/competitor metadata."""
    if request.provider=='openai_search':return collect_openai_search(request)
    if request.provider=='crowther_search':
        from app.services.crowther_search import answer_observation
        return answer_observation(request,org_id)
    configured=settings.marketing_model_name
    try:
        base=settings.marketing_model_base_url.rstrip("/")
        p=urlsplit(base)
        if p.scheme not in ("http","https") or not p.hostname or p.username or p.password or p.query or p.fragment:
            raise ValueError("Invalid model endpoint")
        headers={"Authorization":"Bearer "+settings.marketing_model_api_key} if settings.marketing_model_api_key else {}
        from app.core.telemetry import dependency_span
        with dependency_span('configured_model','POST'), httpx.Client(timeout=httpx.Timeout(40.0,connect=5.0),follow_redirects=False,trust_env=False) as client:
            with client.stream("POST",base+"/chat/completions",headers=headers,json={"model":configured,
                "messages":[{"role":"user","content":request.prompt.text}],"max_tokens":800,"temperature":0.2}) as response:
                response.raise_for_status()
                buf=bytearray()
                for chunk in response.iter_bytes():
                    if len(buf)+len(chunk)>256*1024:
                        raise ValueError("Model response exceeded limit")
                    buf.extend(chunk)
        output=json.loads(buf)
        choice=output["choices"][0]
        answer=choice["message"]["content"]
        if not isinstance(answer,str) or not answer.strip() or len(answer)>12000:
            raise ValueError("Missing or oversized model answer")
        if choice.get("finish_reason") not in (None,"stop"):
            raise ValueError("Incomplete model answer")
        return request.study(output.get("model") or configured,"answered",answer)
    except (ValueError,TypeError,KeyError,IndexError,httpx.HTTPError):
        return request.study(configured,"failed")


def parse_openai_search(request, response):
    """Only structured url_citation annotations count as sources.
    A completed response without a completed search is not search evidence.
    """
    if response.get("status")!="completed":raise ValueError("Incomplete response")
    output=response.get("output",[])
    if not isinstance(output,list) or not any(item.get("type")=="web_search_call" and item.get("status")=="completed" for item in output):
        raise ValueError("No confirmed web search")
    parts=[];citations=[]
    for item in output:
        if item.get("type")!="message" or item.get("role")!="assistant" or item.get("status") not in (None,"completed"):continue
        for content in item.get("content",[]):
            if content.get("type")!="output_text":continue
            text=content.get("text")
            if not isinstance(text,str):raise ValueError("Invalid answer")
            parts.append(text)
            for annotation in content.get("annotations",[]):
                if annotation.get("type")!="url_citation":continue
                url=annotation.get("url")
                if not isinstance(url,str):raise ValueError("Invalid citation")
                http_url(url)
                if url not in citations:citations.append(url)
    answer="\n".join(parts)
    if not answer.strip() or len(answer)>12000 or len(citations)>100:raise ValueError("Missing or oversized search answer")
    return request.study(response.get("model") or model_for("openai_search"),"answered",answer,citations)

def collect_openai_search(request):
    """Official Responses API, not the ChatGPT consumer surface.
    No user-entered endpoint, no scraping, no raw answer/credential logging.
    """
    from app.services import provider_data as pd
    model=model_for("openai_search")
    try:
        with pd.client() as c:
            data=pd.call(c,"POST","https://api.openai.com/v1/responses",
                headers={"Authorization":"Bearer "+settings.marketing_openai_search_key},
                payload={"model":model,"input":request.prompt.text,"tools":[{"type":"web_search","search_context_size":"low"}],
                         "tool_choice":"required","max_output_tokens":1200,"store":False})
        return parse_openai_search(request,data)
    except (pd.ProviderError,ValueError,TypeError,KeyError,AttributeError,IndexError):
        return request.study(model,"failed")
