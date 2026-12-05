import os,unittest
from unittest.mock import patch,MagicMock
os.environ.setdefault("CHAT_SESSION_SECRET","test-only-secret-do-not-use-in-production")
import app as chat

class FeedbackTests(unittest.TestCase):
    def setUp(self):
        self.client=chat.app.test_client()
        with self.client.session_transaction() as s:s.update(chat_user_id=1,csrf="test-csrf")
        self.user={"id":1,"role":"user","display_name":"Tester","email":"test@example.test"}
    def test_submit_and_admin_boundary(self):
        with patch("chat_store.user_by_id",return_value=self.user),patch("chat_store.auth_attempt",return_value=True),patch("chat_store.transaction") as db:
            cur=db.return_value.__enter__.return_value
            data={"category":"bug","message":"Testovací chyba","user_id":999}
            self.assertEqual(self.client.post("/api/feedback",json=data).status_code,403)
            self.assertEqual(self.client.post("/api/feedback",json=data,headers={"X-CSRF-Token":"test-csrf"}).status_code,200)
            self.assertEqual(cur.execute.call_args.args[1],(1,"bug","Testovací chyba"))
            self.assertEqual(self.client.get("/admin/feedback").status_code,403)
    def test_admin_feedback_and_escape(self):
        with patch("chat_store.user_by_id",return_value=dict(self.user,role="admin")),patch("chat_store.fetchall",return_value=[{"id":1,"category":"bug","message":"<script>alert(1)</script>","status":"new","display_name":"Tester","email":"test@example.test","created_at":"2026-12-05"}]):
            result=self.client.get("/admin/feedback")
            self.assertEqual(result.status_code,200)
            self.assertIn(b"&lt;script&gt;",result.data)
