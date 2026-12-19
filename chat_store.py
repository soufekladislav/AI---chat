"""Fresh AI Chat database access. All queries are scoped to a logged-in Chat user."""
from contextlib import contextmanager
import json
import hashlib
import secrets
import chat_attachments as attachments_module
import os
import uuid
from datetime import datetime, timedelta, timezone
import pymysql
from pymysql.cursors import DictCursor


def connection():
    params = dict(
        host=os.getenv('CHAT_DB_HOST',''),
        port=int(os.getenv('CHAT_DB_PORT','3306')),
        user=os.getenv('CHAT_DB_USER',''),
        password=os.getenv('CHAT_DB_PASSWORD',''),
        database=os.getenv('CHAT_DB_NAME',''),
        charset='utf8mb4', cursorclass=DictCursor, binary_prefix=True,
        connect_timeout=8, read_timeout=15, write_timeout=15, autocommit=False,
    )
    if not all(params[k] for k in ('host','user','database')):
        raise RuntimeError('Databáze Chatu není nakonfigurovaná.')
    return pymysql.connect(**params)


@contextmanager
def transaction():
    db=connection()
    try:
        with db.cursor() as cur:
            yield cur
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def fetchone(sql, args=()):
    with transaction() as cur:
        cur.execute(sql,args)
        return cur.fetchone()


def fetchall(sql, args=()):
    with transaction() as cur:
        cur.execute(sql,args)
        return cur.fetchall()


def user_by_id(user_id):
    return fetchone('SELECT * FROM chat_users WHERE id=%s AND is_active=1',(user_id,))


def user_by_fresh_id(fresh_id):
    return fetchone('SELECT * FROM chat_users WHERE fresh_user_id=%s',(fresh_id,))


def create_user(remote):
    # The only call-site is after confirmed central identity + explicit Chat consent.
    fresh_id=int(remote['user_id'])
    if fresh_id <= 0 or not remote.get('verified'):
        raise ValueError('Centrální účet není ověřený.')
    email=str(remote['email']).strip().lower()[:254]
    billing=remote.get('billing') or {}
    name=str(billing.get('name') or remote.get('display_name') or email.split('@')[0])[:160]
    with transaction() as cur:
        cur.execute('SELECT id,is_active FROM chat_users WHERE fresh_user_id=%s FOR UPDATE',(fresh_id,))
        old=cur.fetchone()
        if old:
            if not old['is_active']:
                raise ValueError('Tento účet Chatu je deaktivovaný. Kontaktuj podporu.')
            return old['id']
        cur.execute('''INSERT INTO chat_users (fresh_user_id,email,display_name,role,is_active,privacy_ack_at,created_at)
                       VALUES (%s,%s,%s,'user',1,UTC_TIMESTAMP(),UTC_TIMESTAMP())''',(fresh_id,email,name))
        return cur.lastrowid


def update_identity(user_id, remote):
    # E-mail is central; the Chat display name is a local user preference.
    email=str(remote.get('email') or '').lower()[:254]
    with transaction() as cur:
        cur.execute('UPDATE chat_users SET email=%s WHERE id=%s AND is_active=1',(email,user_id))


def local_credentials(email):
    return fetchone("""SELECT u.id,u.is_active,c.password_hash
                       FROM chat_local_credentials c JOIN chat_users u ON u.id=c.user_id
                       WHERE c.email=%s""",(email,))


def link_local_user(user_id, remote):
    """Preserve Chat ID and history. Requires existing signed-in local account
    plus a verified central SSO callback; never merge different Chat IDs."""
    fresh_id=int(remote.get('user_id') or 0)
    email=str(remote.get('email') or '').strip().lower()
    if not remote.get('verified') or fresh_id<=0 or not email:
        raise ValueError('Centrální účet není ověřený.')
    with transaction() as cur:
        cur.execute('SELECT id,email,fresh_user_id,is_active FROM chat_users WHERE id=%s FOR UPDATE',(user_id,))
        user=cur.fetchone()
        if not user or not user['is_active'] or user['fresh_user_id'] is not None or user['email'].strip().lower()!=email:
            raise ValueError('Propojení vyžaduje ověřený účet se stejným e-mailem.')
        cur.execute('SELECT id FROM chat_users WHERE fresh_user_id=%s FOR UPDATE',(fresh_id,))
        if cur.fetchone():
            raise ValueError('Centrální účet již má jiný Chat účet. Historie zůstává zachována; kontaktuj podporu.')
        cur.execute('SELECT user_id FROM chat_local_credentials WHERE user_id=%s FOR UPDATE',(user_id,))
        if not cur.fetchone():
            raise ValueError('Původní přihlašovací účet není dostupný.')
        cur.execute('UPDATE chat_users SET fresh_user_id=%s WHERE id=%s',(fresh_id,user_id))
        cur.execute('DELETE FROM chat_local_credentials WHERE user_id=%s',(user_id,))


