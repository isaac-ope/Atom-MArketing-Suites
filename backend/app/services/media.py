"""Operator-owned ComfyUI API graphs, no arbitrary user workflow execution."""
import json,hashlib,re,copy
from urllib.parse import urlsplit
from typing import Literal
from pydantic import Field
from app.services.growth import Contract
from app.core.config import settings
from app.services import provider_data as pd

MAX_ASSET=25*1024*1024
class Generate(Contract):
    kind:Literal["image","video"]
    prompt:str=Field(min_length=3,max_length=2500)
    request_key:str=Field(pattern=r"^[A-Za-z0-9_-]{12,80}$")
    confirm_generation:Literal[True]

def config(kind):
    try:
        base=settings.marketing_comfy_base_url.rstrip("/")
        p=urlsplit(base)
        if p.scheme not in ("http","https") or not p.hostname or p.username or p.password or p.query or p.fragment:raise ValueError()
        obj=json.loads(settings.marketing_comfy_workflows)[kind]
        if not isinstance(obj,dict) or set(obj)!={"graph","prompt_node","output_node"}:raise ValueError()
        graph=obj["graph"]
        if not isinstance(graph,dict) or len(graph)>200 or not isinstance(graph[obj["prompt_node"]]["inputs"].get("text"),str):raise ValueError()
        if obj["output_node"] not in graph:raise ValueError()
        return base,obj
    except (ValueError,KeyError,TypeError,IndexError):raise pd.ProviderError("Configure an operator-reviewed ComfyUI API graph for this media type") from None

def capabilities():
    kinds=[]
    for kind in ("image","video"):
        try:config(kind);kinds.append(kind)
        except pd.ProviderError:pass
    return kinds

def digest_config(base,obj):
    return hashlib.sha256(json.dumps({"endpoint":base,"workflow":obj},sort_keys=True).encode()).hexdigest()
def headers():
    return {"Authorization":"Bearer "+settings.marketing_comfy_api_key} if settings.marketing_comfy_api_key else {}
def submit(base,obj,prompt,id):
    graph=copy.deepcopy(obj["graph"])
    graph[obj["prompt_node"]]["inputs"]["text"]=prompt
    with pd.client() as c:
        response=pd.call(c,"POST",base+"/prompt",headers=headers(),payload={"prompt":graph,"client_id":id})
    provider=response.get("prompt_id")
    if not isinstance(provider,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}",provider) or response.get("node_errors"):
        raise pd.ProviderError("Generation was not acknowledged")
    return provider

def verified_mime(raw,kind):
    if kind=="image":
        if raw.startswith(b"\x89PNG\r\n\x1a\n"):return "image/png"
        if raw.startswith(b"\xff\xd8\xff"):return "image/jpeg"
        if raw[:4]==b"RIFF" and raw[8:12]==b"WEBP":return "image/webp"
    else:
        if len(raw)>12 and raw[4:8]==b"ftyp":return "video/mp4"
        if raw.startswith(b"\x1a\x45\xdf\xa3"):return "video/webm"
        if raw.startswith((b"GIF87a",b"GIF89a")):return "image/gif"
    raise pd.ProviderError("Unexpected media bytes; no asset saved")

def result(base,obj,provider,kind):
    with pd.client() as c:
        data=pd.call(c,"GET",base+"/history/"+provider,headers=headers())
        entry=data.get(provider)
        if not entry:return None
        status=entry.get("status",{})
        if status.get("status_str")=="error":raise pd.ProviderError("Model workflow failed")
        if not status.get("completed"):return None
        output=entry.get("outputs",{}).get(obj["output_node"],{})
        files=output.get("images",[]) if kind=="image" else output.get("videos",[])+output.get("gifs",[])
        if not files:raise pd.ProviderError("Configured output node returned no media")
        file=files[0];filename=file.get("filename");subfolder=file.get("subfolder","")
        if not isinstance(filename,str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,160}",filename) or filename in (".",".."):
            raise pd.ProviderError("Invalid output filename")
        if not isinstance(subfolder,str) or len(subfolder)>200 or any(not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",x) for x in subfolder.split("/") if subfolder):
            raise pd.ProviderError("Invalid output subfolder")
        if file.get("type")!="output":raise pd.ProviderError("Output file is not a generated asset")
        buf=bytearray()
        with c.stream("GET",base+"/view",headers=headers(),params={"filename":filename,"subfolder":subfolder,"type":"output"}) as res:
            if res.status_code!=200:raise pd.ProviderError("Generated file unavailable")
            for chunk in res.iter_bytes():
                if len(buf)+len(chunk)>MAX_ASSET:raise pd.ProviderError("Asset exceeds 25 MB")
                buf.extend(chunk)
        raw=bytes(buf);return raw,verified_mime(raw,kind)
