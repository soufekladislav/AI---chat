"""Browser authentication and customer/admin pages for Fresh AI Chat.

Local tester credentials are independent. Legacy Fresh Crackers accounts retain
their existing central authentication; no central password is copied.
"""
from __future__ import annotations
import hmac
import hashlib
import re
import os
import secrets
import uuid
from datetime import datetime, timezone
from functools import wraps
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode

import httpx
import click
from werkzeug.security import generate_password_hash, check_password_hash
from flask import (Blueprint, abort, current_app, flash, g, jsonify, redirect,
                   render_template, request, session, url_for)
import chat_store as store
import karel_feedback

bp=Blueprint('account',__name__)
FRESH_URL=os.getenv('FRESH_ACCOUNT_URL','https://www.freshcrackers.cz').rstrip('/')
APP_ID=os.getenv('FRESH_ACCOUNT_APP_ID','chat').strip()
APP_SECRET=os.getenv('FRESH_ACCOUNT_SECRET','').strip()
WP_API=f'{FRESH_URL}/wp-json/fresh-account/v1'
PUBLIC_ORIGIN=os.getenv('CHAT_PUBLIC_ORIGIN','https://chat.freshcrackers.cz').rstrip('/')
PRIVACY_URL='https://www.freshcrackers.cz/ochrana-osobnich-udaju/'
WP_ACCOUNT_URL='https://www.freshcrackers.cz/muj-ucet/'


def unified_account_enabled():
    return os.getenv('FRESH_CHAT_UNIFIED_ACCOUNTS','false').strip().lower() in ('1','true','yes','on')


def welcome_enabled():
    return unified_account_enabled() and os.getenv('FRESH_CHAT_WELCOME_ENABLED','false').strip().lower() in ('1','true','yes','on')


def welcome_payload(user):
    # Only the existing server-side user record may assert a creation date.
    payload={}
    if not welcome_enabled():return payload
    dt=user.get('created_at')
    if not isinstance(dt,datetime):return payload
    payload['chat_created_at']=dt.replace(tzinfo=timezone.utc).isoformat() if dt.tzinfo is None else dt.astimezone(timezone.utc).isoformat()
    return payload


def engine_bootstrap(user):
    """No passwords or email-based account merging. Engine verifies central ID."""
    if not user.get('fresh_user_id'):
        return 'needs_verification'
    root=os.getenv('FRESH_ENGINE_URL','https://aiengine.freshcrackers.cz').rstrip('/')
    key=os.getenv('FRESH_ENGINE_API_KEY','').strip()
    if not root.startswith('https://') or not key:
        return 'unavailable'
    identity={'chat_user_id':int(user['id']),'fresh_user_id':int(user['fresh_user_id']),'account_kind':'central'}
    try:
        with httpx.Client(timeout=12.0,follow_redirects=False) as client:
            response=client.post(root+'/v1/internal/chat/account/bootstrap',
                json={'chat_identity':identity,**welcome_payload(user)},headers={'Authorization':'Bearer '+key})
        if response.status_code==409:
            return 'conflict'
        if response.status_code==403:
            return 'needs_verification'
        if response.status_code==200 and response.json().get('ok') is True:
            return 'linked'
    except Exception:
        pass
    return 'unavailable'


def provision_after_login(uid, fresh_id):
    if not unified_account_enabled():
        return
    user={'id':uid,'fresh_user_id':fresh_id}
    if welcome_enabled():
        saved=store.user_by_id(uid)
        if saved and saved.get('fresh_user_id')==fresh_id:user=saved
    state=engine_bootstrap(user)
    if state!='linked':
        flash('Kreditový účet zatím není dostupný. Stav můžeš zkontrolovat v profilu.', 'warning')


@bp.cli.command('migrate-engine-accounts')
@click.option('--apply',is_flag=True,help='Actually provision already verified central accounts.')
def migrate_engine_accounts(apply):
    """Idempotent migration, read-only by default; no emails/passwords in output."""
    rows=store.fetchall("SELECT id,fresh_user_id,created_at FROM chat_users WHERE is_active=1 AND role<>'embedded' ORDER BY id")
    counts={'eligible':0,'needs_verification':0,'linked':0,'conflict':0,'unavailable':0}
    for user in rows:
        if not user.get('fresh_user_id'):
            counts['needs_verification']+=1
            if apply: click.echo(f"Chat ID {user['id']}: needs_verification")
            continue
        counts['eligible']+=1
        if apply:
            state=engine_bootstrap(user)
            counts[state]+=1
            if state!='linked':click.echo(f"Chat ID {user['id']}: {state}")
    click.echo(('APPLY ' if apply else 'DRY RUN ')+str(counts))


