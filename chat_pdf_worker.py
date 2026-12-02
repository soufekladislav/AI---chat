"""One-shot bounded PDF extraction subprocess; no network, writes or provider calls."""
import json
import sys
import io
import resource
resource.setrlimit(resource.RLIMIT_AS,(384*1024*1024,384*1024*1024))
resource.setrlimit(resource.RLIMIT_CPU,(8,9))
from pypdf import PdfReader

def main():
    raw=sys.stdin.buffer.read(2*1024*1024+1)
    if len(raw)>2*1024*1024: return {'status':'extract_error'}
    reader=PdfReader(io.BytesIO(raw),strict=False)
    if reader.is_encrypted:return {'status':'encrypted_pdf'}
    parts=[];count=0;limit=12000;partial=False
    pages=len(reader.pages)
    for i in range(min(pages,20)):
        try: text=reader.pages[i].extract_text() or ''
        except Exception:
            partial=True
            continue
        if not text.strip():partial=True;continue
        chunk=f'[Strana {i+1}]\n'+text
        parts.append(chunk[:max(0,limit-count)])
        count+=len(chunk)+2
        if count>=limit:
            partial=True
            break
    text='\n\n'.join(parts)[:limit]
    return {'status':('text_truncated' if partial or pages>20 else 'text_extracted') if text.strip() else 'needs_vision','text':text or None}
try: print(json.dumps(main(),ensure_ascii=False))
except Exception: print(json.dumps({'status':'extract_error'}))
