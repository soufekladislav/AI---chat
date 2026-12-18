"""Bounded support telemetry. No ordinary conversation text is copied.
Only explicitly marked, server-authorized administrator test turns may contain text.
No model/provider calls, and no diagnostic failure blocks a reply.
"""
import json,re,uuid
from urllib.parse import urlsplit
import chat_store as store

def identifier(value):
    try:return str(uuid.UUID(str(value)))
    except (ValueError,TypeError,AttributeError):return None

def public_url(value):
    try:
        p=urlsplit(str(value or ""))
        if p.scheme!="https" or not p.hostname or p.username or p.password or p.port not in (443,None):return ""
        if re.search(r"(?i)(wp-admin|wp-json|wp-login|token|secret|password|/[\w-]{32,}(?:/|$))",p.path):return ""
        return "https://"+p.hostname+p.path[:500]
    except (ValueError,TypeError):return ""

def test_text(value,n):
    value=str(value or "")[:n]
    # Explicit test mode is for synthetic/public questions, not customer data.
    # Best-effort masking; not a claim of comprehensive anonymization.
    value=re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}","[email]",value)
    value=re.sub(r"(?i)\b(?:bearer\s+\S+|(?:api[_ -]?key|token|secret|password|heslo)\s*[:=]\s*\S+)","[credential]",value)
    value=re.sub(r"https?://[^\s<>]+",lambda m:public_url(m.group()) or "[url]",value)
    return value

def mark_test(message,allowed):
    if allowed and message.startswith("/diag "):
        text=message[6:].strip()
        if text:return text,True
    return message,False

def record(source,request_id,result,reply,cards,*,site_id="",test=False,prompt="",public_search=None,knowledge=None,thread_id=None):
    if source not in ("fresh-chat","fresh-advisor") or not identifier(request_id):return
    if source=="fresh-advisor" and not identifier(site_id):return
    public_search=public_search if isinstance(public_search,dict) else {}
    knowledge=knowledge if isinstance(knowledge,dict) else {}
    cards=[c for c in (cards or [])[:4] if isinstance(c,dict)]
    body={"stage":"chat_renderer","status":"completed","output_chars":len(str(reply or "")),
          "card_count":len(cards),"card_urls":[u for c in cards if (u:=public_url(c.get("url")))],
          "internet_configured":bool(public_search.get("internet_configured")),
          "search_status":str(public_search.get("external_status") or "not_requested")[:30],
          "local_source_count":len(knowledge.get("sources") or []) if isinstance(knowledge.get("sources"),list) else 0,
          "test":bool(test)}
    if test:
        body.update(prompt=test_text(prompt,4000),answer=test_text(reply,16000),test_thread_id=identifier(thread_id))
        if isinstance(result.get("diagnostic_search_query"),str):body["search_query"]=test_text(result["diagnostic_search_query"],500)
        # TEXT is byte-bounded in MariaDB, independent of character count.
        if len(json.dumps(body,ensure_ascii=False).encode("utf-8"))>60000:
            body["answer"]=body["answer"].encode("utf-8")[:42000].decode("utf-8","ignore")
            body["answer_truncated"]=True
    try:
        with store.transaction() as cur:
            cur.execute("DELETE FROM chat_diagnostic_events WHERE created_at<UTC_TIMESTAMP()-INTERVAL 24 HOUR")
            cur.execute("""INSERT IGNORE INTO chat_diagnostic_events(source,site_id,request_id,job_id,payload_json)
                           VALUES(%s,%s,%s,%s,%s)""",(source,site_id,request_id,identifier(result.get("job_id") or result.get("run_id")),json.dumps(body,ensure_ascii=False)))
    except Exception:
        # Diagnostics must not cause a retry or interrupt the paid response.
        return

def _date(value):
    return value.isoformat()+"Z" if hasattr(value,"isoformat") else None

def directory():
    import chat_search,chat_tools
    rows=store.fetchall("""SELECT id,origin,name,enabled,connected_at,last_seen,
                          (secret_hash IS NOT NULL AND engine_hash IS NOT NULL) AS paired
                          FROM chat_advisor_sites ORDER BY origin LIMIT 500""")
    config=chat_search.settings()
    hosts=store.fetchall("SELECT app_code,origin,name,enabled,connected_at,(secret_cipher IS NOT NULL) AS paired FROM chat_embed_hosts ORDER BY app_code LIMIT 100")
    return {"worker_hosts":[{"app":r["app_code"],"origin":public_url(r["origin"]),"name":test_text(r["name"],120),"enabled":bool(r["enabled"]),"paired":bool(r["paired"]),"connected_at":_date(r["connected_at"])} for r in hosts],
            "sites":[{"id":r["id"],"origin":public_url(r["origin"]),"name":test_text(r["name"],120),
                      "enabled":bool(r["enabled"]),"paired":bool(r["paired"]),
                      "connected_at":_date(r["connected_at"]),"last_seen":_date(r["last_seen"])} for r in rows],
            "public_sources":[{"name":test_text(s.get("name"),120),"origin":public_url(s.get("origin")),
                               "core":bool(s.get("core")),"enabled":bool(s.get("enabled"))}
                              for s in config.get("sites",[])[:100]],
            "search":{"standalone_enabled":bool(config.get("web_enabled")),"advisor_enabled":bool(config.get("advisor_shared"))},
            "product_features":[{"code":r["code"],"implementation":r["state"],"enabled":r["enabled"]} for r in chat_tools.product_rows()]}

