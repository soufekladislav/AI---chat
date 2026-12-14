"""Fresh Chat notification inbox and opt-in Web Push. No AI or article content persisted."""
import base64
import hashlib
import json
import os
import re
import secrets
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
import click
from flask import Blueprint, abort, flash, g, jsonify, redirect, render_template, request, session
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
import chat_store as store
from chat_auth import login_required, admin_required, csrf_required

bp=Blueprint("notices",__name__)
PUSH_HOSTS={"fcm.googleapis.com","android.googleapis.com","web.push.apple.com","updates.push.services.mozilla.com","notify.windows.com"}
PUSH_SUFFIXES=(".push.services.mozilla.com",".push.apple.com",".notify.windows.com")
TARGETS={"/","/news","/account/profile","/account/notifications","/install"}
KINDS={"system","news","personal"}

def token_hash(value):
    return hashlib.sha256(value.encode()).hexdigest()

def validate_subscription(data):
    if not isinstance(data,dict):raise ValueError("Invalid subscription")
    endpoint=data.get("endpoint")
    if not isinstance(endpoint,str) or not 1<=len(endpoint)<=2500 or any(ord(x)<33 for x in endpoint):
        raise ValueError("Invalid endpoint")
    p=urlsplit(endpoint)
    if p.scheme!="https" or p.username or p.password or p.port not in (None,443) or p.fragment or not p.hostname:
        raise ValueError("Invalid endpoint")
    if p.hostname not in PUSH_HOSTS and not p.hostname.endswith(PUSH_SUFFIXES):
        raise ValueError("Unsupported push service")
    keys=data.get("keys")
    if not isinstance(keys,dict):raise ValueError("Missing push keys")
    for name,length in (("p256dh",65),("auth",16)):
        key=keys.get(name)
        if not isinstance(key,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}",key):raise ValueError("Invalid push key")
        raw=base64.urlsafe_b64decode(key+"="*(-len(key)%4))
        if len(raw)!=length:raise ValueError("Invalid push key length")
        if name=="p256dh":ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(),raw)
    return {"endpoint":endpoint,"keys":{k:keys[k] for k in ("p256dh","auth")}}

def push_config():
    path=os.getenv("CHAT_PUSH_VAPID_KEY_FILE","").strip()
    subject=os.getenv("CHAT_PUSH_VAPID_SUBJECT","").strip()
    if not path or not re.fullmatch(r"mailto:[^@\s]+@[^@\s]+",subject):return None
    try:
        p=Path(path)
        if not p.is_absolute():return None
        p=p.resolve()
        if p.is_relative_to(Path(__file__).resolve().parent) or p.stat().st_mode & 0o077:return None
        key=serialization.load_pem_private_key(p.read_bytes(),password=None)
        if not isinstance(key,ec.EllipticCurvePrivateKey) or not isinstance(key.curve,ec.SECP256R1):return None
        raw=key.public_key().public_bytes(serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint)
        return str(p),subject,base64.urlsafe_b64encode(raw).decode().rstrip("=")
    except (OSError,ValueError,TypeError):return None

def insert_notice(cur,uid,kind,title,body,target,event):
    """Deduplicate by recipient + event; insert push jobs only for existing opt-ins."""
    if kind not in KINDS or target not in TARGETS:raise ValueError("Invalid notice")
    cur.execute("INSERT IGNORE INTO chat_notices(user_id,kind,title,body,target,event_key) VALUES(%s,%s,%s,%s,%s,%s)",
                (uid,kind,title,body,target,token_hash(event)))
    if not cur.rowcount:return False
    nid=cur.lastrowid
    cur.execute("""INSERT IGNORE INTO chat_push_queue(notice_id,subscription_id)
                   SELECT %s,s.id FROM chat_push_subscriptions s
                   JOIN chat_browser_sessions b ON b.token_hash=s.session_hash
                   WHERE s.user_id=%s AND b.expires_at>UTC_TIMESTAMP()""",(nid,uid))
    return True

@bp.get("/account/notifications")
@login_required
def inbox():
    return render_template("notifications.html")

