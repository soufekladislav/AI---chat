import unittest
from io import BytesIO
from werkzeug.datastructures import FileStorage
from PIL import Image
from pypdf import PdfWriter
import chat_attachments as a

class AttachmentsTests(unittest.TestCase):
    def file(self,name,raw):return FileStorage(stream=BytesIO(raw),filename=name)
    def test_text_and_budget(self):
        files=a.prepare([self.file('test.csv',b'x,y\n1,2'),self.file('test.txt',b'x'*13000)])
        self.assertEqual(files[0]['text'],'x,y\n1,2')
        self.assertEqual(files[1]['status'],'text_truncated')
        self.assertTrue(a.context(files)[1]['context_truncated'])
        self.assertNotIn('content',a.public(files[0]))
    def test_image_only_not_vision(self):
        stream=BytesIO();Image.new('RGB',(16,16)).save(stream,'PNG')
        item=a.prepare([self.file('screen.png',stream.getvalue())])[0]
        self.assertEqual(item['status'],'needs_vision')
        self.assertIsNone(item['text'])
        self.assertNotIn('content',a.context([item])[0])
    def test_reject_invalid(self):
        for name,raw in [('bad.png',b'no'),('bad.pdf',b'no'),('bad.json',b'{'),('evil.html',b'<html>'),('too.txt',b'x'*(a.MAX_FILE+1))]:
            with self.assertRaises(a.AttachmentError):a.prepare([self.file(name,raw)])
    def test_blank_pdf_requires_vision(self):
        stream=BytesIO();writer=PdfWriter();writer.add_blank_page(width=100,height=100);writer.write(stream)
        self.assertEqual(a.prepare([self.file('scan.pdf',stream.getvalue())])[0]['status'],'needs_vision')

    def test_text_pdf_real_extraction(self):
        from pypdf.generic import DictionaryObject,NameObject,DecodedStreamObject
        writer=PdfWriter();page=writer.add_blank_page(width=200,height=200)
        font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})
        page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):font})})
        stream=DecodedStreamObject();stream.set_data(b'BT /F1 12 Tf 10 100 Td (Fresh Chat test) Tj ET')
        page[NameObject('/Contents')]=writer._add_object(stream)
        out=BytesIO();writer.write(out)
        item=a.prepare([self.file('text.pdf',out.getvalue())])[0]
        self.assertEqual(item['status'],'text_extracted')
        self.assertIn('Fresh Chat test',item['text'])

    def test_docx_body_and_table(self):
        from docx import Document
        doc=Document()
        doc.add_paragraph('Fresh Crackers – obchodní plán')
        table=doc.add_table(rows=1,cols=2)
        table.cell(0,0).text='Produkt'
        table.cell(0,1).text='Poradce'
        out=BytesIO();doc.save(out)
        item=a.prepare([self.file('plan.docx',out.getvalue())])[0]
        self.assertEqual(item['status'],'text_extracted')
        self.assertIn('obchodní plán',item['text'])
        self.assertIn('Produkt | Poradce',item['text'])
        self.assertIn('wordprocessingml',item['mime_type'])

    def test_xlsx_multiple_sheets_and_formula(self):
        from openpyxl import Workbook
        wb=Workbook()
        wb.active.title='Tržby'
        wb.active.append(['Produkt',1200,'=B1*2'])
        wb.create_sheet('Náklady').append(['Hosting',200])
        out=BytesIO();wb.save(out)
        item=a.prepare([self.file('rozpocet.xlsx',out.getvalue())])[0]
        self.assertEqual(item['status'],'text_extracted')
        for value in ('Tržby','1200','=B1*2','Náklady','Hosting','200'):
            self.assertIn(value,item['text'])

    def test_xlsx_reports_row_limit(self):
        from openpyxl import Workbook
        wb=Workbook()
        wb.active['A1']='První'
        wb.active['A250']='Mimo limit'
        out=BytesIO();wb.save(out)
        item=a.prepare([self.file('long.xlsx',out.getvalue())])[0]
        self.assertEqual(item['status'],'text_truncated')
        self.assertIn('První',item['text'])
        self.assertNotIn('Mimo limit',item['text'])

    def test_office_invalid_and_expansion(self):
        from zipfile import ZipFile, ZIP_DEFLATED
        for name,raw in [('fake.docx',b'no'),('fake.xlsx',b'PK\x03\x04notzip')]:
            with self.assertRaises(a.AttachmentError):
                a.prepare([self.file(name,raw)])
        out=BytesIO()
        with ZipFile(out,'w',compression=ZIP_DEFLATED) as z:
            z.writestr('huge.xml',b'x'*(25*1024*1024))
        with self.assertRaises(a.AttachmentError):
            a.prepare([self.file('bomb.xlsx',out.getvalue())])