def events(section,source="",job_id="",limit=30,offset=0,include_test=False):
    # No raw user/account identifiers, hashes, credentials, history or arbitrary data.
    with store.transaction() as cur:
        cur.execute("DELETE FROM chat_diagnostic_events WHERE created_at<UTC_TIMESTAMP()-INTERVAL 24 HOUR")
    where=["created_at>=UTC_TIMESTAMP()-INTERVAL 24 HOUR"];args=[]
    if source:where.append("source=%s");args.append(source)
    if job_id:where.append("job_id=%s");args.append(job_id)
    if section=="tests":where.append("JSON_EXTRACT(payload_json,'$.test')=true")
    if section=="errors":where.append("JSON_UNQUOTE(JSON_EXTRACT(payload_json,'$.status')) IN ('failed','unknown')")
    condition=" AND ".join(where)
    count=store.fetchone("SELECT COUNT(*) AS n FROM chat_diagnostic_events WHERE "+condition,tuple(args))["n"]
    rows=store.fetchall("SELECT source,site_id,request_id,job_id,payload_json,created_at FROM chat_diagnostic_events WHERE "+condition+" ORDER BY created_at DESC,request_id DESC LIMIT %s OFFSET %s",tuple(args+[limit,offset]))
    out=[]
    for r in rows:
        try:body=json.loads(r["payload_json"])
        except (ValueError,TypeError):continue
        if not include_test or not body.get("test"):
            body.pop("prompt",None);body.pop("answer",None);body.pop("test_thread_id",None);body.pop("search_query",None);body.pop("answer_truncated",None)
        out.append({"source":r["source"],"site_id":r["site_id"] or None,"request_id":r["request_id"],"job_id":r["job_id"],"created_at":_date(r["created_at"]),**body})
    return {"events":out,"pagination":{"total":int(count),"limit":limit,"offset":offset,"next_offset":offset+limit if offset+limit<count else None}}

def advisor_runs(source="",limit=30,offset=0,errors_only=False):
    # Includes failures before an Engine job exists and pending requests.
    if source=="fresh-chat":return {"runs":[],"next_offset":None}
    failure_clause=" AND r.state IN ('failed','unknown')" if errors_only else ""
    rows=store.fetchall("""SELECT r.site_id,s.origin,r.request_id,r.run_id,r.state,r.cost_microusd,r.created_at,r.finished_at
                           FROM chat_advisor_runs r JOIN chat_advisor_sites s ON s.id=r.site_id
                           WHERE r.created_at>=UTC_TIMESTAMP()-INTERVAL 24 HOUR"""+failure_clause+" ORDER BY r.created_at DESC,r.request_id DESC LIMIT %s OFFSET %s",(limit,offset))
    return {"runs":[{"site_id":r["site_id"],"origin":public_url(r["origin"]),"request_id":r["request_id"],
                      "job_id":identifier(r["run_id"]),"status":r["state"],"cost_usd":r["cost_microusd"]/1000000 if r["cost_microusd"] is not None else None,
                      "created_at":_date(r["created_at"]),"finished_at":_date(r["finished_at"])} for r in rows],
            "next_offset":offset+limit if len(rows)==limit else None}


def record_error(request_id,category):
    if not identifier(request_id):return
    if not isinstance(category,str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,60}",category):category="ChatError"
    body={"stage":"chat_renderer","status":"failed","error_category":category,"test":False}
    try:
        with store.transaction() as cur:
            cur.execute("DELETE FROM chat_diagnostic_events WHERE created_at<UTC_TIMESTAMP()-INTERVAL 24 HOUR")
            cur.execute("""INSERT IGNORE INTO chat_diagnostic_events(source,site_id,request_id,job_id,payload_json)
                           VALUES('fresh-chat','',%s,NULL,%s)""",(request_id,json.dumps(body)))
    except Exception:pass

def errors(source="",job_id="",limit=30,offset=0):
    from chat_diagnostic_log import configured_errors
    data=events("errors",source,job_id,limit,offset,False)
    if not job_id:
        data.update(advisor_runs(source,limit,offset,errors_only=True))
        data["runtime_log"]=configured_errors(limit=limit) if not source or source=="fresh-chat" else {"state":"not_applicable"}
    return data