@bp.cli.command('verify-engine-billing')
def verify_engine_billing():
    """Read-only check of real account billing, including regular users."""
    rows=store.fetchall("SELECT id,fresh_user_id,role FROM chat_users WHERE is_active=1 AND role<>'embedded' ORDER BY id")
    counts={}
    for user in rows:
        role='admin' if user['role']=='admin' else 'user'
        if not user.get('fresh_user_id'):state='needs_verification'
        else:
            credit=credit_summary(user)
            if credit is None:state='billing_ui_disabled'
            elif credit.get('state')!='ready':state=credit.get('state','unavailable')
            elif not credit.get('billing_enabled'):state='billing_disabled'
            else:state='billing_enabled'
        label=role+':'+state
        counts[label]=counts.get(label,0)+1
        if state!='billing_enabled':click.echo(f"Chat ID {user['id']}: {label}")
    click.echo(str(counts))
    if any(not label.endswith(':billing_enabled') for label in counts):
        raise click.ClickException('Některé aktivní účty nemají ověřené účtování.')


def central_configured():
    return bool(APP_SECRET and FRESH_URL.startswith('https://') and PUBLIC_ORIGIN.startswith('https://'))


def central_request(endpoint,data):
    if not central_configured():
        raise RuntimeError('Přihlašování Fresh Crackers zatím není nastavené.')
    try:
        with httpx.Client(timeout=httpx.Timeout(15.0,connect=6.0),follow_redirects=False) as client:
            resp=client.post(f'{WP_API}/{endpoint}',headers={'X-Fresh-App-Id':APP_ID,
                    'X-Fresh-App-Secret':APP_SECRET,'Accept':'application/json'},json=data)
        payload=resp.json() if 'json' in resp.headers.get('content-type','') else {}
        if resp.is_error:
            raise CentralError(str(payload.get('code','unknown')),str(payload.get('message') or 'Přihlášení se nezdařilo.'),resp.status_code)
        if not isinstance(payload,dict): raise RuntimeError('Neplatná odpověď centrálního účtu.')
        return payload
    except httpx.HTTPError:
        raise RuntimeError('Spojení s Fresh Crackers je dočasně nedostupné.') from None


class CentralError(Exception):
    def __init__(self,code,message,status):
        super().__init__(message)
        self.code=code; self.status=status


def token():
    if 'csrf' not in session: session['csrf']=secrets.token_urlsafe(32)
    return session['csrf']


def csrf_valid():
    sent=request.form.get('csrf') or request.headers.get('X-CSRF-Token') or ''
    return bool(sent and hmac.compare_digest(str(sent),str(session.get('csrf',''))))


def csrf_required(fn):
    @wraps(fn)
    def wrapper(*args,**kwargs):
        if not csrf_valid():
            if request.path.startswith('/api/'):
                return jsonify(ok=False,error='Stránka vypršela. Obnov ji a zkus to znovu.'),403
            abort(403)
        return fn(*args,**kwargs)
    return wrapper


@bp.app_context_processor
def helpers():
    return {'csrf_token':token,'privacy_url':PRIVACY_URL,'wp_account_url':WP_ACCOUNT_URL,'unified_accounts':unified_account_enabled(),'welcome_enabled':welcome_enabled()}


@bp.before_app_request
def load_user():
    g.user=None
    # Service bootstrap authenticates only the host bearer, never ambient cookies.
    if request.path=='/v1/embed/sessions':return
    if request.path.startswith('/static/') or request.path in ('/health','/ready','/service-worker.js','/manifest.webmanifest','/app.webmanifest'):
        return
    uid=session.get('chat_user_id')
    if uid:
        try: g.user=store.user_by_id(int(uid))
        except Exception:
            # Temporary DB failures must not destroy a valid login.
            current_app.logger.warning('Could not load Chat account')
            abort(503)
        if not g.user: session.clear()
        elif g.user.get('role')=='embedded':
            g.user=None
            session.clear()
        elif session.get('browser_session'):
            try:
                valid=store.browser_session_valid(int(uid),session['browser_session'])
            except Exception:
                current_app.logger.warning('Could not verify Chat browser session')
                abort(503)
            if not valid:
                g.user=None
                session.clear()
        elif session.permanent:
            # Existing authenticated cookies transition once into revocable sessions.
            # Do not silently extend an old cookie beyond its original 12-hour age.
            serializer=current_app.session_interface.get_signing_serializer(current_app)
            try:
                old=serializer.loads(request.cookies.get(current_app.config['SESSION_COOKIE_NAME'],'') or '',max_age=43200)
            except Exception:
                old={}
            if old.get('chat_user_id')!=uid:
                g.user=None
                session.clear()
            else:
                try:session['browser_session']=store.create_browser_session(int(uid))
                except Exception:abort(503)