@bp.get("/api/notices")
@login_required
def listing():
    uid=g.user["id"]
    rows=store.fetchall("SELECT id,kind,title,body,target,created_at,read_at FROM chat_notices WHERE user_id=%s ORDER BY id DESC LIMIT 100",(uid,))
    unread=store.fetchone("SELECT COUNT(*) AS n FROM chat_notices WHERE user_id=%s AND read_at IS NULL",(uid,))["n"]
    pref=store.fetchone("SELECT news_enabled FROM chat_notice_preferences WHERE user_id=%s",(uid,))
    cfg=push_config()
    sh=token_hash(session["browser_session"]) if session.get("browser_session") else ""
    subs=store.fetchone("""SELECT COUNT(*) AS n,COALESCE(SUM(s.session_hash=%s),0) AS current_count
                           FROM chat_push_subscriptions s JOIN chat_browser_sessions b ON b.token_hash=s.session_hash
                           WHERE s.user_id=%s AND b.expires_at>UTC_TIMESTAMP()""",(sh,uid))
    news_enabled=bool(pref and pref["news_enabled"])
    return jsonify(items=rows,unread=unread,news_enabled=news_enabled,enabled=news_enabled or bool(subs["n"]),
                   browser_registered=bool(subs["current_count"]),push_key=cfg[2] if cfg else None)

@bp.get("/api/notices/count")
@login_required
def count():
    row=store.fetchone("SELECT COUNT(*) AS n FROM chat_notices WHERE user_id=%s AND read_at IS NULL",(g.user["id"],))
    return jsonify(unread=row["n"])

@bp.post("/api/notices/read")
@login_required
@csrf_required
def mark_read():
    data=request.get_json(silent=True)
    if not isinstance(data,dict):abort(400)
    nid=data.get("id")
    with store.transaction() as cur:
        if data.get("all") is True:
            cur.execute("UPDATE chat_notices SET read_at=UTC_TIMESTAMP() WHERE user_id=%s AND read_at IS NULL",(g.user["id"],))
        elif isinstance(nid,int) and nid>0:
            cur.execute("UPDATE chat_notices SET read_at=UTC_TIMESTAMP() WHERE user_id=%s AND id=%s AND read_at IS NULL",(g.user["id"],nid))
        else:abort(400)
    return jsonify(ok=True)

@bp.post("/api/notices/preferences")
@login_required
@csrf_required
def preferences():
    data=request.get_json(silent=True)
    if not isinstance(data,dict):abort(400)
    enabled=data.get("enabled",data.get("news_enabled"))
    if not isinstance(enabled,bool):abort(400)
    uid=g.user["id"]
    with store.transaction() as cur:
        # Serialize with subscribe; opt-out removes all existing device queues
        # through foreign keys, not the user's saved inbox.
        cur.execute("SELECT id FROM chat_users WHERE id=%s AND is_active=1 FOR UPDATE",(uid,))
        if not cur.fetchone():abort(403)
        cur.execute("""INSERT INTO chat_notice_preferences(user_id,news_enabled) VALUES(%s,%s)
                       ON DUPLICATE KEY UPDATE news_enabled=VALUES(news_enabled)""",(uid,int(enabled)))
        if "enabled" in data and not enabled:
            cur.execute("DELETE FROM chat_push_subscriptions WHERE user_id=%s",(uid,))
    return jsonify(ok=True)

@bp.post("/api/notices/subscribe")
@login_required
@csrf_required
def subscribe():
    if not push_config() or not session.get("browser_session"):abort(503)
    try:sub=validate_subscription(request.get_json(silent=True))
    except (ValueError,TypeError):abort(400)
    uid=g.user["id"]
    sh=token_hash(session["browser_session"])
    eh=token_hash(sub["endpoint"])
    with store.transaction() as cur:
        cur.execute("SELECT id FROM chat_users WHERE id=%s AND is_active=1 FOR UPDATE",(uid,))
        if not cur.fetchone():abort(403)
        cur.execute("SELECT COUNT(*) AS n FROM chat_push_subscriptions WHERE user_id=%s AND endpoint_hash<>%s",(uid,eh))
        if cur.fetchone()["n"]>=10:abort(429)
        # Idempotent registration on the same session preserves pending notices.
        cur.execute("SELECT id,user_id,session_hash FROM chat_push_subscriptions WHERE endpoint_hash=%s FOR UPDATE",(eh,))
        old=cur.fetchone()
        if old and int(old["user_id"])==int(uid) and old["session_hash"]==sh:
            cur.execute("UPDATE chat_push_subscriptions SET subscription_json=%s WHERE id=%s",(json.dumps(sub),old["id"]))
        else:
            if old:cur.execute("DELETE FROM chat_push_subscriptions WHERE id=%s",(old["id"],))
            cur.execute("INSERT INTO chat_push_subscriptions(user_id,session_hash,endpoint_hash,subscription_json) VALUES(%s,%s,%s,%s)",(uid,sh,eh,json.dumps(sub)))
    return jsonify(ok=True)