def auth_attempt(key_hash, seconds, limit):
    """Fixed-window DB throttle, shared by Passenger processes; no raw IP/email."""
    import time
    now=int(time.time())
    start=now-now%seconds
    with transaction() as cur:
        cur.execute("DELETE FROM chat_auth_limits WHERE window_start>0 AND window_start<%s LIMIT 100",(now-86400,))
        cur.execute("INSERT IGNORE INTO chat_auth_limits(key_hash,window_start,attempts) VALUES(%s,%s,0)",(key_hash,start))
        cur.execute("SELECT window_start,attempts FROM chat_auth_limits WHERE key_hash=%s FOR UPDATE",(key_hash,))
        row=cur.fetchone()
        count=int(row['attempts']) if int(row['window_start'])==start else 0
        if count>=limit:return False
        cur.execute("UPDATE chat_auth_limits SET window_start=%s,attempts=%s WHERE key_hash=%s",(start,count+1,key_hash))
        return True


def create_local_user(email, password_hash, max_accounts):
    """Separate identity, never link by email or assign a fake Fresh user ID."""
    guard=hashlib.sha256(b'fresh-chat-local-registration-guard').hexdigest()
    with transaction() as cur:
        cur.execute("INSERT IGNORE INTO chat_auth_limits(key_hash,window_start,attempts) VALUES(%s,0,0)",(guard,))
        cur.execute("SELECT key_hash FROM chat_auth_limits WHERE key_hash=%s FOR UPDATE",(guard,))
        cur.fetchone()
        cur.execute("SELECT id FROM chat_users WHERE email=%s LIMIT 1",(email,))
        if cur.fetchone():raise ValueError('Účet nelze vytvořit. Zkus se přihlásit nebo kontaktuj správce.')
        cur.execute("SELECT COUNT(*) AS n FROM chat_local_credentials")
        if cur.fetchone()['n']>=max_accounts:raise ValueError('Kapacita testovacích účtů je naplněna. Kontaktuj správce.')
        cur.execute("""INSERT INTO chat_users(fresh_user_id,email,display_name,role,is_active,privacy_ack_at)
                       VALUES(NULL,%s,%s,'user',1,UTC_TIMESTAMP())""",(email,email.split('@')[0][:160]))
        uid=cur.lastrowid
        cur.execute("INSERT INTO chat_local_credentials(user_id,email,password_hash) VALUES(%s,%s,%s)",(uid,email,password_hash))
        return uid


def _conversation_filter(user_id, scope, archived, search):
    sql=" FROM chat_conversations c WHERE c.user_id=%s AND c.scope_key=%s"
    args=[user_id,scope]
    sql+=' AND c.archived_at IS NOT NULL' if archived else ' AND c.archived_at IS NULL'
    search=str(search or '').strip()[:180]
    if search:
        # Literal, accent/case-insensitive match over the authoritative source.
        sql+=""" AND (LOCATE(%s,c.title)>0 OR EXISTS (SELECT 1 FROM chat_messages m
            WHERE m.conversation_id=c.id AND m.role IN ('user','assistant') AND LOCATE(%s,m.content)>0))"""
        args.extend([search,search])
    return sql,args


def list_conversations(user_id, limit=300, scope='', archived=False, search='', offset=0):
    sql,args=_conversation_filter(user_id,scope,archived,search)
    return list(fetchall('SELECT c.id,c.title,c.created_at,c.updated_at,c.archived_at'+sql+
            ' ORDER BY c.updated_at DESC,c.id DESC LIMIT %s OFFSET %s',tuple(args+[min(limit,300),max(0,offset)])))


def search_conversations(user_id, scope='', archived=False, search='', offset=0, limit=50):
    sql,args=_conversation_filter(user_id,scope,archived,search)
    count=fetchone('SELECT COUNT(*) AS n'+sql,tuple(args))['n']
    rows=list_conversations(user_id,limit,scope,archived,search,offset)
    return rows,int(count)


def change_conversation(user_id, conversation_id, scope, title=None, archived=None):
    with transaction() as cur:
        cur.execute('SELECT id FROM chat_conversations WHERE id=%s AND user_id=%s AND scope_key=%s FOR UPDATE',(conversation_id,user_id,scope))
        if not cur.fetchone():return 'missing'
        cur.execute("SELECT request_id FROM chat_requests WHERE conversation_id=%s AND state='pending' AND created_at>=UTC_TIMESTAMP()-INTERVAL 5 MINUTE LIMIT 1",(conversation_id,))
        if cur.fetchone():return 'busy'
        if title is not None:cur.execute('UPDATE chat_conversations SET title=%s WHERE id=%s',(title,conversation_id))
        if archived is not None:cur.execute('UPDATE chat_conversations SET archived_at='+('UTC_TIMESTAMP()' if archived else 'NULL')+' WHERE id=%s',(conversation_id,))
        return 'ok'


def attachment_for_user(user_id, attachment_id, scope=''):
    return fetchone("""SELECT a.original_name,a.mime_type,a.content FROM chat_attachments a
                       JOIN chat_messages m ON m.id=a.message_id JOIN chat_conversations c ON c.id=m.conversation_id
                       WHERE a.id=%s AND c.user_id=%s AND c.scope_key=%s""",(attachment_id,user_id,scope))


def owned_conversation(user_id, conversation_id, scope=''):
    return fetchone('SELECT id,title FROM chat_conversations WHERE id=%s AND user_id=%s AND scope_key=%s',(conversation_id,user_id,scope))


def new_conversation(user_id, persona, scope=''):
    conversation_id=str(uuid.uuid4())
    with transaction() as cur:
        cur.execute('INSERT INTO chat_conversations (id,user_id,persona_snapshot_json,scope_key) VALUES (%s,%s,%s,%s)',
                    (conversation_id,user_id,json.dumps(persona,ensure_ascii=False),scope))
    return conversation_id