def login_required(fn):
    @wraps(fn)
    def wrapper(*args,**kwargs):
        if not g.user:
            if request.path.startswith('/api/'):
                return jsonify(ok=False,error='Přihlas se prosím znovu.'),401
            return redirect(url_for('account.login'))
        return fn(*args,**kwargs)
    return wrapper


def admin_required(fn):
    @wraps(fn)
    @login_required
    def wrapper(*args,**kwargs):
        if g.user['role']!='admin': abort(403)
        return fn(*args,**kwargs)
    return wrapper


def _pending_remote(remote):
    if not isinstance(remote,dict) or not remote.get('verified') or not remote.get('user_id'):
        raise ValueError('Účet Fresh Crackers ještě není ověřený.')
    # Cookie stores only the WP identifier; other profile data are fetched afresh on confirmation.
    session.clear()
    session['pending_fresh_user_id']=int(remote['user_id'])
    token()


def _accept_remote(remote):
    if not remote.get('verified'): raise ValueError('Účet Fresh Crackers není ověřený.')
    old=store.user_by_fresh_id(int(remote['user_id']))
    if old and not old['is_active']:
        raise ValueError('Účet Chatu je deaktivovaný. Kontaktuj podporu.')
    if not old:
        if unified_account_enabled() and store.local_credentials(str(remote.get('email') or '').strip().lower()):
            raise ValueError('Existuje původní testovací účet. Přihlas se do něj původním heslem a v Můj účet jej propoj.')
        _pending_remote(remote)
        return redirect(url_for('account.confirm'))
    store.update_identity(old['id'],remote)
    _start_browser_session(old['id'])
    provision_after_login(old['id'],int(remote['user_id']))
    return redirect('/')


def _start_browser_session(uid):
    session_id=store.create_browser_session(int(uid))
    session.clear()
    session['chat_user_id']=int(uid)
    session['browser_session']=session_id
    session.permanent=True
    token()


def _local_session(uid):
    _start_browser_session(uid)
    return redirect('/')


def _throttle(kind, value, seconds, limit):
    key=hmac.new(current_app.secret_key.encode() if isinstance(current_app.secret_key,str) else current_app.secret_key,
                 (kind+'\0'+value).encode(),hashlib.sha256).hexdigest()
    return store.auth_attempt(key,seconds,limit)


def _email(value):
    email=value.strip().lower()
    return email if len(email)<=254 and re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",email) else ''


def _tester_capacity():
    try:return max(0,min(1000,int(os.getenv('CHAT_TESTER_MAX_ACCOUNTS','25'))))
    except ValueError:return 25


def _check_password(request_data):
    return central_request('auth/password',{'email':request_data.get('email','').strip(),
                                            'password':request_data.get('password','')})


@bp.route('/account/login',methods=['GET','POST'])
def login():
    if g.user: return redirect('/')
    error=None; unverified=False; email=''
    if request.method=='POST':
        if not csrf_valid(): abort(403)
        email=request.form.get('email','').strip().lower()
        try:
            password=request.form.get('password','')
            if not _email(email) or not password or len(password.encode('utf-8'))>1024:
                raise ValueError('E-mail nebo heslo nesouhlasí.')
            if not _throttle('login-ip',request.remote_addr or 'unknown',900,60) or not _throttle('login-email',email,900,10):
                return render_template('login.html',error='Příliš mnoho pokusů. Zkus to později.',unverified=False,email=email),429
            local=store.local_credentials(email)
            if local:
                if local['is_active'] and check_password_hash(local['password_hash'],password):
                    return _local_session(local['id'])
                raise ValueError('E-mail nebo heslo nesouhlasí.')
            remote=_check_password(request.form)
            return _accept_remote(remote)
        except CentralError as exc:
            error='Tento účet ještě není ověřený. Pošli si nový ověřovací e-mail.' if exc.code=='unverified' else 'E-mail nebo heslo nesouhlasí.' if exc.status==401 else str(exc)
            unverified=exc.code=='unverified'
        except (RuntimeError,ValueError) as exc: error=str(exc)
    return render_template('login.html',error=error,unverified=unverified,email=email)


