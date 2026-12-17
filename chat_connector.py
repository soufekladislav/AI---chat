"""Fresh Chat host connector. Pair once, automatically provision technical
actor IDs, charge the registered application connector; host ACL is authoritative."""
from __future__ import annotations
import hashlib
import base64
from cryptography.fernet import Fernet, InvalidToken
from pymysql.err import ProgrammingError, MySQLError
import hmac
import json
import os
import re
import secrets
from functools import wraps
from urllib.parse import urlsplit
import httpx
from flask import g, jsonify, request, render_template, current_app, abort, redirect
import chat_store as store
import chat_tools
import personality as personas
from chat_auth import csrf_valid, admin_required

APP_RE=re.compile(r"^[a-z][a-z0-9_-]{1,31}$")
NONCE_RE=re.compile(r"^[a-zA-Z0-9_-]{24,128}$")
TOKEN_RE=re.compile(r"^[a-zA-Z0-9_-]{40,128}$")

class ConnectorError(Exception):
    def __init__(self,status,message):
        super().__init__(message)
        self.status=status

def fail(status,message):
    raise ConnectorError(status,message)

def valid_origin(origin):
    try:
        parsed=urlsplit(origin)
        return bool(parsed.scheme=='https' and parsed.hostname and not parsed.username and not parsed.password
            and not parsed.path and not parsed.query and not parsed.fragment and origin==f'https://{parsed.netloc}')
    except (ValueError,TypeError,AttributeError): return False

def cipher():
    # Separate optional encryption key; stable across restarts. Session secret
    # fallback has domain separation. Rotating it requires re-pairing hosts.
    secret=os.getenv('CHAT_HOST_ENCRYPTION_SECRET','') or current_app.secret_key
    if not isinstance(secret,str) or len(secret)<32: raise RuntimeError('Missing host encryption key')
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(('fresh-host-v1:'+secret).encode()).digest()))

def legacy_hosts():
    try:
        hosts=json.loads(os.getenv('FRESH_CHAT_HOSTS_JSON','{}'))
        return hosts if isinstance(hosts,dict) else {}
    except (ValueError,TypeError): return {}

def host_row(app_code):
    try:
        return store.fetchone('SELECT * FROM chat_embed_hosts WHERE app_code=%s',(app_code,))
    except ProgrammingError as exc:
        if exc.args[0]==1146:return None # upgrade not yet applied
        raise

def registered(app_code):
    if not isinstance(app_code,str) or not APP_RE.fullmatch(app_code): return None
    try:
        row=host_row(app_code)
        if row is not None:
            # A disabled DB entry deliberately overrides legacy env config.
            if not row['enabled'] or not row['secret_cipher']:return None
            return {'origin':row['origin'],'name':row['name'],'secret':cipher().decrypt(row['secret_cipher'].encode()).decode(),
                    'engine_key':cipher().decrypt(row['engine_key_cipher'].encode()).decode() if row.get('engine_key_cipher') else None}
        host=legacy_hosts().get(app_code)
        if not isinstance(host,dict): return None
        origin=host.get('origin','')
        parsed=urlsplit(origin)
        if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment or origin!=f'https://{parsed.netloc}': return None
        if not isinstance(host.get('secret'),str) or len(host['secret'])<32: return None
        if not isinstance(host.get('name'),str) or not 2<=len(host['name'])<=36: return None
        return host
    except (ValueError,TypeError,AttributeError,InvalidToken): return None