def get_messages(user_id, conversation_id, scope=''):
    if not owned_conversation(user_id,conversation_id,scope):
        return None
    rows=fetchall('''SELECT m.id,m.role,m.content,m.metadata_json,m.created_at,CASE WHEN r.state='pending' AND r.created_at<UTC_TIMESTAMP()-INTERVAL 5 MINUTE THEN 'unknown' ELSE r.state END AS request_state FROM chat_messages m
                     LEFT JOIN chat_requests r ON r.conversation_id=m.conversation_id AND r.user_message_id=m.id
                     WHERE m.conversation_id=%s ORDER BY m.id DESC LIMIT 300''',(conversation_id,))
    rows.reverse()  # show the latest messages in chronological order
    for row in rows:
        try: row['meta']=json.loads(row.pop('metadata_json') or 'null')
        except (ValueError,TypeError): row['meta']=None
    return rows


def history_for_engine(user_id, conversation_id, scope=''):
    if not owned_conversation(user_id,conversation_id,scope):
        return None
    rows=fetchall('''SELECT id,role,LEFT(content,3500) AS content FROM chat_messages WHERE conversation_id=%s
                     ORDER BY id DESC LIMIT 120''',(conversation_id,))
    return list(reversed(rows))



def private_recall_candidates(user_id, current_id, terms=(), selected_id=None):
    """Search all active authorized threads, including assistant text and middle/long messages.
    SQL filters before returning bounded candidate evidence; no copied history/index.
    """
    terms=[str(t)[:80] for t in terms[:16] if len(t)>=4]
    if not terms:
        return fetchall("""SELECT c.id AS conversation_id,c.title,c.updated_at,m.id,m.role,LEFT(m.content,1200) AS content
            FROM chat_conversations c JOIN chat_messages m ON m.conversation_id=c.id
            WHERE c.user_id=%s AND c.scope_key='' AND c.id<>%s AND c.archived_at IS NULL
            AND m.role IN ('user','assistant') ORDER BY c.updated_at DESC,c.id DESC,m.id DESC LIMIT 26""",(user_id,current_id))
    # Use Czech inflection prefixes for candidate generation; Python ranks actual words.
    stems=[t[:max(5,len(t)-1)] if len(t)>=5 else t for t in terms]
    pos=['LOCATE(%s,m.content)' for _ in stems]
    hits=' + '.join('IF('+z+'>0,1,0)' for z in pos)
    title_hits=' + '.join('IF(LOCATE(%s,c.title)>0,1,0)' for _ in stems)
    # Choose the last matching term location, rather than truncating the message head.
    point='GREATEST('+','.join(['0']+pos)+')'
    constraint=' AND c.id=%s' if selected_id else ' AND c.archived_at IS NULL'
    sql=f"""WITH matches AS (
        SELECT c.id AS conversation_id,c.title,c.updated_at,m.id,m.role,
            ({hits}) AS content_score,({title_hits}) AS title_score,
            SUBSTRING(m.content,GREATEST(1,{point}-300),1200) AS content
        FROM chat_conversations c JOIN chat_messages m ON m.conversation_id=c.id
        WHERE c.user_id=%s AND c.scope_key='' AND c.id<>%s{constraint}
          AND m.role IN ('user','assistant')
    ), ranked AS (
        SELECT *,ROW_NUMBER() OVER (PARTITION BY conversation_id ORDER BY content_score DESC,id DESC) AS rn
        FROM matches WHERE content_score>0 OR title_score>0
    ) SELECT conversation_id,title,updated_at,id,role,content FROM ranked WHERE rn<=12
      ORDER BY (content_score+title_score) DESC,updated_at DESC,conversation_id DESC,id DESC LIMIT 800"""
    return fetchall(sql,tuple(stems+stems+stems+[user_id,current_id]+([selected_id] if selected_id else [])))


def private_recall_thread(user_id, current_id, selected_id, anchors=(), explicit=False):
    """Recheck authorization and select nearby messages around the matching passages."""
    ids=[int(i) for i in anchors[:5] if str(i).isdigit()]
    params=[]
    near='m.id * 0'
    if ids:
        near='ABS(CAST(m.id AS SIGNED)-%s)' if len(ids)==1 else 'LEAST('+','.join('ABS(CAST(m.id AS SIGNED)-%s)' for _ in ids)+')'
        params.extend(ids)
    params.extend([user_id,selected_id,current_id])
    archive='' if explicit else ' AND c.archived_at IS NULL'
    return fetchall(f"""WITH ranked AS (
        SELECT m.id,m.role,LEFT(m.content,1200) AS content,
           ROW_NUMBER() OVER (ORDER BY m.id DESC) AS recent_n,
           ROW_NUMBER() OVER (ORDER BY {near},m.id DESC) AS nearby_n
        FROM chat_messages m JOIN chat_conversations c ON c.id=m.conversation_id
        WHERE c.user_id=%s AND c.scope_key='' AND c.id=%s AND c.id<>%s{archive}
          AND m.role IN ('user','assistant')
    ) SELECT id,role,content FROM ranked WHERE recent_n<=12 OR nearby_n<=16 ORDER BY id ASC""",tuple(params))