@bp.route('/account/register',methods=['GET','POST'])
def register():
    unified=unified_account_enabled()
    migration=bool(g.user and not g.user.get('fresh_user_id') and unified)
    if g.user and not migration: return redirect('/')
    error=None; email=g.user['email'] if migration else ''
    invite='' if migration else os.getenv('CHAT_TESTER_INVITE_CODE','').strip()
    if request.method=='POST':
        if not csrf_valid(): abort(403)
        email=request.form.get('email','').strip().lower()
        password=request.form.get('password',''); again=request.form.get('password_confirm','')
        if migration and email!=str(g.user['email']).strip().lower(): error='Použij e-mail původního účtu Chatu.'
        elif not _email(email): error='Zadej platný e-mail.'
        elif password!=again: error='Hesla se neshodují.'
        elif len(password)<10 or len(password.encode('utf-8'))>1024: error='Heslo musí obsahovat alespoň 10 znaků, maximálně 1024 bajtů.'
        elif request.form.get('privacy')!='1': error='Potvrď prosím seznámení se zásadami ochrany osobních údajů.'
        else:
            try:
                if not _throttle('register-ip',request.remote_addr or 'unknown',3600,10):
                    return render_template('register.html',error='Příliš mnoho pokusů. Zkus to později.',email=email,invite_required=bool(invite)),429
                if invite and not hmac.compare_digest(invite.encode(),request.form.get('invite','').encode()):
                    raise ValueError('Pozvánkový kód nesouhlasí.')
                if unified:
                    result=central_request('account/register',{'email':email,'password':password,
                        'privacy_ack':True,'return_url':f'{PUBLIC_ORIGIN}/account/login?verified=1'})
                    if result.get('existing_account') and result.get('verified') and result.get('user') and not migration:
                        return _accept_remote(result['user'])
                    return render_template('register.html',error=None,email=email,invite_required=bool(invite),verification_sent=True)
                uid=store.create_local_user(email,generate_password_hash(password,method='scrypt:32768:8:1'),_tester_capacity())
                return _local_session(uid)
            except (CentralError,ValueError,RuntimeError) as exc:error=str(exc)
            except Exception:
                current_app.logger.exception('Registration failed')
                error='Registrace nyní není dostupná. Zkus to později.'
    return render_template('register.html',error=error,email=email,invite_required=bool(invite))


@bp.post('/account/verification/resend')
@csrf_required
def resend():
    email=request.form.get('email','').strip().lower()
    try:
        central_request('account/verification/resend',{'email':email,'return_url':f'{PUBLIC_ORIGIN}/account/login?verified=1'})
    except Exception: current_app.logger.warning('Unable to resend verification for Chat',exc_info=True)
    flash('Pokud účet čeká na ověření, na e-mail jsme poslali nový odkaz.','success')
    return redirect(url_for('account.login'))


@bp.route('/account/forgot',methods=['GET','POST'])
def forgot():
    sent=False
    if request.method=='POST':
        if not csrf_valid(): abort(403)
        try:
            email=_email(request.form.get('email',''))
            if email and _throttle('forgot-ip',request.remote_addr or 'unknown',3600,10) and not store.local_credentials(email):
                central_request('account/password/forgot',{'email':email})
        except Exception: current_app.logger.warning('Could not request password reset',exc_info=True)
        sent=True
    return render_template('forgot.html',sent=sent)


@bp.get('/account/fresh/start')
def sso_start():
    return _sso_redirect()


@bp.post('/account/fresh/link')
@login_required
@csrf_required
def sso_link():
    if not unified_account_enabled() or g.user.get('fresh_user_id'):
        return redirect(url_for('account.profile'))
    return _sso_redirect(local_id=int(g.user['id']))


def _sso_redirect(local_id=None):
    if not central_configured(): return redirect(url_for('account.login'))
    state=secrets.token_urlsafe(32)
    session['sso_state']=state
    session.pop('sso_link_local_id',None)
    if local_id: session['sso_link_local_id']=local_id
    ret=f'{PUBLIC_ORIGIN}/account/fresh/callback'
    qs=urlencode({'fac_sso_start':'1','app_id':APP_ID,'return_url':ret,'state':state})
    return redirect(f'{FRESH_URL}/?{qs}')


@bp.get('/account/fresh/callback')
def sso_callback():
    state=request.args.get('state',''); expected=session.pop('sso_state',None)
    if not expected or not hmac.compare_digest(expected,state) or not request.args.get('code'):
        return render_template('login.html',error='Přihlášení vypršelo. Zkus to znovu.',unverified=False,email=''),400
    local_id=session.pop('sso_link_local_id',None)
    try:
        remote=central_request('auth/exchange',{'code':request.args['code']})
        if local_id is not None:
            if not g.user or int(g.user['id'])!=local_id or g.user.get('fresh_user_id'):
                raise ValueError('Relace původního účtu vypršela.')
            store.link_local_user(local_id,remote)
            provision_after_login(local_id,int(remote['user_id']))
            return redirect(url_for('account.profile'))
        return _accept_remote(remote)
    except (CentralError,RuntimeError,ValueError) as exc:
        return render_template('login.html',error=str(exc),unverified=False,email=''),400


