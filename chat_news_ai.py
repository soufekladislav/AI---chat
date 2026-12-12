"""Fresh News private Engine client, never use normal stored conversation for articles."""
import os
import uuid
import threading
import time
import re
import logging
from html.parser import HTMLParser
import httpx

_cache={}
_lock=threading.Lock()
_busy=False
TTL=600
MAX_CACHE=2000

class NewsAIError(Exception):
    pass

def enabled():
    return os.getenv("FRESH_NEWS_AI_ENABLED","false").strip().lower() in ("true","1","yes","on")

def headlines_enabled():
    return enabled() or os.getenv("FRESH_NEWS_HEADLINES_ENABLED","false").strip().lower() in ("true","1","yes","on")

def engine(kind,content,user=None):
    if not (headlines_enabled() if kind=="headlines" else enabled()):
        raise NewsAIError("Soukromé AI zpracování zatím není aktivní.")
    root=os.getenv("FRESH_ENGINE_URL","https://aiengine.freshcrackers.cz").rstrip("/")
    key=os.getenv("FRESH_ENGINE_API_KEY","").strip()
    if not key or not root.startswith("https://"):raise NewsAIError("AI Engine není nastaven.")
    payload={"kind":kind,"content":content,"request_id":str(uuid.uuid4())}
    if user:
        payload["identity"]={"chat_user_id":int(user["id"]),"fresh_user_id":int(user["fresh_user_id"]) if user.get("fresh_user_id") else None,"account_kind":"central" if user.get("fresh_user_id") else "local"}
    try:
        with httpx.Client(timeout=httpx.Timeout(25 if kind=="headlines" else 125,connect=5),follow_redirects=False,trust_env=False) as client:
            response=client.post(root+"/v1/internal/news/run",json=payload,headers={"Authorization":"Bearer "+key})
        if response.status_code==402:raise NewsAIError("Nedostatek kreditů. Doplň je v profilu.")
        if response.status_code==403:raise NewsAIError("Propoj účet s Fresh AI Engine.")
        if response.status_code==429:raise NewsAIError("Dočasný limit Fresh News. Zkus to později.")
        if response.status_code!=200:
            if kind=="headlines":
                logging.getLogger(__name__).warning("Fresh News headlines Engine HTTP %d",response.status_code)
            raise NewsAIError("AI zpracování není dostupné nebo nebylo potvrzeno. Požadavek automaticky neopakuji.")
        data=response.json()
        if not isinstance(data,dict) or data.get("ok") is not True:raise NewsAIError("AI zpracování nebylo potvrzeno.")
        return data
    except NewsAIError:raise
    except Exception:raise NewsAIError("Spojení s AI Engine se nepodařilo potvrdit. Požadavek automaticky neopakuji.") from None

def translate_titles(items, cache_only=False):
    # One bounded AI batch per request, with no concurrent fan-out per process.
    # Initial feed only reads RAM; a separate signed-batch request does the work.
    global _busy
    if not headlines_enabled():return "disabled"
    now=time.monotonic()
    wanted={}
    with _lock:
        for k in list(_cache):
            if _cache[k][0]<=now:_cache.pop(k,None)
        for item in items:
            if not item.get("translate_titles") or str(item.get("language","")).lower().split("-")[0]=="cs":continue
            k=(item["language"],item["title"])
            if k in _cache:
                item["title_cs"]=_cache[k][1]
            elif len(wanted)<10 or k in wanted:wanted.setdefault(k,[]).append(item)
        if not wanted:return "cached"
        if cache_only:return "pending"
        if _busy:return "busy"
        _busy=True
    try:
        keys=list(wanted)
        result=engine("headlines",[k[1] for k in keys]).get("output")
        if not isinstance(result,list) or len(result)!=len(keys) or any(not isinstance(x,str) or not x.strip() or len(x)>500 for x in result):
            logging.getLogger(__name__).warning("Fresh News headlines invalid output")
            return "unavailable"
        with _lock:
            for k,value in zip(keys,result):
                while len(_cache)>=MAX_CACHE:_cache.pop(next(iter(_cache)))
                _cache[k]=(time.monotonic()+TTL,value)
                for item in wanted[k]:item["title_cs"]=value
        return "translated"
    except NewsAIError:
        # Fixed diagnostic text only, never provider response or headline content.
        logging.getLogger(__name__).warning("Fresh News headlines request not completed")
        return "unavailable"
    finally:
        with _lock:_busy=False

class ArticleParser(HTMLParser):
    """Conservative extraction: only explicit article paragraphs; no hidden text."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.article=0
        self.paragraph=False
        self.blocked=[]
        self.parts=[]
        self.current=[]
        self.paywall=False
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=="meta" and (attrs.get("itemprop") or "").lower()=="isaccessibleforfree" and (attrs.get("content") or "").lower() in ("false","0"):self.paywall=True
        if tag=="article":self.article+=1
        if tag in ("script","style","aside","nav","footer","form","template","noscript") or "hidden" in attrs or attrs.get("aria-hidden")=="true":
            self.blocked.append(tag)
        if self.article and not self.blocked and tag=="p":self.paragraph=True;self.current=[]
    def handle_endtag(self,tag):
        if self.blocked and self.blocked[-1]==tag:self.blocked.pop();return
        if tag=="p" and self.paragraph:
            value=" ".join("".join(self.current).split())
            if value:self.parts.append(value)
            self.paragraph=False;self.current=[]
        if tag=="article":self.article=max(0,self.article-1)
    def handle_data(self,data):
        if self.article and self.paragraph and not self.blocked:self.current.append(data)

def extract_article(raw):
    html=raw.decode("utf-8",errors="replace")
    if re.search(r'"isAccessibleForFree"\s*:\s*(?:false|"false")',html,re.I):
        raise NewsAIError("Článek je označen jako placený nebo omezený.")
    parser=ArticleParser();parser.feed(html)
    result="\n\n".join(parser.parts)
    if parser.paywall or len(result)<120:
        raise NewsAIError("Veřejný text článku se nepodařilo bezpečně načíst.")
    if len(result)>12000:raise NewsAIError("Článek překračuje limit dočasného překladu; otevři originál.")
    return result