def begin_turn(user_id, conversation_id, request_id, prompt, scope='', attachments=None, page_context_key=None):
    """Atomically persist one user message and claim a request before any external call."""
    attachments=attachments or []
    digest = hashlib.sha256((prompt+('\n'+json.dumps([(a['name'],a['sha256']) for a in attachments],ensure_ascii=False) if attachments else '')).encode('utf-8')).hexdigest()
    if page_context_key:
        digest=hashlib.sha256(json.dumps([digest,page_context_key],ensure_ascii=False).encode("utf-8")).hexdigest()
    with transaction() as cur:
        # Serialize requests for this user, including different browser tabs.
        cur.execute('SELECT id,fresh_user_id FROM chat_users WHERE id=%s AND is_active=1 FOR UPDATE', (user_id,))
        actor=cur.fetchone()
        if not actor: return {'state':'missing'}
        cur.execute('SELECT id,title,archived_at FROM chat_conversations WHERE id=%s AND user_id=%s AND scope_key=%s FOR UPDATE',
                    (conversation_id,user_id,scope))
        convo=cur.fetchone()
        if not convo: return {'state':'missing'}
        cur.execute('SELECT conversation_id,input_hash,state,response_json FROM chat_requests WHERE user_id=%s AND request_id=%s',
                    (user_id,request_id))
        old=cur.fetchone()
        if old:
            if old['conversation_id']!=conversation_id or old['input_hash']!=digest: return {'state':'conflict'}
            return {'state':old['state'],'response':json.loads(old['response_json']) if old['response_json'] else None}
        if convo['archived_at'] is not None:return {'state':'archived'}
        if attachments:
            cur.execute('''SELECT COALESCE(SUM(a.size_bytes),0) AS n FROM chat_attachments a JOIN chat_messages m ON m.id=a.message_id JOIN chat_conversations c ON c.id=m.conversation_id WHERE c.user_id=%s''',(user_id,))
            if cur.fetchone()['n']+sum(a['size_bytes'] for a in attachments)>attachments_module.MAX_USER_BYTES:return {'state':'quota'}
        cur.execute("""SELECT request_id FROM chat_requests WHERE conversation_id=%s AND state='pending'
                       AND created_at>=UTC_TIMESTAMP()-INTERVAL 5 MINUTE LIMIT 1""",(conversation_id,))
        if cur.fetchone(): return {'state':'busy'}
        # A crashed worker has an unknown outcome, not a confirmed failure. No automatic replay.
        cur.execute("""UPDATE chat_requests SET state='unknown' WHERE conversation_id=%s
                       AND state='pending' AND created_at<UTC_TIMESTAMP()-INTERVAL 5 MINUTE""",(conversation_id,))
        tester_key=None
        if actor['fresh_user_id'] is None:
            tester_key=hashlib.sha256(('tester-turns:'+str(user_id)).encode()).hexdigest()
            day=int(datetime.now(timezone.utc).timestamp())//86400*86400
            cur.execute("INSERT IGNORE INTO chat_auth_limits(key_hash,window_start,attempts) VALUES(%s,%s,0)",(tester_key,day))
            cur.execute("SELECT window_start,attempts FROM chat_auth_limits WHERE key_hash=%s FOR UPDATE",(tester_key,))
            row=cur.fetchone()
            count=int(row['attempts']) if int(row['window_start'])==day else 0
            if count>=30:return {'state':'tester_daily_limit'}
        cur.execute("""SELECT COUNT(*) AS n FROM chat_messages m JOIN chat_conversations c ON c.id=m.conversation_id
                       WHERE c.user_id=%s AND m.role='user' AND m.created_at>=UTC_TIMESTAMP()-INTERVAL 10 MINUTE""",(user_id,))
        if cur.fetchone()['n']>=20: return {'state':'rate_limit'}
        cur.execute("""SELECT id,role,LEFT(content,3500) AS content FROM chat_messages WHERE conversation_id=%s ORDER BY id DESC LIMIT 120""",(conversation_id,))
        history=list(reversed(cur.fetchall()))
        if tester_key:
            cur.execute("UPDATE chat_auth_limits SET window_start=%s,attempts=%s WHERE key_hash=%s",(day,count+1,tester_key))
        # Keep the most recent text-bearing attachments available for follow-up
        # questions, without reading binary content or crossing thread boundaries.
        cur.execute("""SELECT a.id,a.original_name AS name,a.mime_type,a.size_bytes,a.status,a.extracted_text AS text
                       FROM chat_attachments a JOIN chat_messages m ON m.id=a.message_id
                       WHERE m.conversation_id=%s AND a.extracted_text IS NOT NULL AND a.extracted_text<>''
                       ORDER BY m.id DESC,a.id LIMIT 8""",(conversation_id,))
        previous_attachments=list(cur.fetchall())
        cur.execute('INSERT INTO chat_messages (conversation_id,role,content,metadata_json) VALUES (%s,%s,%s,%s)',
                    (conversation_id,'user',prompt,json.dumps({'request_id':request_id,'attachments':[attachments_module.public(a) for a in attachments],**({'page_context':page_context_key} if page_context_key else {})},ensure_ascii=False)))
        mid=cur.lastrowid
        for a in attachments:
            cur.execute('''INSERT INTO chat_attachments(id,message_id,original_name,mime_type,size_bytes,sha256,status,extracted_text,content) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)''',(a['id'],mid,a['name'],a['mime_type'],a['size_bytes'],a['sha256'],a['status'],a['text'],a['content']))
        cur.execute("""INSERT INTO chat_requests (user_id,request_id,conversation_id,input_hash,user_message_id,state,created_at,updated_at)
                       VALUES (%s,%s,%s,%s,%s,'pending',UTC_TIMESTAMP(),UTC_TIMESTAMP())""",(user_id,request_id,conversation_id,digest,mid))
        if convo['title']=='Nový chat':
            cur.execute('UPDATE chat_conversations SET title=%s,updated_at=UTC_TIMESTAMP() WHERE id=%s',
                        (prompt[:90].replace('\n',' '),conversation_id))
        else:
            cur.execute('UPDATE chat_conversations SET updated_at=UTC_TIMESTAMP() WHERE id=%s',(conversation_id,))
        return {'state':'claimed','history':history,'previous_attachments':previous_attachments}