@bp.route('/account/confirm',methods=['GET','POST'])
def confirm():
    uid=session.get('pending_fresh_user_id')
    if not uid: return redirect(url_for('account.login'))
    if request.method=='POST':
        if not csrf_valid(): abort(403)
        if request.form.get('consent')!='1':
            return render_template('confirm.html',error='Potvrď prosím vytvoření účtu Chatu.'),400
        try:
            # WordPress profile endpoint is a GET. Keep the app secret server-side.
            with httpx.Client(timeout=12.0,follow_redirects=False) as client:
                res=client.get(f'{WP_API}/account/profile',params={'user_id':uid},
                    headers={'X-Fresh-App-Id':APP_ID,'X-Fresh-App-Secret':APP_SECRET})
            res.raise_for_status(); remote=res.json()
            if int(remote.get('user_id',0))!=uid or not remote.get('verified'):
                raise ValueError('Centrální účet není ověřený.')
            local_id=store.create_user(remote)
            _start_browser_session(local_id)
            provision_after_login(local_id,int(remote['user_id']))
            return redirect('/account/personality')
        except Exception:
            current_app.logger.exception('Chat account provisioning failed')
            return render_template('confirm.html',error='Účet Chatu nyní nejde vytvořit. Zkus to prosím znovu.'),503
    return render_template('confirm.html',error=None)


@bp.post('/account/logout')
@login_required
@csrf_required
def logout():
    if session.get('browser_session'):
        store.revoke_browser_session(g.user['id'],session['browser_session'])
    session.clear()
    return redirect(url_for('account.login'))


def credit_summary(user, *, admin_view=False):
    """Server-to-server read of the existing Engine account, no AI calls."""
    if not admin_view and os.getenv('FRESH_CHAT_BILLING_UI','false').strip().lower() not in ('1','true','yes','on'):
        return None
    root=os.getenv('FRESH_ENGINE_URL','https://aiengine.freshcrackers.cz').rstrip('/')
    key=os.getenv('FRESH_ENGINE_API_KEY','').strip()
    if not key or not root.startswith('https://'):
        return {'state':'unavailable'}
    fresh_id=user.get('fresh_user_id')
    if not fresh_id:
        return {'state':'unlinked'}
    identity={'chat_user_id':int(user['id']),'fresh_user_id':int(fresh_id),'account_kind':'central'}
    try:
        with httpx.Client(timeout=5.0,follow_redirects=False) as client:
            response=client.post(root+'/v1/internal/chat/billing',
                json={'chat_identity':identity},headers={'Authorization':'Bearer '+key})
        if response.status_code==403:
            return {'state':'unlinked'}
        if response.status_code!=200:
            return {'state':'unavailable'}
        data=response.json()
        if not isinstance(data,dict) or data.get('ok') is not True:
            return {'state':'unavailable'}
        credits=float(data['credits'])
        price=float(data['credit_price_czk'])
        if not __import__('math').isfinite(credits) or not __import__('math').isfinite(price):
            return {'state':'unavailable'}
        return {'state':'ready','credits':credits,'credit_price_czk':price,
                'billing_enabled':data.get('billing_enabled') is True,
                'activity':data.get('activity',[])[:20]}
    except Exception:
        return {'state':'unavailable'}


@bp.get('/api/account/credits')
@login_required
def credits_api():
    result=credit_summary(g.user)
    return jsonify(ok=True,credit=result)


@bp.post('/account/engine/retry')
@login_required
@csrf_required
def engine_retry():
    if not unified_account_enabled():
        return redirect(url_for('account.profile'))
    state=engine_bootstrap(g.user)
    messages={'linked':'Účet AI Engine je propojený.','conflict':'Přihlas se do původního AI Engine účtu a dokonči jeho propojení; poté zkus znovu.',
              'needs_verification':'Nejdříve ověř svůj účet Fresh Crackers.','unavailable':'AI Engine nyní není dostupný. Zkus znovu.'}
    flash(messages[state],'success' if state=='linked' else 'warning')
    return redirect(url_for('account.profile'))


