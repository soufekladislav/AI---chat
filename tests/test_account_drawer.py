import os,unittest,tempfile
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault("CHAT_SESSION_SECRET","test-only-secret-do-not-use-in-production")
import app as chat
import personality
PERSONA=personality.validate({"assistant_name":"Test Fresh","preset":"strateg"})
USER={"id":1,"fresh_user_id":11,"display_name":"Test","email":"private@example.test","role":"user"}
CID="12345678-1234-1234-1234-123456789abc"
RID="12345678-1234-1234-1234-123456789abd"

class AccountDrawerTests(unittest.TestCase):
    def setUp(self):
        chat.app.config.update(TESTING=True)
        self.client=chat.app.test_client()
        self.addCleanup(patch.stopall)
        patch("chat_tools.chat_flags",return_value={"chat.attachments":True,"chat.memory":True,"chat.share":True}).start()
        patch("chat_store.user_by_id",return_value=USER).start()
        patch("chat_store.get_persona",return_value=PERSONA).start()
        patch("chat_store.list_explicit_notes",return_value=[]).start()
        patch("chat_news.preferences",return_value={"categories":[],"foreign":True,"regions":""}).start()
        with self.client.session_transaction() as s:s.update(chat_user_id=1,csrf="test-csrf")
    def test_account_pages_and_no_recursive_drawer(self):
        for page,label in [("personality","personality"),("profile","profile"),("memory","memory")]:
            result=self.client.get("/account/"+page)
            self.assertEqual(result.status_code,200)
            self.assertIn(b"fresh-account-drawer-config",result.data)
            self.assertIn(('"page": "'+label+'"').encode(),result.data)
        with tempfile.TemporaryDirectory() as tmp,patch.object(chat,"BASE_DIR",Path(tmp)):
            assets=Path(tmp)/"static"/"fresh-chat-ui";assets.mkdir(parents=True)
            for name in (f"entry-{chat.APP_VERSION}.js",f"style-{chat.APP_VERSION}.css"):(assets/name).write_text("test")
            result=self.client.get("/account/chat-panel?page=personality")
            self.assertEqual(result.status_code,200)
            self.assertIn(b'"localPage": "personality"',result.data)
            self.assertNotIn(b"fresh-account-drawer-config",result.data)
            self.assertEqual(result.headers["X-Frame-Options"],"SAMEORIGIN")
            self.assertEqual(result.headers["Cache-Control"],"no-store")
    def test_auth_and_allowlist(self):
        self.assertEqual(self.client.get("/account/chat-panel?page=unknown").status_code,403)
        self.assertEqual(self.client.get("/account/chat-panel?page=admin").status_code,403)
        self.assertEqual(chat.app.test_client().get("/account/chat-panel?page=profile").status_code,401)
        self.assertNotIn(b"fresh-account-drawer-config",chat.app.test_client().get("/account/login").data)
    def test_context_is_current_server_data_not_browser_payload(self):
        data={"message":"Co je nastaveno?","conversation_id":CID,"request_id":RID,"application_context":{"secret":"fake"}}
        with patch("chat_store.conversation_persona",return_value=PERSONA),patch("chat_store.begin_turn",return_value={"state":"claimed","history":[]}) as begin,patch("chat_store.relevant_notes",return_value=[]),patch("chat_store.finish_turn"),patch.object(chat,"_engine_request",return_value={"output":"test"}) as engine:
            result=self.client.post("/api/chat",json=data,headers={"X-CSRF-Token":"test-csrf","X-Fresh-Chat-Page":"personality"})
            self.assertEqual(result.status_code,200)
            ctx=engine.call_args.kwargs["application_context"]
            self.assertEqual(ctx["scope_snapshot"]["saved_personality"]["assistant_name"],"Test Fresh")
            self.assertNotIn("secret",ctx)
            self.assertEqual(begin.call_args.kwargs["scope"],"")
            self.assertEqual(begin.call_args.kwargs["page_context_key"],"personality")
    def test_memory_count_and_profile_minimized(self):
        with chat.app.test_request_context():
            chat.g.user=USER
            with patch("chat_store.fetchone",return_value={"n":7}) as query:
                ctx=chat.local_page_context("memory",PERSONA)
                self.assertEqual(ctx["scope_snapshot"]["saved_note_count"],7)
                self.assertEqual(query.call_args.args[1],(1,))
            ctx=chat.local_page_context("profile",PERSONA)
            self.assertNotIn("email",ctx["scope_snapshot"])
            self.assertEqual(ctx["scope_snapshot"]["display_name"],"Test")
    def test_forged_page_and_csrf_rejected_before_claim(self):
        data={"message":"test","conversation_id":CID,"request_id":RID}
        with patch("chat_store.begin_turn") as claim,patch.object(chat,"_engine_request") as engine:
            for headers in [{"X-CSRF-Token":"test-csrf","X-Fresh-Chat-Page":"admin"},{"X-CSRF-Token":"test-csrf","X-Fresh-Chat-Page":"wrong"},{"X-Fresh-Chat-Page":"profile"}]:
                self.assertEqual(self.client.post("/api/chat",json=data,headers=headers).status_code,403)
            claim.assert_not_called();engine.assert_not_called()
    def test_missing_persona_does_not_redirect_inside_frame(self):
        with patch("chat_store.get_persona",return_value=None):
            result=self.client.get("/account/chat-panel?page=personality")
            self.assertEqual(result.status_code,409)
            self.assertNotIn(b"fresh-account-drawer-config",result.data)

    def test_panel_multipart_and_followup_share_history(self):
        from io import BytesIO
        previous={"id":"old","name":"old.txt","mime_type":"text/plain","size_bytes":3,"status":"text_extracted","text":"old"}
        with patch("chat_store.conversation_persona",return_value=PERSONA),patch("chat_store.begin_turn",return_value={"state":"claimed","history":[],"previous_attachments":[previous]}) as begin,patch("chat_store.relevant_notes",return_value=[]),patch("chat_store.finish_turn"),patch.object(chat,"_engine_request",return_value={"output":"test"}) as engine:
            headers={"X-CSRF-Token":"test-csrf","X-Fresh-Chat-Page":"profile"}
            data={"message":"Zpracuj soubor","conversation_id":CID,"request_id":RID,"attachments":(BytesIO(b"Fresh panel 42"),"panel.txt")}
            result=self.client.post("/api/chat",data=data,headers=headers,content_type="multipart/form-data")
            self.assertEqual(result.status_code,200)
            self.assertEqual(begin.call_args.kwargs["scope"],"")
            self.assertEqual(begin.call_args.kwargs["attachments"][0]["text"],"Fresh panel 42")
            self.assertEqual([a["text"] for a in engine.call_args.kwargs["attachments"]],["Fresh panel 42","old"])
            result=self.client.post("/api/chat",json={"message":"Co bylo v souboru?","conversation_id":CID,"request_id":RID},headers={"X-CSRF-Token":"test-csrf"})
            self.assertEqual(result.status_code,200)
            self.assertEqual(begin.call_args.kwargs["attachments"],[])
            self.assertEqual(engine.call_args.kwargs["attachments"],[previous])

    def test_news_and_install_have_shared_drawer(self):
        with patch("chat_news.sources",return_value=[]),patch("chat_news._favorite_keys",return_value=set()):
            for path,page in (("/news","news"),("/news/article","news"),("/install","general")):
                response=self.client.get(path)
                self.assertEqual(response.status_code,200)
                self.assertIn(b"fresh-account-drawer-config",response.data)
                self.assertIn(('"page": "'+page+'"').encode(),response.data)
                self.assertIn(b"data-account-credit",response.data)
                self.assertIn(b"data-fresh-feedback",response.data)

    def test_news_categories_in_sidebar_and_shared_toolbar(self):
        with patch("chat_news.sources",return_value=[]),patch("chat_news._favorite_keys",return_value=set()),patch("chat_news.preferences",return_value={"categories":["Sport","Technologie"],"foreign":True,"regions":""}):
            response=self.client.get("/news?category=Sport")
            self.assertEqual(response.status_code,200)
            self.assertIn(b"app-navigation.css",response.data)
            self.assertIn(b"news-app-topbar",response.data)
            self.assertIn(b"fc-app-version",response.data)
            self.assertIn(b'class="fc-app-tool fc-notice-bell"',response.data)
            self.assertNotIn(b'class="fc-notice-nav"',response.data)
            self.assertIn(b'class="fc-app-category" href="/news?category=Sport" aria-current="page"',response.data)
            self.assertNotIn(b'aria-label="T\xc3\xa9mata"',response.data)
            self.assertNotIn(b'fc-app-category" href="/news?category=Kultura"',response.data)

    def test_profile_hides_technical_retry(self):
        with patch.dict(os.environ,{"FRESH_CHAT_UNIFIED_ACCOUNTS":"true"}),patch("chat_news.preferences",return_value={"categories":[],"foreign":True,"regions":""}),patch("chat_auth.credit_summary",return_value=None):
            response=self.client.get("/account/profile")
            self.assertEqual(response.status_code,200)
            self.assertNotIn(b"/account/engine/retry",response.data)
            self.assertNotIn(b"news-app-topbar",response.data)

    def test_mobile_navigation_uses_single_sidebar(self):
        with patch("chat_news.sources",return_value=[]),patch("chat_news._favorite_keys",return_value=set()),patch("chat_news.preferences",return_value={"categories":["Sport","Technologie"],"foreign":True,"regions":""}):
            for path in ("/news","/account/profile","/account/personality","/account/memory"):
                response=self.client.get(path)
                self.assertEqual(response.status_code,200,path)
                self.assertEqual(response.data.count(b'id="account-sidebar"'),1,path)
                self.assertEqual(response.data.count(b'data-account-menu-open'),1,path)
                self.assertEqual(response.data.count(b'data-account-credit'),1,path)
                self.assertIn(b"account-navigation.js",response.data,path)
                self.assertNotIn(b'<details class="account-menu">',response.data,path)