def digest(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()

def bearer():
    h=request.headers.get('Authorization','')
    return h[7:] if h.startswith('Bearer ') else ''

def ref(value,required=False):
    if value is None and not required: return None
    if not isinstance(value,str) or not 1<=len(value)<=190 or any(ord(c)<32 for c in value): fail(400,'Neplatná reference kontextu.')
    return value

def clean_context(data):
    if not isinstance(data,dict): fail(400,'Neplatný kontext.')
    nonce=data.get('nonce','')
    mode=data.get('mode','embedded')
    if not isinstance(nonce,str) or not NONCE_RE.fullmatch(nonce) or mode not in ('embedded','drawer'): fail(400,'Neplatná embed relace.')
    return {'external_user_id':ref(data.get('external_user_id'),True),
            'host_session_ref':ref(data.get('host_session_ref'),True),
            'organization_id':ref(data.get('organization_id')),
            'project_id':ref(data.get('project_id')),
            'module':ref(data.get('module')),
            'resource_id':ref(data.get('resource_id')),
            'nonce':nonce,'mode':mode}

def authorize_host(app_code,host,ctx):
    """Fixed HTTPS endpoint, no redirects; host must recheck local ACL on every request.
    Data is only an explicitly scope-wide read snapshot. No tool execution in v1 foundation."""
    body={k:ctx.get(k) for k in ('external_user_id','host_session_ref','organization_id','project_id','module','resource_id')}
    body['app_code']=app_code
    try:
        with httpx.Client(timeout=httpx.Timeout(8.0,connect=3.0),follow_redirects=False) as client:
            with client.stream('POST',host['origin']+'/v1/chat/context',json=body,headers={'Authorization':'Bearer '+host['secret'],'Accept':'application/json'}) as response:
                if response.status_code in (401,403,404): fail(403,'Přístup k pracovnímu kontextu byl odepřen.')
                if response.status_code!=200: fail(503,'Pracovní kontext není dostupný.')
                chunks=bytearray()
                for chunk in response.iter_bytes():
                    chunks.extend(chunk)
                    if len(chunks)>24000: fail(503,'Pracovní kontext překročil limit.')
                result=json.loads(chunks)
    except ConnectorError: raise
    except Exception: fail(503,'Pracovní kontext není dostupný.')
    if not isinstance(result,dict) or result.get('allowed') is not True: fail(403,'Přístup k pracovnímu kontextu byl odepřen.')
    # The host confirms the currently verified application connector on every
    # context check; changing the Ema key forces re-pairing, not stale billing.
    if host.get('engine_key') and result.get('billing_key_hash')!=digest(host['engine_key']):
        fail(403,'Provozní API klíč aplikace se změnil nebo není ověřený.')
    revision=result.get('authorization_revision')
    if not isinstance(revision,str) or not 1<=len(revision)<=128: fail(503,'Aplikace neposkytla revizi oprávnění.')
    # Never trust a browser-supplied label or raw resource body. Snapshot must be
    # authorized for every member of this exact user/organization/project scope.
    snapshot=result.get('scope_snapshot',{})
    if not isinstance(snapshot,dict) or len(json.dumps(snapshot,ensure_ascii=False).encode())>16000: fail(503,'Pracovní data překročila limit.')
    if snapshot and result.get('snapshot_scope_wide') is not True: fail(503,'Aplikace nepotvrdila rozsah pracovních dat.')
    labels={k:str(result.get(k) or '')[:120] for k in ('organization_label','project_label','module_label')}
    return revision,labels,snapshot

def scope_key(app_code,ctx,revision):
    return digest(json.dumps([app_code,ctx['external_user_id'],ctx.get('organization_id'),ctx.get('project_id'),revision],ensure_ascii=False,separators=(',',':')))

def worker_persona(host):
    return personas.validate({'preset':'custom','assistant_name':host['name'],'avatar_key':'partak',
       'tone':str(host.get('tone') or 'Komunikuj věcně a pomáhej s pracovními daty své aplikace.')[:800],
       'greeting':str(host.get('greeting') or 'S čím ti dnes mohu pomoci?')[:160]})

def identity(app_code,external_id):
    return store.fetchone("""SELECT u.* FROM chat_embed_identities b JOIN chat_users u ON u.id=b.chat_user_id
                              WHERE b.app_code=%s AND b.external_user_id=%s AND u.is_active=1""",(app_code,external_id))

def provision_identity(app_code,external_id):
    """Call only after the registered host has verified the local user's session.
    Serialize on the host row; preserve any existing pilot mapping/history.
    Technical actors have no standalone credentials or central customer ID.
    """
    with store.transaction() as cur:
        cur.execute("SELECT app_code FROM chat_embed_hosts WHERE app_code=%s AND enabled=1 AND engine_key_cipher IS NOT NULL FOR UPDATE",(app_code,))
        if not cur.fetchone():fail(403,'Aplikaci je nutné spárovat s provozním API klíčem.')
        cur.execute("""SELECT u.* FROM chat_embed_identities b JOIN chat_users u ON u.id=b.chat_user_id
            WHERE b.app_code=%s AND b.external_user_id=%s FOR UPDATE""",(app_code,external_id))
        old=cur.fetchone()
        if old:
            if not old['is_active']:fail(403,'Účet je deaktivován.')
            return old
        # .invalid is a reserved domain, never a real customer email.
        alias='host-'+digest(app_code+'\x00'+external_id)+'@embed.invalid'
        cur.execute("""INSERT INTO chat_users(fresh_user_id,email,display_name,role,is_active,privacy_ack_at)
            VALUES(NULL,%s,%s,'embedded',1,UTC_TIMESTAMP())""",(alias,''))
        uid=cur.lastrowid
        cur.execute("INSERT INTO chat_embed_identities(app_code,external_user_id,chat_user_id) VALUES(%s,%s,%s)",(app_code,external_id,uid))
        cur.execute("SELECT * FROM chat_users WHERE id=%s",(uid,))
        return cur.fetchone()


def verify_engine_connector(key,code):
    import app as chat
    if not isinstance(key,str) or not 20<=len(key)<=512 or any(c.isspace() for c in key) or hmac.compare_digest(key,chat.ENGINE_API_KEY):
        fail(403,'Chybí samostatný provozní API klíč aplikace.')
    try:
        with httpx.Client(timeout=12,follow_redirects=False,trust_env=False) as client:
            response=client.post(chat.ENGINE_URL+'/v1/internal/hosted-chat/verify',
                headers={'Authorization':'Bearer '+key,'X-Fresh-Chat-Service':chat.ENGINE_API_KEY},
                json={'app_code':code,'external_user_id':'pairing'})
        if response.status_code!=200 or response.json().get('ok') is not True:
            fail(402 if response.status_code==402 else 403,'Provozní API klíč aplikace není ověřený nebo nemá kredity.')
    except ConnectorError:raise
    except Exception:fail(503,'AI Engine není dostupný pro ověření konektoru.')


def create_grant(app_code,ctx,uid):
    raw=secrets.token_urlsafe(48)
    with store.transaction() as cur:
        cur.execute('DELETE FROM chat_embed_sessions WHERE expires_at<UTC_TIMESTAMP()')
        cur.execute("""INSERT INTO chat_embed_sessions (token_hash,chat_user_id,app_code,context_json,phase,expires_at)
                       VALUES (%s,%s,%s,%s,'bootstrap',UTC_TIMESTAMP()+INTERVAL 60 SECOND)""",
                    (digest(raw),uid,app_code,json.dumps(ctx,ensure_ascii=False)))
    return raw

def session_row(raw,phase):
    if not TOKEN_RE.fullmatch(raw): fail(401,'Neplatná embed relace.')
    row=store.fetchone("""SELECT * FROM chat_embed_sessions WHERE token_hash=%s AND phase=%s AND expires_at>UTC_TIMESTAMP()""",(digest(raw),phase))
    if not row: fail(401,'Embed relace vypršela.')
    return row

def verify_row(row):
    app_code=row['app_code']
    host=registered(app_code)
    if not host: fail(403,'Aplikace není povolena.')
    ctx=json.loads(row['context_json'])
    if ctx.get('host_origin')!=host['origin']: fail(403,'Registrace aplikace se změnila.')
    if not host.get('engine_key') or ctx.get('billing_key_hash')!=digest(host['engine_key']):
        fail(403,'Provozní konektor se změnil. Otevři chat znovu po spárování.')
    user=identity(app_code,ctx['external_user_id'])
    if not user or int(user['id'])!=int(row['chat_user_id']): fail(403,'Identita již není propojena.')
    revision,labels,snapshot=authorize_host(app_code,host,ctx)
    if revision!=ctx['authorization_revision']: fail(403,'Oprávnění se změnila. Otevři chat znovu.')
    return host,ctx,user,labels,snapshot

def exchange(raw,nonce,app_code):
    row=session_row(raw,'bootstrap')
    if row['app_code']!=app_code: fail(403,'Grant patří jiné aplikaci.')
    host,ctx,user,labels,snapshot=verify_row(row)
    if not isinstance(nonce,str) or not hmac.compare_digest(nonce,ctx['nonce']): fail(403,'Neplatná výzva embed relace.')
    new=secrets.token_urlsafe(48)
    with store.transaction() as cur:
        cur.execute("""UPDATE chat_embed_sessions SET token_hash=%s,phase='session',expires_at=UTC_TIMESTAMP()+INTERVAL 15 MINUTE
                       WHERE token_hash=%s AND phase='bootstrap' AND expires_at>UTC_TIMESTAMP()""",(digest(new),digest(raw)))
        if cur.rowcount!=1: fail(401,'Grant již byl použit.')
    return new,host,ctx,user,labels,row['app_code']

def authenticate():
    row=session_row(bearer(),'session')
    host,ctx,user,labels,snapshot=verify_row(row)
    g.user=user
    g.chat_scope=scope_key(row['app_code'],ctx,ctx['authorization_revision'])
    g.chat_context={'app_code':row['app_code'],'external_user_id':ctx['external_user_id'],'host_origin':host['origin'],'organization_id':ctx.get('organization_id'),'project_id':ctx.get('project_id'),
        'module':ctx.get('module'),'resource_id':ctx.get('resource_id'),**labels,'scope_snapshot':snapshot}
    g.chat_context=chat_tools.apply_policy(g.chat_context)
    if row['app_code'] in ('karel','karel-stage') and snapshot.get('issue_commands') == 'v1':
        g.karel_connection = (host, ctx)
    g.host_engine_key=host['engine_key']
    g.chat_persona=worker_persona(host)
    g.chat_instruction=str(host.get('instruction') or '')[:1200]

def access(write=False):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args,**kwargs):
            try:
                if request.path.startswith('/api/embed/'):
                    # Do not use ambient cookies or standalone identity for embed APIs.
                    authenticate()
                else:
                    if not g.user: fail(401,'Přihlas se prosím znovu.')
                    if write and not csrf_valid(): fail(403,'Stránka vypršela. Obnov ji.')
                    g.chat_scope=''
                    g.chat_context=None
                return fn(*args,**kwargs)
            except ConnectorError as exc:
                return jsonify(ok=False,error=str(exc)),exc.status
        return wrapper
    return decorator