@bp.route('/account/profile',methods=['GET','POST'])
@login_required
def profile():
    error=None
    if request.method=='POST':
        if not csrf_valid(): abort(403)
        name=request.form.get('display_name','').strip()[:160]
        if len(name)<2: error='Vyplň prosím jméno.'
        else:
            # Local display preference only. Central identity/email/password stay in WordPress.
            with store.transaction() as cur:
                cur.execute('UPDATE chat_users SET display_name=%s WHERE id=%s',(name,g.user['id']))
            return redirect(url_for('account.profile'))
    from chat_news import preferences, CATEGORIES, proposed_profile
    try:
        news_preferences=preferences(g.user['id'])
    except (RuntimeError, store.pymysql.MySQLError):
        # A failed News dependency must not disable profile or credit management.
        news_preferences=None
    proposed=proposed_profile(g.user['id'])
    return render_template('profile.html',error=error,credit=credit_summary(g.user),news_preferences=proposed if proposed is not None else news_preferences,news_categories=CATEGORIES,news_proposed=proposed is not None)


@bp.get('/admin')
@admin_required
def admin_index():
    # Aggregate operational counts only; no credentials, message contents or paid Engine calls.
    stats=store.fetchone("""SELECT
        (SELECT COUNT(*) FROM chat_users) AS users_total,
        (SELECT COUNT(*) FROM chat_users WHERE is_active=1) AS users_active,
        (SELECT COUNT(*) FROM chat_conversations) AS conversations_total,
        (SELECT COUNT(*) FROM chat_advisor_sites) AS sites_total,
        (SELECT COUNT(*) FROM chat_advisor_sites WHERE enabled=1 AND secret_hash IS NOT NULL AND engine_hash IS NOT NULL) AS sites_active,
        (SELECT COUNT(*) FROM chat_advisor_runs WHERE created_at>=UTC_DATE()) AS advisor_today,
        (SELECT COUNT(*) FROM chat_advisor_runs WHERE state IN ('pending','unknown')) AS advisor_unconfirmed
    """)
    return render_template('admin_dashboard.html',stats=stats,diagnostic_url='https://aiengine.freshcrackers.cz/admin/diagnostics')


@bp.route('/admin/session-settings',methods=['GET','POST'])
@admin_required
def admin_session_settings():
    if request.method=='POST':
        if not csrf_valid():abort(403)
        try:
            store.set_session_days(int(request.form.get('lifetime_days','')))
        except (ValueError,TypeError):
            return render_template('admin_session_settings.html',days=store.session_days(),error='Vyber platnou délku přihlášení.'),400
        flash('Délka přihlášení byla uložena.','success')
        return redirect(url_for('account.admin_session_settings'))
    return render_template('admin_session_settings.html',days=store.session_days(),error=None)


@bp.post('/api/feedback')
@login_required
@csrf_required
def feedback():
    data=request.get_json(silent=True)
    if not isinstance(data,dict):return jsonify(ok=False,error='Neplatná zpráva.'),400
    category=data.get('category')
    message=data.get('message')
    if category not in ('bug','idea','other') or not isinstance(message,str) or not 5<=len(message.strip())<=3000:
        return jsonify(ok=False,error='Vyber typ a napiš 5 až 3000 znaků.'),400
    try:
        if not _throttle('feedback-user',str(g.user['id']),3600,10):
            return jsonify(ok=False,error='Příliš mnoho zpráv. Zkus to později.'),429
        if karel_feedback.mode()=='freeze':
            return jsonify(ok=False,error='Probíhá přesun zpětné vazby. Text zůstává, zkus odeslat znovu.'),503
        if karel_feedback.mode()=='central':
            try:
                karel_feedback.submit(g.user,category,message,data.get('source_id'))
            except ValueError:
                return jsonify(ok=False,error='Obnov stránku a zkus odeslat znovu.'),400
            except karel_feedback.FeedbackUnavailable:
                return jsonify(ok=False,error='Uložení u Karla nebylo potvrzeno. Zkus odeslat znovu.'),503
            return jsonify(ok=True)
        with store.transaction() as cur:
            cur.execute("INSERT INTO chat_feedback(user_id,category,message) VALUES(%s,%s,%s)",(g.user['id'],category,message.strip()))
        return jsonify(ok=True)
    except Exception:
        current_app.logger.exception('Feedback storage failed')
        return jsonify(ok=False,error='Zpětnou vazbu nyní nelze uložit.'),503


@bp.get('/account/feedback')
@admin_required
def own_feedback():
    return redirect('/admin/feedback',code=303)

@bp.get('/admin/feedback')
@admin_required
def admin_feedback():
    if karel_feedback.mode()=='central':
        try:
            result=karel_feedback.list_page(request.args.get('after_id',0,type=int))
            return render_template('admin_feedback.html',rows=result['records'],central=True,has_more=result['has_more'],next_after_id=result['next_after_id'])
        except (karel_feedback.FeedbackUnavailable,KeyError):
            return render_template('admin_feedback.html',rows=[],central=True,unavailable=True),503
    rows=store.fetchall("""SELECT f.*,u.display_name,u.email FROM chat_feedback f JOIN chat_users u ON u.id=f.user_id
                            ORDER BY (f.status='new') DESC,f.id DESC LIMIT 300""")
    return render_template('admin_feedback.html',rows=rows,frozen=karel_feedback.mode()=='freeze')


