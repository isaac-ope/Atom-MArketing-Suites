"""Bounded public-web HTML scan. No arbitrary internal fetch or fabricated scores.
DNS results are validated and connections pinned to the selected public address.
Deploy with network egress filtering as an independent control.
"""
import http.client
import ipaddress
import socket
import ssl
import time
from html.parser import HTMLParser
from threading import BoundedSemaphore
from urllib.parse import urlsplit, urlunsplit, urljoin
from pydantic import BaseModel, ConfigDict, Field

MAX_BODY=1024*1024
LIMIT=BoundedSemaphore(4)


class ScanRejected(ValueError):
    pass


class ScanInput(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    url:str=Field(min_length=4,max_length=2048)


def target(value):
    try:
        url=value if "://" in value else "https://"+value
        if any(ord(ch)<33 or ord(ch)==127 for ch in url) or len(url)>2048:
            raise ScanRejected("Invalid URL")
        parts=urlsplit(url)
        if parts.scheme not in ("https","http") or not parts.hostname or parts.username is not None or parts.password is not None:
            raise ScanRejected("Only public HTTP(S) URLs without credentials are supported")
        port=443 if parts.scheme=="https" else 80
        if parts.port not in (None,port):
            raise ScanRejected("Only default web ports are supported")
        if "%" in parts.hostname:
            raise ScanRejected("Scoped IP addresses are not supported")
        host=parts.hostname.encode("idna").decode("ascii")
        path=parts.path or "/"
        if parts.query:
            path+="?"+parts.query
        path.encode("ascii")
        return urlunsplit((parts.scheme,parts.netloc,parts.path,parts.query,"")),parts.scheme,host,port,path
    except (UnicodeError,ValueError) as exc:
        if isinstance(exc,ScanRejected):
            raise
        raise ScanRejected("Invalid public website URL") from None


def public_address(host,port):
    try:
        answers=socket.getaddrinfo(host,port,type=socket.SOCK_STREAM)
    except OSError:
        raise ScanRejected("DNS lookup failed") from None
    ips=[]
    for answer in answers:
        raw=answer[4][0]
        address=ipaddress.ip_address(raw)
        if isinstance(address,ipaddress.IPv6Address) and address.ipv4_mapped:
            address=address.ipv4_mapped
        if not address.is_global or address.is_multicast or address.is_reserved:
            raise ScanRejected("Target resolves to a non-public address")
        ips.append(raw)
    if not ips:
        raise ScanRejected("No public address available")
    return ips[0]


class PinnedHTTP(http.client.HTTPConnection):
    def __init__(self,host,port,ip,tls,timeout):
        super().__init__(host,port,timeout=timeout)
        self.ip=ip
        self.tls=tls

    def connect(self):
        self.sock=socket.create_connection((self.ip,self.port),self.timeout)
        if self.tls:
            try:
                self.sock=ssl.create_default_context().wrap_socket(self.sock,server_hostname=self.host)
            except BaseException:
                self.sock.close()
                raise


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.in_title=False
        self.title=[]
        self.description=False
        self.h1=0
        self.canonical=False
        self.noindex=False

    def handle_starttag(self,tag,attrs):
        values={key:(value or "") for key,value in attrs}
        if tag=="title":
            self.in_title=True
        elif tag=="h1":
            self.h1+=1
        elif tag=="meta":
            name=values.get("name","").lower()
            if name=="description" and values.get("content","").strip():
                self.description=True
            if name in ("robots","googlebot") and "noindex" in values.get("content","").lower().replace(" ", "").split(","):
                self.noindex=True
        elif tag=="link" and "canonical" in values.get("rel","").lower().split() and values.get("href"):
            self.canonical=True

    def handle_endtag(self,tag):
        if tag=="title":
            self.in_title=False

    def handle_data(self,data):
        if self.in_title and sum(map(len,self.title))<500:
            self.title.append(data[:500])


def inspect_html(html):
    p=PageParser();p.feed(html);p.close()
    values={"title":bool("".join(p.title).strip()),"description":p.description,"h1":p.h1>0,
            "canonical":p.canonical}
    checks=[{"key":name,"state":"pass" if present else "fail","evidence":"Present" if present else "Not observed in returned HTML"}
            for name,present in values.items()]
    checks.append({"key":"robots_noindex","state":"fail" if p.noindex else "pass",
                   "evidence":"noindex meta directive observed" if p.noindex else "No noindex meta directive observed; headers and robots.txt are not assessed"})
    return checks


def fetch(value):
    deadline=time.monotonic()+20
    current=value
    visited=set()
    for _ in range(4):
        url,scheme,host,port,path=target(current)
        if url in visited:
            raise ScanRejected("Redirect loop")
        visited.add(url)
        ip=public_address(host,port)
        remaining=deadline-time.monotonic()
        if remaining<=0:
            raise ScanRejected("Scan deadline exceeded")
        conn=PinnedHTTP(host,port,ip,scheme=="https",min(5,remaining))
        try:
            conn.request("GET",path,headers={"User-Agent":"AtomMarketingScanner/2","Accept":"text/html,application/xhtml+xml",
                                             "Accept-Encoding":"identity","Connection":"close"})
            response=conn.getresponse()
            headers_ms=round((20-(deadline-time.monotonic()))*1000)
            if response.status in (301,302,303,307,308):
                loc=response.getheader("Location")
                if not loc:
                    raise ScanRejected("Redirect missing destination")
                next_url=urljoin(url,loc)
                if scheme=="https" and urlsplit(next_url).scheme=="http":
                    raise ScanRejected("HTTPS downgrade redirect rejected")
                current=next_url
                continue
            content_type=(response.getheader("Content-Type") or "").lower()
            if not 200<=response.status<300 or not ("text/html" in content_type or "application/xhtml+xml" in content_type):
                return url,response.status,headers_ms,None
            if response.getheader("Content-Encoding","identity").lower() not in ("identity",""):
                raise ScanRejected("Unsupported encoded response")
            body=bytearray()
            while True:
                if time.monotonic()>deadline:
                    raise ScanRejected("Scan deadline exceeded")
                chunk=response.read1(65536)
                if not chunk:
                    break
                body.extend(chunk)
                if len(body)>MAX_BODY:
                    raise ScanRejected("HTML exceeds scan size limit")
            return url,response.status,headers_ms,body.decode("utf-8",errors="replace")
        except (OSError,http.client.HTTPException,ssl.SSLError):
            raise ScanRejected("Public website fetch failed") from None
        finally:
            conn.close()
    raise ScanRejected("Too many redirects")


def scan_public(url):
    if not LIMIT.acquire(blocking=False):
        raise ScanRejected("Scanner capacity reached; retry later")
    try:
        final,status,ms,html=fetch(url)
        checks=inspect_html(html) if html is not None else []
        checks.extend([
            {"key":"https","state":"pass" if final.startswith("https://") else "fail","evidence":"Final response transport"},
            {"key":"response_headers_ms","state":"observed","evidence":ms},
            {"key":"core_web_vitals","state":"unknown","evidence":"Requires browser or field telemetry"},
            {"key":"search_ranking","state":"unknown","evidence":"Requires Search Console or SERP data"},
            {"key":"ai_visibility","state":"unknown","evidence":"Requires observed AI answers and citations"},
            {"key":"revenue_at_risk","state":"unknown","evidence":"Requires measured causal conversion impact"}])
        return {"version":"public-html-scan/2","url":final,"http_status":status,"live_fetch":True,
                "html_available":html is not None,"source":"public_http_observation","checks":checks,
                "overall_score":None,"revenue_at_risk_monthly":None,"lost_visits_monthly":None}
    finally:
        LIMIT.release()
