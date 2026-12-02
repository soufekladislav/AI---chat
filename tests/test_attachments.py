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