@bp.post('/admin/feedback/<int:feedback_id>')
@admin_required
@csrf_required
def feedback_status(feedback_id):
    if karel_feedback.mode()!='legacy':abort(403)
    status=request.form.get('status')
    if status not in ('new','resolved'):abort(400)
    with store.transaction() as cur:
        cur.execute("UPDATE chat_feedback SET status=%s WHERE id=%s",(status,feedback_id))
    return redirect(url_for('account.admin_feedback'))


def engine_usage():
    # Server-only call. Missing endpoint/key must not display false zero costs.
    key=os.getenv('FRESH_ENGINE_API_KEY','').strip()
    root=os.getenv('FRESH_ENGINE_URL','https://aiengine.freshcrackers.cz').rstrip('/')
    if not key or not root.startswith('https://'):return None
    try:
        with httpx.Client(timeout=httpx.Timeout(5.0,connect=2.0),follow_redirects=False) as client:
            response=client.get(root+'/v1/internal/chat/usage',headers={'Authorization':'Bearer '+key})
            response.raise_for_status()
            data=response.json()
        if data.get('ok') is True and data.get('basis')=='completed_jobs_estimated_cost' and isinstance(data.get('accounts'),dict):
            return data['accounts']
    except (httpx.HTTPError,ValueError,TypeError,AttributeError):
        pass
    return None


def admin_credit_summary(user):
    # A deactivated Chat profile does not mean its central wallet was deleted.
    if not user.get('fresh_user_id'):
        return {'state':'unlinked'}
    return credit_summary(user,admin_view=True) or {'state':'unavailable'}


