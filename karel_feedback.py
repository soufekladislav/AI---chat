"""Server-only Fresh Feedback v1 adapter; no browser access to service keys."""
import os
import uuid
from datetime import timezone
import httpx

class FeedbackUnavailable(Exception):
    pass

def mode():
    value=os.getenv('FRESH_FEEDBACK_MODE','legacy').strip().lower()
    return value if value in ('legacy','freeze','central') else 'freeze'

def source_id(value):
    try:
        if not isinstance(value,str): raise ValueError()
        result=str(uuid.UUID(value))
        if result!=value.lower(): raise ValueError()
        return result
    except (ValueError,TypeError):
        raise ValueError('invalid_source_id') from None

def request(method, **kwargs):
    root=os.getenv('KAREL_FEEDBACK_URL','').rstrip('/')
    key=os.getenv('KAREL_FEEDBACK_KEY','').strip()
    if not root.startswith('https://') or len(key)<32:
        raise FeedbackUnavailable('not_configured')
    try:
        with httpx.Client(timeout=12.0,follow_redirects=False) as client:
            response=client.request(method,root+'/v1/feedback/fresh-chat',headers={'Authorization':'Bearer '+key},**kwargs)
        response.raise_for_status()
        data=response.json()
        if not isinstance(data,dict): raise ValueError()
        return data
    except (httpx.HTTPError,ValueError):
        raise FeedbackUnavailable('unconfirmed') from None

def submit(user, category, message, identifier):
    payload=dict(source_id=source_id(identifier),user_id=str(user['id']),display_name=str(user.get('display_name') or '')[:190],category=category,message=message.strip())
    data=request('POST',json=payload)
    row=data.get('record') or {}
    if data.get('ok') is not True or row.get('app_code')!='fresh-chat' or any(row.get(k)!=v for k,v in payload.items() if k!='display_name'):
        raise FeedbackUnavailable('unconfirmed')
    return row

def list_page(after_id=0,user_id=None):
    params={'after_id':max(0,after_id),'limit':100}
    if user_id is not None: params['user_id']=str(user_id)
    data=request('GET',params=params)
    rows=data.get('records')
    if not isinstance(rows,list) or any(not isinstance(r,dict) or r.get('app_code')!='fresh-chat' or (user_id is not None and r.get('user_id')!=str(user_id)) for r in rows):
        raise FeedbackUnavailable('invalid_scope')
    return data

def import_legacy(row):
    # MariaDB historical DATETIME is interpreted as UTC; verify server time zone before running.
    dt=row['created_at']
    if dt.tzinfo is None: dt=dt.replace(tzinfo=timezone.utc)
    payload=dict(source_id='legacy:'+str(row['id']),user_id=str(row['user_id']),display_name=str(row.get('display_name') or '')[:190],category=row['category'],message=row['message'],created_at=dt.astimezone(timezone.utc).isoformat().replace('+00:00','Z'),status=row['status'])
    data=request('POST',json=payload)
    result=data.get('record') or {}
    if data.get('ok') is not True or result.get('app_code')!='fresh-chat' or any(result.get(k)!=v for k,v in payload.items() if k not in ('display_name',)):
        raise FeedbackUnavailable('migration_mismatch')
    return result