def request_status(user_id, conversation_id, request_id, scope=''):
    return fetchone("""SELECT CASE WHEN r.state='pending' AND r.created_at<UTC_TIMESTAMP()-INTERVAL 5 MINUTE THEN 'unknown' ELSE r.state END AS state,r.response_json,r.created_at FROM chat_requests r
                      JOIN chat_conversations c ON c.id=r.conversation_id
                      WHERE r.user_id=%s AND c.user_id=%s AND r.conversation_id=%s AND r.request_id=%s AND c.scope_key=%s""",
                    (user_id,user_id,conversation_id,request_id,scope))


def mark_turn_unknown(user_id, conversation_id, request_id):
    with transaction() as cur:
        cur.execute("""UPDATE chat_requests SET state='unknown' WHERE user_id=%s AND conversation_id=%s
                       AND request_id=%s AND state='pending'""",(user_id,conversation_id,request_id))


def mark_turn_failed(user_id, conversation_id, request_id):
    """Confirmed rejection before processing, unlike an unknown outcome."""
    with transaction() as cur:
        cur.execute("""UPDATE chat_requests SET state='failed' WHERE user_id=%s AND conversation_id=%s
                       AND request_id=%s AND state='pending'""",(user_id,conversation_id,request_id))


def finish_turn(user_id, conversation_id, request_id, result, response, persona=None, scope=''):
    reply=str(result.get('output') or '')
    meta={k:result.get(k) for k in ('provider','model','latency_ms','estimated_cost_usd','job_id')}
    meta['request_id']=request_id
    if result.get('cards'):meta['cards']=result['cards']
    if response.get('work'):meta['work']=response['work']
    if persona is not None: meta['persona']=persona
    with transaction() as cur:
        cur.execute('SELECT id,title,persona_snapshot_json FROM chat_conversations WHERE id=%s AND user_id=%s AND scope_key=%s FOR UPDATE',
                    (conversation_id,user_id,scope))
        convo=cur.fetchone()
        if not convo: raise ValueError('Konverzace neexistuje.')
        cur.execute('SELECT state FROM chat_requests WHERE user_id=%s AND request_id=%s AND conversation_id=%s FOR UPDATE',(user_id,request_id,conversation_id))
        attempt=cur.fetchone()
        if not attempt or attempt['state'] != 'pending': raise ValueError('Požadavek není aktivní.')
        if persona is not None:
            try: previous = json.loads(convo['persona_snapshot_json'] or '{}')
            except (TypeError, ValueError): previous = {}
            # Existing assistant messages retain the persona under which they were
            # generated. Backfill pre-upgrade messages once, before switching.
            if previous and previous != persona:
                cur.execute('''SELECT id,metadata_json FROM chat_messages
                               WHERE conversation_id=%s AND role='assistant' FOR UPDATE''', (conversation_id,))
                for item in cur.fetchall():
                    try: old_meta=json.loads(item['metadata_json'] or '{}')
                    except (TypeError, ValueError): old_meta={}
                    if not isinstance(old_meta,dict): old_meta={}
                    if 'persona' not in old_meta:
                        old_meta['persona']=previous
                        cur.execute('UPDATE chat_messages SET metadata_json=%s WHERE id=%s',
                                    (json.dumps(old_meta,ensure_ascii=False),item['id']))
                cur.execute('UPDATE chat_conversations SET persona_snapshot_json=%s WHERE id=%s',
                            (json.dumps(persona,ensure_ascii=False),conversation_id))
        cur.execute('INSERT INTO chat_messages (conversation_id,role,content,metadata_json) VALUES (%s,%s,%s,%s)',
                    (conversation_id,'assistant',reply,json.dumps(meta,ensure_ascii=False)))
        cur.execute('UPDATE chat_conversations SET updated_at=UTC_TIMESTAMP() WHERE id=%s',(conversation_id,))
        cur.execute("UPDATE chat_requests SET state='completed',response_json=%s WHERE user_id=%s AND request_id=%s",
                    (json.dumps(response,ensure_ascii=False),user_id,request_id))


def last_model_for_conversation(user_id, conversation_id, scope=''):
    if not owned_conversation(user_id,conversation_id,scope):
        return None
    rows=fetchall('''SELECT metadata_json FROM chat_messages WHERE conversation_id=%s
                     AND role='assistant' ORDER BY id DESC LIMIT 30''', (conversation_id,))
    for row in rows:
        try: meta=json.loads(row.get('metadata_json') or '{}')
        except (TypeError, ValueError): continue
        if isinstance(meta,dict) and meta.get('provider') and meta.get('model') and meta['provider'] not in ('chat','local-info'):
            return {'provider':str(meta['provider']), 'model':str(meta['model'])}
    return None