def admin_apps_data():
    # PyMySQL can return an empty tuple, including with DictCursor.
    # Always make a mutable list before appending legacy registrations.
    rows=list(store.fetchall('SELECT app_code,origin,name,enabled,connected_at,(engine_key_cipher IS NOT NULL AND secret_cipher IS NOT NULL) AS billing_ready FROM chat_embed_hosts ORDER BY app_code') or ())
    seen={r['app_code'] for r in rows}
    for code,host in legacy_hosts().items():
        if code not in seen and isinstance(host,dict) and APP_RE.fullmatch(code):
            rows.append(dict(app_code=code,origin=host.get('origin',''),name=host.get('name',code),enabled=bool(registered(code)),legacy=True))
    return dict(hosts=rows,**chat_tools.catalog_rows())


def register_routes(app):
    @app.get('/admin/apps')
    @admin_required
    def connected_apps():
        if request.args.get('tab')=='advisor':return redirect('/admin/advisors#tools',code=302)
        if request.args.get('tab')=='tools':return redirect('/admin/apps#tools',code=302)
        try:
            return render_template('admin_apps.html',**admin_apps_data())
        except MySQLError as exc:
            code=exc.args[0] if exc.args and isinstance(exc.args[0],int) else 0
            current_app.logger.error("Connected applications database error (code %s)",code)
            migration_missing=code in (1054,1146)
            return render_template('admin_apps.html',registry_error='schema' if migration_missing else 'database'),503

    @app.post('/admin/apps/tools')
    @admin_required
    def tool_setting():
        if not csrf_valid():abort(403)
        scope=request.form.get('scope','')
        code=request.form.get('tool_code','')
        value=request.form.get('enabled')
        if value not in ('0','1') or not chat_tools.controllable(scope,code):abort(400)
        chat_tools.change(scope,code,value=='1')
        return redirect(('/admin/advisors' if scope=='advisor' else '/admin/apps')+'#tools',code=303)

    @app.post('/admin/apps/pair')
    @admin_required
    def app_pair_form():
        if not csrf_valid():abort(403)
        code=request.form.get('app_code','').strip().lower()
        origin=request.form.get('origin','').strip()
        name=request.form.get('name','').strip()
        # First-party workers only for this pilot. Do not allow arbitrary
        # server-side HTTP targets or private network endpoints.
        if not APP_RE.fullmatch(code) or not valid_origin(origin) or not 2<=len(name)<=36:
            return 'Neplatný kód, HTTPS origin nebo název.',400
        parsed=urlsplit(origin)
        if parsed.port not in (None,443) or not parsed.hostname.endswith('.freshcrackers.cz'):
            return 'Pilot podporuje pouze vlastní Fresh aplikace.',400
        raw=secrets.token_urlsafe(32)
        with store.transaction() as cur:
            cur.execute("""INSERT INTO chat_embed_hosts(app_code,origin,name,enabled,pair_hash,pair_expires)
                VALUES(%s,%s,%s,0,%s,UTC_TIMESTAMP()+INTERVAL 30 MINUTE)
                ON DUPLICATE KEY UPDATE origin=VALUES(origin),name=VALUES(name),enabled=0,
                secret_cipher=NULL,engine_key_cipher=NULL,pair_hash=VALUES(pair_hash),pair_expires=VALUES(pair_expires)""",(code,origin,name,digest(raw)))
        return render_template('admin_apps.html',pair=dict(app_code=code,origin=origin,code=raw))

    @app.post('/v1/embed/pair')
    def pair_host():
        data=request.get_json(silent=True) or {}
        if not isinstance(data,dict):return jsonify(ok=False,error='Invalid request'),400
        code=data.get('app_code')
        pair=data.get('pair_code')
        secret=bearer()
        if not isinstance(code,str) or not APP_RE.fullmatch(code) or not isinstance(pair,str) or not TOKEN_RE.fullmatch(pair) or not TOKEN_RE.fullmatch(secret):
            return jsonify(ok=False,error='Invalid pairing'),403
        # Validate the one-time registration before requesting Engine verification.
        row=store.fetchone("SELECT app_code FROM chat_embed_hosts WHERE app_code=%s AND origin=%s AND pair_hash=%s AND pair_expires>UTC_TIMESTAMP() AND enabled=0",(code,data.get('origin'),digest(pair)))
        if not row:return jsonify(ok=False,error='Invalid or expired pairing'),403
        engine_key=request.headers.get('X-Fresh-Engine-Key','')
        try:verify_engine_connector(engine_key,code)
        except ConnectorError as exc:return jsonify(ok=False,error=str(exc)),exc.status
        encrypted=cipher().encrypt(secret.encode()).decode()
        engine_cipher=cipher().encrypt(engine_key.encode()).decode()
        with store.transaction() as cur:
            cur.execute("""UPDATE chat_embed_hosts SET secret_cipher=%s,engine_key_cipher=%s,enabled=1,connected_at=UTC_TIMESTAMP(),
                pair_hash=NULL,pair_expires=NULL WHERE app_code=%s AND origin=%s AND pair_hash=%s
                AND pair_expires>UTC_TIMESTAMP() AND enabled=0""",(encrypted,engine_cipher,code,data.get('origin'),digest(pair)))
            if cur.rowcount!=1:return jsonify(ok=False,error='Invalid or expired pairing'),403
        return jsonify(ok=True,app_code=code)

    @app.post('/admin/apps/disable')
    @admin_required
    def disable_host():
        if not csrf_valid():abort(403)
        code=request.form.get('app_code','')
        host=registered(code)
        if not host:abort(404)
        with store.transaction() as cur:
            cur.execute("""INSERT INTO chat_embed_hosts(app_code,origin,name,enabled) VALUES(%s,%s,%s,0)
                ON DUPLICATE KEY UPDATE enabled=0,pair_hash=NULL,pair_expires=NULL""",
                (code,host['origin'],host['name']))
            cur.execute('DELETE FROM chat_embed_sessions WHERE app_code=%s',(code,))
        return redirect('/admin/apps',code=303)

    @app.post('/admin/apps/enable')
    @admin_required
    def enable_host():
        if not csrf_valid():abort(403)
        code=request.form.get('app_code','')
        row=host_row(code) if APP_RE.fullmatch(code) else None
        if not row or not row.get('secret_cipher') or not row.get('engine_key_cipher'):abort(409)
        try:
            secret=cipher().decrypt(row['secret_cipher'].encode()).decode()
            key=cipher().decrypt(row['engine_key_cipher'].encode()).decode()
            if not TOKEN_RE.fullmatch(secret):abort(409)
            verify_engine_connector(key,code)
        except (InvalidToken,ConnectorError,ValueError):
            return "Původní připojení nelze obnovit. Ověř klíč nebo proveď nové párování.",409
        with store.transaction() as cur:
            cur.execute("""UPDATE chat_embed_hosts SET enabled=1 WHERE app_code=%s AND enabled=0
                AND secret_cipher=%s AND engine_key_cipher=%s""",(code,row['secret_cipher'],row['engine_key_cipher']))
            if cur.rowcount!=1:abort(409)
        return redirect('/admin/apps',code=303)

    @app.post('/v1/embed/sessions')
    def bootstrap():
        try:
            data=request.get_json(silent=True) or {}
            if not isinstance(data,dict): fail(400,'Neplatný požadavek.')
            app_code=data.get('app_code')
            host=registered(app_code)
            if not host or not hmac.compare_digest(bearer(),host['secret']): fail(401,'Aplikace není autorizována.')
            if data.get('origin')!=host['origin']: fail(403,'Nepovolený origin.')
            ctx=clean_context(data)
            if not host.get('engine_key'):fail(403,'Aplikaci je nutné spárovat s provozním API klíčem.')
            revision,_,_=authorize_host(app_code,host,ctx)
            user=provision_identity(app_code,ctx['external_user_id'])
            ctx['billing_key_hash']=digest(host['engine_key'])
            ctx['authorization_revision']=revision
            ctx['host_origin']=host['origin']
            return jsonify(ok=True,grant=create_grant(app_code,ctx,user['id']),expires_in=60),201
        except ConnectorError as exc: return jsonify(ok=False,error=str(exc)),exc.status
    @app.get('/embed')
    def embed():
        app_code=request.args.get('app','')
        host=registered(app_code)
        if not host: return 'Aplikace není povolena.',403
        g.embed_frame_origin=host['origin']
        return render_template('embed.html',app_code=app_code,origin=host['origin'],version=current_app.config['CHAT_VERSION'])
    @app.post('/api/embed/exchange')
    def embed_exchange():
        try:
            data=request.get_json(silent=True) or {}
            if not isinstance(data,dict): fail(400,'Neplatný požadavek.')
            grant=data.get('grant')
            if not isinstance(grant,str): fail(400,'Chybí grant.')
            raw,host,ctx,user,labels,app_code=exchange(grant,data.get('nonce'),data.get('app_code'))
            return jsonify(ok=True,accessToken=raw,expiresIn=900,mode=ctx['mode'],persona=worker_persona(host),
                           displayName=user.get('display_name') or '',draftNamespace=str(user['id'])+':'+scope_key(app_code,ctx,ctx['authorization_revision']),
                           context=labels,version=current_app.config['CHAT_VERSION'],csrf='',showModelMeta=False)
        except ConnectorError as exc: return jsonify(ok=False,error=str(exc)),exc.status

    @app.get('/api/embed/context')
    @access()
    def embed_context():
        return jsonify(ok=True,context={k:g.chat_context[k] for k in ('organization_label','project_label','module_label')})


def karel_work(request_id, conversation_id, *, message=None, token=None, previous=''):
    """Only trusted host sessions can propose or redeem a Karel action."""
    connection = getattr(g, 'karel_connection', None)
    if not connection:
        return None
    host, ctx = connection
    payload = {key: ctx.get(key) for key in ('external_user_id','host_session_ref',
               'organization_id','project_id','module','resource_id')}
    payload.update(app_code=g.chat_context['app_code'], request_id=request_id,
                   conversation_id=conversation_id)
    if token is not None:
        payload['approval_token'] = token
    else:
        payload['message'] = message
        payload['previous'] = previous[:3500]
    try:
        with httpx.Client(timeout=httpx.Timeout(55, connect=5), follow_redirects=False) as client:
            response = client.post(host['origin']+'/v1/chat/work', json=payload,
                headers={'Authorization':'Bearer '+host['secret']})
        response.raise_for_status()
        data = response.json()
        if data.get('handled') is False and token is None:
            return None
        if isinstance(data.get('output'), str) and data['output']:
            return data
    except Exception:
        pass
    return {'output': 'Karel nepotvrdil výsledek. Před opakováním zkontroluj GitHub.'}