@bp.post("/api/notices/unsubscribe")
@login_required
@csrf_required
def unsubscribe():
    data=request.get_json(silent=True)
    if not isinstance(data,dict):abort(400)
    endpoint=data.get("endpoint")
    if not isinstance(endpoint,str) or len(endpoint)>2500:abort(400)
    with store.transaction() as cur:
        cur.execute("DELETE FROM chat_push_subscriptions WHERE user_id=%s AND endpoint_hash=%s",(g.user["id"],token_hash(endpoint)))
    return jsonify(ok=True)

@bp.route("/admin/notifications",methods=["GET","POST"])
@admin_required
def admin():
    if request.method=="POST":
        from chat_auth import csrf_valid
        if not csrf_valid():abort(403)
        title=request.form.get("title","").strip()
        body=request.form.get("body","").strip()
        kind=request.form.get("kind","system")
        target=request.form.get("target","/")
        recipient=request.form.get("recipient","all")
        event=request.form.get("event","")
        if not (1<=len(title)<=160 and 1<=len(body)<=1000 and kind in ("system","personal") and target in TARGETS and re.fullmatch(r"[0-9a-f]{32}",event)):
            abort(400)
        if recipient!="all" and not recipient.isdecimal():abort(400)
        # Broadcast is transactional, no network calls in the request.
        with store.transaction() as cur:
            sql="SELECT id FROM chat_users WHERE is_active=1 AND role<>'embedded'"
            args=()
            if recipient!="all":sql+=" AND id=%s";args=(int(recipient),)
            cur.execute(sql,args)
            recipients=cur.fetchall()
            n=sum(insert_notice(cur,r["id"],kind,title,body,target,"admin:"+event) for r in recipients)
        flash(f"Oznámení vloženo pro {n} účtů. Push doručuje plánovaná úloha.","success")
        return redirect("/admin/notifications")
    users=store.fetchall("SELECT id,display_name,email FROM chat_users WHERE role<>'embedded' AND is_active=1 ORDER BY display_name,id")
    stats=store.fetchall("SELECT state,COUNT(*) AS n FROM chat_push_queue GROUP BY state")
    return render_template("admin_notifications.html",users=users,stats=stats,event=secrets.token_hex(16),push_ready=bool(push_config()))

@bp.cli.command("generate-key")
@click.argument("path",type=click.Path(path_type=Path))
def generate_key(path):
    """Write a stable VAPID key to a new private file, never print the secret."""
    p=path.expanduser().resolve()
    root=Path(__file__).resolve().parent
    if p.is_relative_to(root):raise click.ClickException("Key must be outside application directory")
    key=ec.generate_private_key(ec.SECP256R1())
    data=key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption())
    fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"wb") as stream:stream.write(data)
    click.echo("Private VAPID key created; keep it unchanged.")

def deliver_one(sub,config):
    from pywebpush import webpush,WebPushException
    import requests
    class NoRedirectSession(requests.Session):
        def post(self,*args,**kwargs):
            kwargs["allow_redirects"]=False
            return super().post(*args,**kwargs)
    try:
        sub=validate_subscription(sub)
        # No personal text on a lock screen. Authenticated inbox has full content.
        with NoRedirectSession() as transport:
            transport.trust_env=False
            response=webpush(subscription_info=sub,data=json.dumps({"title":"Fresh Chat","body":"Máš nové oznámení.","url":"/account/notifications"}),vapid_private_key=config[0],vapid_claims={"sub":config[1]},ttl=86400,timeout=8,requests_session=transport)
        return "sent" if 200<=response.status_code<300 else "failed"
    except WebPushException as exc:
        if exc.response is not None and exc.response.status_code in (404,410):return "expired"
        return "failed"
    except Exception:return "failed"

