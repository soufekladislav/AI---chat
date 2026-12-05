"""Shared attachment processing based on Eda's document_reader and Linda media validation.
Only bounded text extraction is enabled. Image vision is not simulated.
Private storage is transactional in MariaDB, with message/thread ACL on retrieval.
"""
import hashlib
import io
import json
import re
import subprocess
import sys
import unicodedata
import uuid
from pathlib import Path

MAX_FILE=2*1024*1024
MAX_TOTAL=6*1024*1024
MAX_FILES=8
MAX_USER_BYTES=100*1024*1024
TEXT_LIMIT=12000
TEXT_TYPES={'.txt':'text/plain','.csv':'text/csv','.json':'application/json','.md':'text/markdown'}
IMAGE_TYPES={'.jpg':('JPEG','image/jpeg'),'.jpeg':('JPEG','image/jpeg'),'.png':('PNG','image/png'),'.webp':('WEBP','image/webp')}

class AttachmentError(ValueError): pass

def extract_pdf(raw):
    # Isolate parsing, including decompression, from the request process.
    try:
        proc=subprocess.run([sys.executable,str(Path(__file__).with_name('chat_pdf_worker.py'))],input=raw,
                            capture_output=True,timeout=12,check=False)
        if proc.returncode or len(proc.stdout)>100000:
            return 'extract_error',None
        result=json.loads(proc.stdout)
        return result['status'],result.get('text')
    except (OSError,ValueError,KeyError,subprocess.TimeoutExpired):
        return 'extract_error',None

OFFICE_TYPES={'.docx':'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
              '.xlsx':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}

def extract_office(raw, ext):
    try:
        proc=subprocess.run([sys.executable,str(Path(__file__).with_name('chat_office_worker.py')),ext[1:]],
                            input=raw,capture_output=True,timeout=12,check=False)
        if proc.returncode or len(proc.stdout)>100000:
            return 'extract_error',None
        result=json.loads(proc.stdout)
        return result['status'],result.get('text')
    except (OSError,ValueError,KeyError,subprocess.TimeoutExpired):
        return 'extract_error',None

def prepare(files):
    if len(files)>MAX_FILES: raise AttachmentError('Nejvýše osm příloh na zprávu.')
    out=[];total=0
    for file in files:
        name=unicodedata.normalize('NFC',str(file.filename or '').replace('\\','/').rsplit('/',1)[-1])
        name=re.sub(r'[\x00-\x1f\x7f]','',name).strip()
        if not name or len(name)>255: raise AttachmentError('Neplatný název přílohy.')
        ext=Path(name).suffix.lower()
        raw=file.stream.read(MAX_FILE+1)
        total+=len(raw)
        if not raw or len(raw)>MAX_FILE or total>MAX_TOTAL: raise AttachmentError('Max. 2 MB na soubor, 6 MB celkem; prázdné soubory nelze nahrát.')
        text=None
        if ext in TEXT_TYPES:
            mime=TEXT_TYPES[ext]
            try: value=raw.decode('utf-8-sig')
            except UnicodeDecodeError: raise AttachmentError('Textové přílohy musí být v UTF-8.')
            if '\x00' in value: raise AttachmentError('Příloha není platný text.')
            if ext=='.json':
                try: json.loads(value)
                except (ValueError,RecursionError): raise AttachmentError('Neplatný JSON.')
            status='text_truncated' if len(value)>TEXT_LIMIT else 'text_extracted'
            text=value[:TEXT_LIMIT]
            if not text.strip():status='empty'
        elif ext=='.pdf':
            mime='application/pdf'
            if not raw.startswith(b'%PDF-'): raise AttachmentError('Neplatný PDF soubor.')
            status,text=extract_pdf(raw)
        elif ext in OFFICE_TYPES:
            mime=OFFICE_TYPES[ext]
            if not raw.startswith(b'PK\x03\x04'):
                raise AttachmentError('Neplatný DOCX/XLSX soubor.')
            status,text=extract_office(raw,ext)
            if status=='invalid_office':
                raise AttachmentError('Neplatný nebo nepodporovaný Office soubor (např. makra, vložené objekty či překročený limit).')
        elif ext in IMAGE_TYPES:
            try: from PIL import Image
            except ImportError as exc: raise AttachmentError('Zpracování obrázků není připravené. Kontaktuj správce.') from exc
            expected,mime=IMAGE_TYPES[ext]
            try:
                with Image.open(io.BytesIO(raw)) as im:
                    if im.format!=expected or im.width*im.height>12_000_000 or getattr(im,'n_frames',1)!=1: raise AttachmentError('Nepodporovaný obrázek nebo příliš velké rozlišení.')
                    im.verify()
                with Image.open(io.BytesIO(raw)) as im: im.load()
            except (OSError,ValueError,Image.DecompressionBombError) as exc: raise AttachmentError('Obrázek není platný nebo překračuje limit.') from exc
            status='needs_vision'
        else: raise AttachmentError('Podporujeme PDF, TXT, CSV, JSON, MD, DOCX, XLSX, JPG, PNG a WebP.')
        out.append(dict(id=str(uuid.uuid4()),name=name,mime_type=mime,size_bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),
                        status=status,text=text,content=raw))
    return out

def public(item):
    return {k:item[k] for k in ('id','name','mime_type','size_bytes','status')}

def context(items):
    remaining=TEXT_LIMIT
    out=[]
    for item in items:
        text=item.get('text') or ''
        take=text[:remaining];remaining-=len(take)
        out.append({**public(item),'text':take,'context_truncated':len(take)<len(text),
                    'note':'Obrazový obsah nebyl analyzován.' if item['status']=='needs_vision' else ''})
    return out
