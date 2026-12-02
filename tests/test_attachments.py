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
