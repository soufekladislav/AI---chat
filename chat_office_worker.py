"""Isolated, bounded read-only extraction of ordinary DOCX/XLSX packages."""
import io
import json
import resource
import sys
import zipfile

resource.setrlimit(resource.RLIMIT_AS, (384*1024*1024, 384*1024*1024))
resource.setrlimit(resource.RLIMIT_CPU, (8, 9))
from defusedxml.ElementTree import fromstring

MAX_RAW = 2*1024*1024
MAX_EXPANDED = 24*1024*1024
MAX_MEMBERS = 1000
LIMIT = 12000
MAX_SHEETS = 20
MAX_ROWS = 200
MAX_COLS = 50

class InvalidOffice(ValueError):
    pass

def validate(raw, kind):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        members = archive.infolist()
        names = {m.filename for m in members}
        if len(names) != len(members) or len(members) > MAX_MEMBERS:
            raise InvalidOffice()
        if sum(m.file_size for m in members) > MAX_EXPANDED:
            raise InvalidOffice()
        required = {'[Content_Types].xml', '_rels/.rels',
                    'word/document.xml' if kind == 'docx' else 'xl/workbook.xml'}
        if not required <= names:
            raise InvalidOffice()
        for member in members:
            name = member.filename
            lower = name.lower()
            if (member.flag_bits & 1 or name.startswith('/') or '\\' in name
                    or '..' in name.split('/') or 'vbaproject' in lower
                    or '/activex/' in lower or '/embeddings/' in lower):
                raise InvalidOffice()
            # Parse XML with DTD/entities/external resolution forbidden before
            # passing the archive to the Office reader. No archive is extracted.
            if lower.endswith(('.xml', '.rels')):
                fromstring(archive.read(member), forbid_dtd=True,
                           forbid_entities=True, forbid_external=True)
        root = fromstring(archive.read('[Content_Types].xml'), forbid_dtd=True)
        expected = ('application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml'
                    if kind == 'docx' else
                    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml')
        part = '/word/document.xml' if kind == 'docx' else '/xl/workbook.xml'
        if not any(n.get('PartName') == part and n.get('ContentType') == expected
                   for n in root):
            raise InvalidOffice()
        if any('macroenabled' in n.get('ContentType', '').lower() for n in root):
            raise InvalidOffice()
        return names

class Output:
    def __init__(self):
        self.parts = []
        self.length = 0
        self.partial = False
        self.has_content = False

    def add(self, text, content=True):
        if not text.strip():
            return
        if content:
            self.has_content = True
        available = LIMIT - self.length
        chunk = text + '\n'
        if len(chunk) > available:
            self.partial = True
        if available > 0:
            self.parts.append(chunk[:available])
            self.length += min(len(chunk), available)

    def result(self):
        if not self.has_content:
            return {'status': 'extract_error' if self.partial else 'empty'}
        return {'status': 'text_truncated' if self.partial else 'text_extracted',
                'text': ''.join(self.parts).rstrip()}

def docx_text(raw, names):
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    doc = Document(io.BytesIO(raw))
    out = Output()
    # Body paragraphs and tables only. Report other content as omitted.
    if any(n.startswith(('word/media/', 'word/header', 'word/footer',
                         'word/footnotes', 'word/endnotes', 'word/comments'))
           for n in names):
        out.partial = True
    for block in doc.iter_inner_content():
        if isinstance(block, Paragraph):
            out.add(block.text)
        elif isinstance(block, Table):
            out.add('[Tabulka]', content=False)
            for row in block.rows:
                out.add(' | '.join(cell.text for cell in row.cells))
                if any(cell.tables for cell in row.cells):
                    out.partial = True
                if out.length >= LIMIT:
                    out.partial = True
                    break
        if out.length >= LIMIT:
            out.partial = True
            break
    return out.result()

def xlsx_text(raw, names):
    from openpyxl import load_workbook
    book = load_workbook(io.BytesIO(raw), read_only=True, data_only=False,
                         keep_links=False, keep_vba=False)
    out = Output()
    try:
        if len(book.worksheets) > MAX_SHEETS or len(book.worksheets) != len(book.sheetnames):
            out.partial = True
        if any(n.startswith(('xl/drawings/', 'xl/charts/', 'xl/externalLinks/',
                             'xl/pivotTables/', 'xl/comments'))
               for n in names):
            out.partial = True
        out.add('[Hodnoty buněk a vzorce jako text; vzorce se nepřepočítávají.]', content=False)
        for sheet in book.worksheets[:MAX_SHEETS]:
            out.add('[List: '+sheet.title+']', content=False)
            if (sheet.max_row is None or sheet.max_column is None or
                sheet.max_row > MAX_ROWS or sheet.max_column > MAX_COLS):
                out.partial = True
            # Reset dimensions so incorrect metadata cannot hide in-range cells.
            sheet.reset_dimensions()
            for row_no, row in enumerate(sheet.iter_rows(min_row=1, max_row=MAX_ROWS+1,
                                                         min_col=1, max_col=MAX_COLS+1,
                                                         values_only=True), 1):
                if row_no > MAX_ROWS:
                    if any(v is not None for v in row):
                        out.partial = True
                    break
                if row[-1] is not None:
                    out.partial = True
                values = [str(v) if v is not None else '' for v in row[:MAX_COLS]]
                if any(values):
                    out.add(f'[Řádek {row_no}] '+' | '.join(values).rstrip(' |'))
                if out.length >= LIMIT:
                    out.partial = True
                    break
            if out.length >= LIMIT:
                break
        return out.result()
    finally:
        book.close()

def main():
    raw = sys.stdin.buffer.read(MAX_RAW+1)
    kind = sys.argv[1]
    if len(raw) > MAX_RAW or kind not in ('docx', 'xlsx'):
        raise InvalidOffice()
    try:
        names = validate(raw, kind)
    except Exception:
        return {'status': 'invalid_office'}
    return docx_text(raw, names) if kind == 'docx' else xlsx_text(raw, names)

if __name__ == '__main__':
    try:
        print(json.dumps(main(), ensure_ascii=False))
    except Exception:
        print(json.dumps({'status': 'extract_error'}))