def recent_user_requests(user_id,minutes=10):
    row=fetchone('''SELECT COUNT(*) AS n FROM chat_messages m
                    INNER JOIN chat_conversations c ON c.id=m.conversation_id
                    WHERE c.user_id=%s AND m.role='user' AND m.created_at>=UTC_TIMESTAMP()-INTERVAL %s MINUTE''',
                    (user_id,minutes))
    return row['n'] if row else 0


def delete_conversation(user_id, conversation_id, scope=''):
    with transaction() as cur:
        cur.execute('SELECT id FROM chat_conversations WHERE id=%s AND user_id=%s AND scope_key=%s FOR UPDATE',(conversation_id,user_id,scope))
        if not cur.fetchone(): return 0
        cur.execute("SELECT request_id FROM chat_requests WHERE conversation_id=%s AND state='pending' AND created_at>=UTC_TIMESTAMP()-INTERVAL 5 MINUTE LIMIT 1",(conversation_id,))
        if cur.fetchone(): return -1
        cur.execute('DELETE FROM chat_conversations WHERE id=%s AND user_id=%s AND scope_key=%s',(conversation_id,user_id,scope))
        return cur.rowcount


def get_persona(user_id):
    return fetchone('''SELECT preset,assistant_name,avatar_key,tone,greeting,mobile_quick_button
                       FROM chat_personas WHERE user_id=%s''',(user_id,))


def set_persona(user_id, values):
    with transaction() as cur:
        cur.execute('''INSERT INTO chat_personas (user_id,preset,assistant_name,avatar_key,tone,greeting,mobile_quick_button)
                       VALUES (%s,%s,%s,%s,%s,%s,%s)
                       ON DUPLICATE KEY UPDATE preset=VALUES(preset),assistant_name=VALUES(assistant_name),
                       avatar_key=VALUES(avatar_key),tone=VALUES(tone),greeting=VALUES(greeting),
                       mobile_quick_button=VALUES(mobile_quick_button)''',
                    (user_id,values['preset'],values['assistant_name'],values['avatar_key'],
                     values['tone'],values['greeting'],int(values['mobile_quick_button'])))