@bp.cli.command("deliver")
@click.option("--limit",default=20,type=click.IntRange(1,100))
def deliver(limit):
    """Bounded cron worker; claim atomically before network, no automatic duplicate sends."""
    config=push_config()
    if not config:raise click.ClickException("Web Push is not configured")
    count=0
    for _ in range(limit):
        with store.transaction() as cur:
            cur.execute("""SELECT q.id,q.subscription_id,s.subscription_json
                           FROM chat_push_queue q JOIN chat_push_subscriptions s ON s.id=q.subscription_id
                           JOIN chat_users u ON u.id=s.user_id AND u.is_active=1
                           JOIN chat_browser_sessions b ON b.token_hash=s.session_hash AND b.expires_at>UTC_TIMESTAMP()
                           WHERE q.state='queued' ORDER BY q.id LIMIT 1 FOR UPDATE""")
            row=cur.fetchone()
            if not row:break
            cur.execute("UPDATE chat_push_queue SET state='sending' WHERE id=%s",(row["id"],))
        try:state=deliver_one(json.loads(row["subscription_json"]),config)
        except Exception:state="failed"
        with store.transaction() as cur:
            if state=="expired":cur.execute("DELETE FROM chat_push_subscriptions WHERE id=%s",(row["subscription_id"],))
            else:cur.execute("UPDATE chat_push_queue SET state=%s WHERE id=%s",(state,row["id"]))
        count+=1
    # Retain short operational history, not article data.
    with store.transaction() as cur:
        cur.execute("DELETE FROM chat_push_queue WHERE created_at<DATE_SUB(UTC_TIMESTAMP(),INTERVAL 30 DAY) LIMIT 500")
    click.echo(f"Processed: {count}")

@bp.cli.command("news-digest")
@click.option("--limit",default=50,type=click.IntRange(1,200))
def news_digest(limit):
    """One opted-in generic daily notice only when at least one selected feed is fresh."""
    import chat_news as news
    today=datetime.now(ZoneInfo("Europe/Prague")).date()
    rows=store.fetchall("""SELECT p.user_id FROM chat_notice_preferences p JOIN chat_users u ON u.id=p.user_id
                            WHERE p.news_enabled=1 AND u.is_active=1 AND u.role<>'embedded'
                            AND (p.last_news_date IS NULL OR p.last_news_date<%s) ORDER BY p.user_id LIMIT %s""",(today,limit))
    all_sources=news.sources()
    n=0
    checked={}
    for r in rows:
        uid=r["user_id"]
        chosen=news.select_sources(all_sources,news.preferences(uid),"Pro mě",set())
        addresses=list(dict.fromkeys(x["feed_url"] for x in chosen))
        fresh=any(checked.get(a) is True for a in addresses)
        pending=[a for a in addresses if a not in checked]
        while pending and not fresh and len(checked)<60:
            chunk=pending[:min(6,60-len(checked))]
            pending=pending[len(chunk):]
            loaded=news.feed_batch(chunk)
            for address in chunk:
                items,ok=loaded.get(address,([],False))
                checked[address]=None if not ok else False
                if ok:
                    for item in items:
                        try:
                            if datetime.fromisoformat(item["date"]).astimezone(ZoneInfo("Europe/Prague")).date()==today:
                                checked[address]=True;fresh=True;break
                        except (ValueError,TypeError):pass
        # A partial network failure or the run's source cap is not a negative result.
        if not fresh and any(checked.get(a) is None for a in addresses):continue
        with store.transaction() as cur:
            cur.execute("UPDATE chat_notice_preferences SET last_news_date=%s WHERE user_id=%s AND news_enabled=1 AND (last_news_date IS NULL OR last_news_date<%s)",(today,uid,today))
            if cur.rowcount and fresh:
                n+=insert_notice(cur,uid,"news","Nové zprávy pro tebe","Ve vybraných zdrojích jsou dnes nové zprávy.","/news","news:"+str(today))
    click.echo(f"News notices: {n}")
