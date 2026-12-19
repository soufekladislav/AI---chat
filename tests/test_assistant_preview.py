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
        patch("chat_tools.chat_flags",return_value={"chat.attachments":True,"chat.memory":True,"chat.share":True}).start()
        patch("chat_store.user_by_id",return_value=USER).start()
        patch("chat_store.get_persona",return_value=PERSONA).start()
        patch("personality.public",side_effect=lambda p:p).start()
    def test_voice_pilot_requires_explicit_fresh_account(self):
        with patch.object(chat,"VOICE_ENABLED",True),patch.object(chat,"VOICE_ALL_FRESH_ACCOUNTS",False),patch.object(chat,"VOICE_PILOT_IDS",frozenset({"11"})):
            self.assertTrue(chat.voice_pilot_allowed(USER))
            self.assertFalse(chat.voice_pilot_allowed({"fresh_user_id":12}))
            self.assertFalse(chat.voice_pilot_allowed({"fresh_user_id":None}))
        with patch.object(chat,"VOICE_ENABLED",True),patch.object(chat,"VOICE_ALL_FRESH_ACCOUNTS",False),patch.object(chat,"VOICE_PILOT_IDS",frozenset()):
            self.assertFalse(chat.voice_pilot_allowed(USER))
            with patch.object(chat.httpx,"Client") as provider:
                self.assertEqual(self.client.get("/api/voice/capabilities").json,{"ok":True,"stt":False,"tts":False})
                with self.client.session_transaction() as sess:sess["csrf"]="test-csrf"
                self.assertEqual(self.client.post("/api/voice/tts",json={},headers={"X-CSRF-Token":"test-csrf"}).status_code,403)
                provider.assert_not_called()

    def test_voice_production_rollout_keeps_identity_boundary(self):
        with patch.object(chat,"VOICE_ENABLED",True),patch.object(chat,"VOICE_ALL_FRESH_ACCOUNTS",True),patch.object(chat,"VOICE_PILOT_IDS",frozenset()),patch.object(chat,"ENGINE_API_KEY","mock-engine-key"):
            self.assertTrue(chat.voice_pilot_allowed(USER))
            self.assertTrue(chat.voice_pilot_allowed({"fresh_user_id":12}))
            for invalid in (None, {}, {"fresh_user_id":None}, {"fresh_user_id":0}, {"fresh_user_id":"bad"}):
                self.assertFalse(chat.voice_pilot_allowed(invalid))
            with self.client.session_transaction() as sess:sess["csrf"]="test-csrf"
            with patch.object(chat.httpx,"Client") as provider:
                engine=provider.return_value.__enter__.return_value
                engine.get.return_value.is_success=True
                engine.get.return_value.json.return_value={"ok":True,"stt":True,"tts":True}
                self.assertEqual(self.client.get("/api/voice/capabilities").json,{"ok":True,"stt":True,"tts":True})
                engine.post.return_value.is_success=False
                engine.post.return_value.status_code=403
                engine.post.return_value.json.return_value={"ok":False}
                result=self.client.post("/api/voice/tts",json={"text":"Ahoj","request_id":"12345678-1234-1234-1234-123456789abc","fresh_user_id":999},headers={"X-CSRF-Token":"test-csrf"})
                self.assertEqual(result.status_code,403)
                self.assertEqual(engine.post.call_args.kwargs["json"]["identity"],{"chat_user_id":1,"fresh_user_id":11,"account_kind":"central"})
            with patch("chat_store.user_by_id",return_value={**USER,"fresh_user_id":None}),patch.object(chat.httpx,"Client") as provider:
                self.assertEqual(self.client.get("/api/voice/capabilities").json,{"ok":True,"stt":False,"tts":False})
                self.assertEqual(self.client.post("/api/voice/tts",json={},headers={"X-CSRF-Token":"test-csrf"}).status_code,403)
                provider.assert_not_called()
        with patch.object(chat,"VOICE_ENABLED",False),patch.object(chat,"VOICE_ALL_FRESH_ACCOUNTS",True):
            self.assertFalse(chat.voice_pilot_allowed(USER))

    def test_missing_build_returns_503(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(chat,"BASE_DIR",Path(tmp)):
            self.assertEqual(self.client.get("/").status_code,503)
    def test_new_ui_only(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(chat,"BASE_DIR",Path(tmp)):
            assets=Path(tmp)/"static"/"fresh-chat-ui"
            assets.mkdir(parents=True)
            for name in ("entry.js","style.css",f"entry-{chat.APP_VERSION}.js",f"style-{chat.APP_VERSION}.css"):
                (assets/name).write_text("test")
            for url in ("/","/?ui=assistant","/?ui=legacy"):
                result=self.client.get(url)
                self.assertEqual(result.status_code,200)
                self.assertIn(b'fresh-chat-config',result.data)
                self.assertNotIn(b'/static/chat.js',result.data)
    def test_replayed_request_never_calls_engine(self):
        with self.client.session_transaction() as sess: sess["csrf"]="test-csrf"
        data={"message":"test","conversation_id":"12345678-1234-1234-1234-123456789abc","request_id":"12345678-1234-1234-1234-123456789abd"}
        with patch("chat_store.conversation_persona",return_value=PERSONA),patch("chat_store.begin_turn",return_value={"state":"completed","response":{"ok":True,"reply":"stored"}}),patch.object(chat,"_engine_request") as engine:
            result=self.client.post("/api/chat",json=data,headers={"X-CSRF-Token":"test-csrf"})
        self.assertEqual(result.json["reply"],"stored")
        engine.assert_not_called()
    def test_busy_or_unknown_request_is_not_replayed(self):
        with self.client.session_transaction() as sess: sess["csrf"]="test-csrf"
        data={"message":"test","conversation_id":"12345678-1234-1234-1234-123456789abc","request_id":"12345678-1234-1234-1234-123456789abd"}
        for state in ("busy","pending","unknown","conflict"):
            with patch("chat_store.conversation_persona",return_value=PERSONA),patch("chat_store.begin_turn",return_value={"state":state}),patch.object(chat,"_engine_request") as engine:
                result=self.client.post("/api/chat",json=data,headers={"X-CSRF-Token":"test-csrf"})
            self.assertEqual(result.status_code,409)
            engine.assert_not_called()
    def test_user_message_claimed_before_engine_and_finished(self):
        with self.client.session_transaction() as sess:sess["csrf"]="test-csrf"
        data={"message":"test","conversation_id":"12345678-1234-1234-1234-123456789abc","request_id":"12345678-1234-1234-1234-123456789abd"}
        order=[]
        def claim(*args,**kwargs):
            order.append("claim")
            return {"state":"claimed","history":[]}
        def run(*args,**kwargs):
            self.assertEqual(order,["claim"])
            from chat_dialogue import DIALOGUE_POLICY
            self.assertTrue(args[2].startswith(DIALOGUE_POLICY))
            order.append("engine")
            return {"output":"test reply","provider":"mock","model":"test"}
        def finish(*args,**kwargs):order.append("finish")
        with patch("chat_store.conversation_persona",return_value=PERSONA),patch("chat_store.begin_turn",side_effect=claim),patch("chat_store.relevant_notes",return_value=[]),patch("personality.system_instruction",side_effect=lambda base,persona:base),patch.object(chat,"_engine_request",side_effect=run),patch("chat_store.finish_turn",side_effect=finish):
            result=self.client.post("/api/chat",json=data,headers={"X-CSRF-Token":"test-csrf"})
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.json["reply"],"test reply")
        self.assertEqual(order,["claim","engine","finish"])
    def test_failed_call_records_unknown(self):
        with self.client.session_transaction() as sess:sess["csrf"]="test-csrf"
        data={"message":"test","conversation_id":"12345678-1234-1234-1234-123456789abc","request_id":"12345678-1234-1234-1234-123456789abd"}
        with patch("chat_store.conversation_persona",return_value=PERSONA),patch("chat_store.begin_turn",return_value={"state":"claimed","history":[]}),patch("chat_store.relevant_notes",return_value=[]),patch("personality.system_instruction",return_value="test"),patch.object(chat,"_engine_request",side_effect=TimeoutError),patch("chat_store.mark_turn_unknown") as unknown:
            result=self.client.post("/api/chat",json=data,headers={"X-CSRF-Token":"test-csrf"})
        self.assertEqual(result.status_code,502)
        unknown.assert_called_once_with(1,data["conversation_id"],data["request_id"])
    def test_multipart_passes_real_text_as_data(self):
        from io import BytesIO
        with self.client.session_transaction() as sess:sess["csrf"]="test-csrf"
        data={"message":"analyzuj","conversation_id":"12345678-1234-1234-1234-123456789abc","request_id":"12345678-1234-1234-1234-123456789abd","attachments":(BytesIO(b"Revenue 42"),"data.txt")}
        with patch("chat_store.conversation_persona",return_value=PERSONA),patch("chat_store.begin_turn",return_value={"state":"claimed","history":[]}) as begin,patch("chat_store.relevant_notes",return_value=[]),patch("personality.system_instruction",return_value="test"),patch.object(chat,"_engine_request",return_value={"output":"test reply"}) as engine,patch("chat_store.finish_turn"):
            result=self.client.post("/api/chat",data=data,headers={"X-CSRF-Token":"test-csrf"},content_type="multipart/form-data")
        self.assertEqual(result.status_code,200)
        self.assertEqual(begin.call_args.kwargs['attachments'][0]['text'],'Revenue 42')
        self.assertEqual(engine.call_args.kwargs['attachments'][0]['text'],'Revenue 42')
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