def admin_credit_overview(users):
    """Live reads only for this page; no balance copies, bounded fan-out."""
    if not users:
        return {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        return {str(user['id']):credit for user,credit in
                zip(users,pool.map(admin_credit_summary,users))}


@bp.get('/admin/users')
@admin_required
def admin_users():
    page=max(1,min(100000,request.args.get('page',1,type=int)))
    size=12
    users=store.fetchall('''SELECT u.*, (SELECT COUNT(*) FROM chat_conversations c WHERE c.user_id=u.id) AS conversation_count
                             FROM chat_users u WHERE u.role<>'embedded' ORDER BY created_at DESC, u.id DESC LIMIT %s OFFSET %s''',
                         (size+1,(page-1)*size))
    has_next=len(users)>size
    users=users[:size]
    credits=admin_credit_overview(users)
    response=current_app.make_response(render_template('admin.html',users=users,usage=engine_usage(),credits=credits,page=page,has_next=has_next))
    response.headers['Cache-Control']='private, no-store'
    return response


@bp.route('/admin/users/<int:user_id>',methods=['GET','POST'])
@admin_required
def admin_user(user_id):
    user=store.fetchone("SELECT * FROM chat_users WHERE id=%s AND role<>'embedded'",(user_id,))
    if not user: abort(404)
    error=None
    if request.method=='POST':
        if not csrf_valid(): abort(403)
        action=request.form.get('action','save')
        if action=='delete':
            if int(user_id)==int(g.user['id']): error='Svůj vlastní administrátorský účet zde nelze smazat.'
            elif request.form.get('confirm')!='SMAZAT': error='Pro smazání napiš SMAZAT.'
            else:
                with store.transaction() as cur:
                    cur.execute('DELETE FROM chat_users WHERE id=%s',(user_id,))
                return redirect(url_for('account.admin_users'))
        else:
            role=request.form.get('role','user')
            name=request.form.get('display_name','').strip()[:160]
            active=1 if request.form.get('is_active')=='1' else 0
            if role not in ('admin','user') or not name: error='Zkontroluj jméno a roli.'
            elif user_id==g.user['id'] and (role!='admin' or active==0):
                error='Nemůžeš odebrat svou vlastní administrátorskou roli ani deaktivovat svůj účet.'
            else:
                with store.transaction() as cur:
                    cur.execute('''UPDATE chat_users SET display_name=%s,role=%s,is_active=%s WHERE id=%s''',
                                (name,role,active,user_id))
                    if not active:cur.execute("DELETE FROM chat_browser_sessions WHERE user_id=%s",(user_id,))
                return redirect(url_for('account.admin_user',user_id=user_id))
    count=store.fetchone('SELECT COUNT(*) AS n FROM chat_conversations WHERE user_id=%s',(user_id,))
    usage=engine_usage()
    response=current_app.make_response(render_template('admin_user.html',account=user,error=error,conversation_count=count['n'],usage=usage.get(str(user_id)) if usage is not None else None,promo_request_id=str(uuid.uuid4()),promo_credit=admin_credit_summary(user)))
    response.headers['Cache-Control']='private, no-store'
    return response


def grant_promo(user,actor,request_id,amount,reason):
    if not user.get('fresh_user_id') or not user.get('is_active'):
        raise ValueError('Promo kredit lze připsat pouze aktivnímu propojenému účtu.')
    try:
        rid=str(uuid.UUID(str(request_id)))
        if not re.fullmatch(r'[0-9]{1,6}',str(amount)) or not 1<=int(amount)<=100000:raise ValueError()
    except (ValueError,TypeError,AttributeError):
        raise ValueError('Zadej celé kladné kredity (max. 100 000) a platný požadavek.') from None
    if not isinstance(reason,str) or not 1<=len(reason.strip())<=120:
        raise ValueError('Zadej důvod promo kreditu (max. 120 znaků).')
    root=os.getenv('FRESH_ENGINE_URL','https://aiengine.freshcrackers.cz').rstrip('/')
    key=os.getenv('FRESH_ENGINE_API_KEY','').strip()
    if not root.startswith('https://') or not key:raise ValueError('AI Engine není nastaven.')
    identity={'chat_user_id':int(user['id']),'fresh_user_id':int(user['fresh_user_id']),'account_kind':'central'}
    try:
        with httpx.Client(timeout=12.0,follow_redirects=False) as client:
            response=client.post(root+'/v1/internal/chat/promo',json={'chat_identity':identity,'request_id':rid,'credits':int(amount),'reason':reason.strip(),'actor':'chat-admin:'+str(int(actor))},headers={'Authorization':'Bearer '+key})
        if response.status_code!=200:raise ValueError('Připsání promo kreditu AI Engine nepotvrdil. Ověř propojení a zůstatek.')
        data=response.json()
        if not isinstance(data,dict) or data.get('ok') is not True:raise ValueError('Připsání nebylo potvrzeno.')
        return data.get('granted') is True
    except (httpx.HTTPError,TypeError,KeyError):
        raise ValueError('Výsledek se nepodařilo potvrdit. Neopakuj připsání, nejdřív zkontroluj zůstatek.') from None


@bp.post('/admin/users/<int:user_id>/promo')
@admin_required
@csrf_required
def admin_user_promo(user_id):
    user=store.fetchone("SELECT * FROM chat_users WHERE id=%s AND role<>'embedded'",(user_id,))
    if not user:abort(404)
    try:
        granted=grant_promo(user,g.user['id'],request.form.get('request_id'),request.form.get('credits'),request.form.get('reason'))
        flash('Promo kredit byl připsán.' if granted else 'Tento promo kredit již byl připsán.', 'success')
    except ValueError as exc:
        flash(str(exc),'error')
    return redirect(url_for('account.admin_user',user_id=user_id))

@bp.cli.command('migrate-karel-feedback')
@click.option('--apply',is_flag=True,help='Import and verify feedback in Karel; never deletes source records.')
def migrate_karel_feedback(apply):
    if apply and karel_feedback.mode()!='freeze':
        raise click.ClickException('Set FRESH_FEEDBACK_MODE=freeze and restart all Chat workers before importing.')
    expected=store.fetchone('SELECT COUNT(*) AS n FROM chat_feedback')['n']
    if not apply:
        click.echo('DRY RUN: '+str(expected)+' legacy rows; no writes.')
        return
    last=0; confirmed=0
    while True:
        rows=store.fetchall("""SELECT f.*,u.display_name FROM chat_feedback f JOIN chat_users u ON u.id=f.user_id WHERE f.id>%s ORDER BY f.id LIMIT 100""",(last,))
        if not rows: break
        for row in rows:
            try: karel_feedback.import_legacy(row)
            except (karel_feedback.FeedbackUnavailable,ValueError):
                raise click.ClickException('Import not verified at legacy ID '+str(row['id'])+'; rerun after fixing. No source rows deleted.') from None
            confirmed+=1; last=row['id']
    actual=store.fetchone('SELECT COUNT(*) AS n FROM chat_feedback')['n']
    if confirmed!=expected or actual!=expected:
        raise click.ClickException('Source count changed or not all rows verified.')
    click.echo('Verified '+str(confirmed)+' of '+str(expected)+' legacy rows. Keep legacy table read-only.')
