"""Backend contract smoke tests with no real user, DB or provider calls."""
import unittest
from unittest.mock import patch
from pathlib import Path
import tempfile
from datetime import datetime
import os
os.environ.setdefault("CHAT_SESSION_SECRET", "test-only-secret-do-not-use-in-production")
import app as chat

PERSONA={"assistant_name":"Fresh","avatar_key":"partak","greeting":"Ahoj"}
USER={"id":1,"fresh_user_id":11,"display_name":"Test","email":"test@example.test"}

class PreviewTests(unittest.TestCase):
    def setUp(self):
        chat.app.config.update(TESTING=True,SECRET_KEY="test-only-secret")
        self.client=chat.app.test_client()
        with self.client.session_transaction() as sess:
            sess["chat_user_id"]=1
        self.addCleanup(patch.stopall)
        patch("chat_store.user_by_id",return_value=USER).start()
        patch("chat_store.get_persona",return_value=PERSONA).start()
        patch("personality.public",side_effect=lambda p:p).start()
    def test_preview_falls_back_when_build_absent(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(chat,"BASE_DIR",Path(tmp)):
            response=self.client.get("/?ui=assistant")
        self.assertEqual(response.status_code,200)
        self.assertIn(b'/static/chat.js',response.data)
    def test_opt_in_and_explicit_rollback(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(chat,"BASE_DIR",Path(tmp)):
            assets=Path(tmp)/"static"/"fresh-chat-ui"
            assets.mkdir(parents=True)
            for name in ("entry.js","style.css"):
                (assets/name).write_text("test")
            with patch.dict("os.environ",{"FRESH_CHAT_UI":"legacy"}):
                result=self.client.get("/?ui=assistant")
                self.assertEqual(result.status_code,200)
                self.assertIn(b'fresh-chat-config',result.data)
                self.assertIn(b'/static/fresh-chat-ui/entry.js',result.data)
                self.assertIn(b'/static/chat.js',self.client.get("/").data)
            with patch.dict("os.environ",{"FRESH_CHAT_UI":"assistant"}):
                self.assertIn(b'fresh-chat-config',self.client.get("/").data)
                self.assertIn(b'/static/chat.js',self.client.get("/?ui=legacy").data)
    def test_detail_message_has_stable_id(self):
        row={"id":42,"role":"user","content":"hello","meta":None,"created_at":datetime(2026,1,1)}
        with patch("chat_store.get_messages",return_value=[row]),patch("chat_store.conversation_persona",return_value=PERSONA):
            result=self.client.get("/api/conversations/12345678-1234-1234-1234-123456789abc")
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.json["messages"][0]["id"],"42")
    def test_anonymous_cannot_open_chat_api(self):
        client=chat.app.test_client()
        self.assertEqual(client.get("/api/conversations").status_code,401)
    def test_csrf_rejected(self):
        self.assertEqual(self.client.post("/api/conversations").status_code,403)
if __name__=="__main__":
    unittest.main()