def claim_persona_generation(user_id):
    """Atomic per-customer limit: 1 per minute and 10 per UTC calendar day."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with transaction() as cur:
        # INSERT IGNORE + SELECT FOR UPDATE is safe for simultaneous Passenger workers.
        cur.execute('''INSERT IGNORE INTO chat_persona_generation_limits
                       (user_id,last_generated_at,usage_day,daily_count)
                       VALUES (%s,DATE_SUB(UTC_TIMESTAMP(),INTERVAL 2 DAY),UTC_DATE(),0)''',(user_id,))
        cur.execute('''SELECT last_generated_at,usage_day,daily_count
                       FROM chat_persona_generation_limits WHERE user_id=%s FOR UPDATE''',(user_id,))
        row=cur.fetchone()
        if not row: return False
        if row['last_generated_at'] and now-row['last_generated_at'] < timedelta(seconds=60):
            return False
        count=int(row['daily_count']) if row['usage_day']==now.date() else 0
        if count>=10: return False
        cur.execute('''UPDATE chat_persona_generation_limits SET
                       last_generated_at=UTC_TIMESTAMP(),usage_day=UTC_DATE(),daily_count=%s
                       WHERE user_id=%s''',(count+1,user_id))
        return True


def conversation_persona(user_id, conversation_id, scope=''):
    return fetchone('''SELECT c.persona_snapshot_json FROM chat_conversations c
                       WHERE c.id=%s AND c.user_id=%s AND c.scope_key=%s''',(conversation_id,user_id,scope))


# Explicit notes, scoped to the authenticated Chat user. No global indexes or raw
# conversation scraping; the entire original chat remains in chat_messages.
def store_explicit_note(user_id, conversation_id, text):
    import hashlib
    text = str(text or '').strip()[:1800]
    if not text or not owned_conversation(user_id, conversation_id):
        raise ValueError('Poznámku nelze uložit.')
    digest = hashlib.sha256(text.casefold().encode('utf-8')).hexdigest()
    with transaction() as cur:
        cur.execute("""INSERT INTO chat_memory (user_id,conversation_id,note_hash,content)
                       VALUES (%s,%s,%s,%s)
                       ON DUPLICATE KEY UPDATE conversation_id=VALUES(conversation_id), id=LAST_INSERT_ID(id)""",
                    (user_id, conversation_id, digest, text))
        return cur.lastrowid


def relevant_notes(user_id, prompt, limit=5):
    """Return only explicit notes whose topic overlaps the current user message."""
    import re
    import unicodedata
    def norm(s):
        return ''.join(c for c in unicodedata.normalize('NFKD', str(s)).casefold()
                       if not unicodedata.combining(c))
    stop={'jsem','jsme','jsi','mame','bylo','byla','bude','jake','jaky','jakou','tento','tomto','prosim',
          'zapamatuj','pamatujes','pripomen','ulozene','informace','moje','muj','nase','ktere','ktery','tebe','tobe'}
    query={word for word in re.findall(r'[a-z0-9]{4,}',norm(prompt)) if word not in stop}
    if not query: return []
    rows=fetchall("""SELECT id,content,conversation_id FROM chat_memory
                     WHERE user_id=%s ORDER BY id DESC LIMIT 250""",(user_id,))
    found=[]
    for row in rows:
        overlap=query & set(re.findall(r'[a-z0-9]{4,}',norm(row['content'])))
        if overlap: found.append((len(overlap),row))
    found.sort(key=lambda item:item[0],reverse=True)
    return [{'id':r['id'],'kind':'explicit_user_note','text':r['content'],
             'source_conversation_id':r['conversation_id']} for _,r in found[:min(int(limit),5)]]


def list_explicit_notes(user_id):
    return fetchall("""SELECT id,content,created_at FROM chat_memory
                     WHERE user_id=%s ORDER BY id DESC LIMIT 200""",(user_id,))


def delete_explicit_note(user_id, note_id):
    with transaction() as cur:
        cur.execute('DELETE FROM chat_memory WHERE user_id=%s AND id=%s',(user_id,note_id))
        return cur.rowcount


def create_conversation_share(user_id, conversation_id):
    """One explicit, immutable seven-day snapshot of a standalone owned thread."""
    token=secrets.token_urlsafe(32)
    digest=hashlib.sha256(token.encode("ascii")).hexdigest()
    with transaction() as cur:
        cur.execute("SELECT title FROM chat_conversations WHERE id=%s AND user_id=%s AND scope_key='' FOR UPDATE",(conversation_id,user_id))
        thread=cur.fetchone()
        if not thread:return None
        cur.execute("SELECT request_id FROM chat_requests WHERE conversation_id=%s AND state='pending' AND created_at>=UTC_TIMESTAMP()-INTERVAL 5 MINUTE LIMIT 1",(conversation_id,))
        if cur.fetchone():raise ValueError("Počkej na dokončení odpovědi.")
        cur.execute("SELECT role,content,created_at FROM chat_messages WHERE conversation_id=%s ORDER BY id DESC LIMIT 301",(conversation_id,))
        rows=cur.fetchall()
        if not rows:raise ValueError("Konverzace je prázdná.")
        truncated=len(rows)>300
        snapshot={"title":thread["title"],"truncated":truncated,"messages":[{"role":r["role"],"content":r["content"],"created_at":r["created_at"].isoformat()} for r in reversed(rows[:300]) if r["role"] in ("user","assistant")]}
        payload=json.dumps(snapshot,ensure_ascii=False)
        if len(payload.encode("utf-8"))>1024*1024:raise ValueError("Konverzace je příliš dlouhá pro sdílený odkaz.")
        # One current link per thread. Recreating it immediately revokes the old one.
        cur.execute("DELETE FROM chat_conversation_shares WHERE conversation_id=%s",(conversation_id,))
        cur.execute("INSERT INTO chat_conversation_shares(conversation_id,token_hash,snapshot_json,expires_at) VALUES(%s,%s,%s,UTC_TIMESTAMP()+INTERVAL 7 DAY)",(conversation_id,digest,payload))
    return token


def revoke_conversation_share(user_id, conversation_id):
    with transaction() as cur:
        cur.execute("SELECT id FROM chat_conversations WHERE id=%s AND user_id=%s AND scope_key='' FOR UPDATE",(conversation_id,user_id))
        if not cur.fetchone():return None
        cur.execute("DELETE FROM chat_conversation_shares WHERE conversation_id=%s",(conversation_id,))
        return bool(cur.rowcount)


def read_conversation_share(token):
    if not isinstance(token,str) or len(token)!=43 or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for c in token):return None
    digest=hashlib.sha256(token.encode("ascii")).hexdigest()
    row=fetchone("""SELECT s.snapshot_json,s.expires_at FROM chat_conversation_shares s
        JOIN chat_conversations c ON c.id=s.conversation_id JOIN chat_users u ON u.id=c.user_id
        WHERE s.token_hash=%s AND s.expires_at>UTC_TIMESTAMP() AND c.scope_key='' AND u.is_active=1""",(digest,))
    if not row:return None
    snapshot=json.loads(row["snapshot_json"])
    snapshot["expires_at"]=row["expires_at"].isoformat()
    return snapshot


def claim_work_approval(uid,cid,rid,scope):
    """Claim the exact saved proposal once, under a scoped transaction."""
    with transaction() as cur:
        cur.execute("""SELECT r.response_json FROM chat_requests r JOIN chat_conversations c ON c.id=r.conversation_id
            WHERE r.user_id=%s AND c.user_id=%s AND r.conversation_id=%s AND r.request_id=%s AND c.scope_key=%s
            AND c.archived_at IS NULL AND r.state='completed' FOR UPDATE""",(uid,uid,cid,rid,scope))
        row=cur.fetchone()
        if not row:return None
        try:data=json.loads(row['response_json'] or '{}')
        except (ValueError,TypeError):return None
        if not isinstance(data,dict) or not isinstance(data.get('work'),dict) or data['work'].get('state')!='pending' or not isinstance(data.get('_work_token'),str):
            return None
        data['work']['state']='executing'
        cur.execute("UPDATE chat_requests SET response_json=%s WHERE user_id=%s AND conversation_id=%s AND request_id=%s",(json.dumps(data,ensure_ascii=False),uid,cid,rid))
        return data


def finish_work_approval(uid,cid,rid,scope,ok,reply):
    with transaction() as cur:
        cur.execute("""SELECT r.response_json FROM chat_requests r JOIN chat_conversations c ON c.id=r.conversation_id
            WHERE r.user_id=%s AND c.user_id=%s AND r.conversation_id=%s AND r.request_id=%s AND c.scope_key=%s FOR UPDATE""",(uid,uid,cid,rid,scope))
        row=cur.fetchone()
        if not row:raise ValueError("Work request no longer exists")
        data=json.loads(row['response_json'])
        if data.get('work',{}).get('state')!='executing':raise ValueError("Work is not claimed")
        data['work']['state']='executed' if ok else 'unknown'
        data.pop('_work_token',None)
        cur.execute("UPDATE chat_requests SET response_json=%s WHERE user_id=%s AND conversation_id=%s AND request_id=%s",(json.dumps(data,ensure_ascii=False),uid,cid,rid))
        cur.execute("""SELECT id,metadata_json FROM chat_messages WHERE conversation_id=%s AND role='assistant'
            AND JSON_UNQUOTE(JSON_EXTRACT(metadata_json,'$.request_id'))=%s FOR UPDATE""",(cid,rid))
        for msg in cur.fetchall():
            meta=json.loads(msg['metadata_json'] or '{}')
            if meta.get('work'):
                meta['work']=data['work']
                cur.execute("UPDATE chat_messages SET metadata_json=%s WHERE id=%s",(json.dumps(meta,ensure_ascii=False),msg['id']))
        cur.execute("INSERT INTO chat_messages(conversation_id,role,content,metadata_json) VALUES(%s,'assistant',%s,%s)",(cid,reply,json.dumps({"work_receipt":rid,"work_confirmed":ok},ensure_ascii=False)))
        cur.execute("UPDATE chat_conversations SET updated_at=UTC_TIMESTAMP() WHERE id=%s",(cid,))

# Server-side revocable browser sessions. Cookie lifetime is an upper bound;
# the database policy is authoritative and can shorten existing sessions.
SESSION_DAYS=(1,7,30,90)

def _session_days(cur):
    cur.execute("SELECT lifetime_days FROM chat_session_policy WHERE id=1")
    row=cur.fetchone()
    days=int(row["lifetime_days"]) if row else 30
    return days if days in SESSION_DAYS else 30

def session_days():
    with transaction() as cur:
        return _session_days(cur)

def set_session_days(days):
    if days not in SESSION_DAYS:raise ValueError("Neplatná délka přihlášení.")
    with transaction() as cur:
        cur.execute("INSERT INTO chat_session_policy(id,lifetime_days) VALUES(1,%s) ON DUPLICATE KEY UPDATE lifetime_days=VALUES(lifetime_days)",(days,))
        cur.execute("UPDATE chat_browser_sessions SET expires_at=LEAST(expires_at,DATE_ADD(UTC_TIMESTAMP(),INTERVAL %s DAY)) WHERE expires_at>UTC_TIMESTAMP()",(days,))

def create_browser_session(uid):
    raw=secrets.token_urlsafe(32)
    digest=hashlib.sha256(raw.encode()).hexdigest()
    with transaction() as cur:
        cur.execute("DELETE FROM chat_browser_sessions WHERE expires_at<=UTC_TIMESTAMP() LIMIT 100")
        days=_session_days(cur)
        cur.execute("INSERT INTO chat_browser_sessions(token_hash,user_id,expires_at) VALUES(%s,%s,DATE_ADD(UTC_TIMESTAMP(),INTERVAL %s DAY))",(digest,uid,days))
    return raw

def browser_session_valid(uid,raw):
    if not isinstance(raw,str) or len(raw)>100:return False
    digest=hashlib.sha256(raw.encode()).hexdigest()
    with transaction() as cur:
        days=_session_days(cur)
        # Renew at most hourly for a one-day policy, otherwise daily.
        threshold_hours=days*24-(1 if days==1 else 24)
        cur.execute("SELECT expires_at,expires_at<DATE_ADD(UTC_TIMESTAMP(),INTERVAL %s HOUR) AS renew FROM chat_browser_sessions WHERE token_hash=%s AND user_id=%s AND expires_at>UTC_TIMESTAMP()",(threshold_hours,digest,uid))
        row=cur.fetchone()
        if not row:return False
        if row['renew']:
            cur.execute("UPDATE chat_browser_sessions SET expires_at=DATE_ADD(UTC_TIMESTAMP(),INTERVAL %s DAY) WHERE token_hash=%s AND user_id=%s AND expires_at>UTC_TIMESTAMP() AND expires_at<DATE_ADD(UTC_TIMESTAMP(),INTERVAL %s HOUR)",(days,digest,uid,threshold_hours))
            if cur.rowcount:return True
            # A simultaneous request may already have renewed it. Recheck
            # validity (locking read sees the newest committed row).
            cur.execute("SELECT token_hash FROM chat_browser_sessions WHERE token_hash=%s AND user_id=%s AND expires_at>UTC_TIMESTAMP() FOR UPDATE",(digest,uid))
            return bool(cur.fetchone())
        return True

def revoke_browser_session(uid,raw):
    digest=hashlib.sha256(raw.encode()).hexdigest()
    with transaction() as cur:
        cur.execute("DELETE FROM chat_browser_sessions WHERE token_hash=%s AND user_id=%s",(digest,uid))

