"""Role-gated dashboard, mobile account navigation and preserved advisor routes."""
import os,unittest
from datetime import datetime
from unittest.mock import patch
os.environ.setdefault("CHAT_SESSION_SECRET","test-only-secret-do-not-use-in-production")
import app as chat
USER={"id":1,"fresh_user_id":11,"display_name":"Test","email":"test@example.test","role":"user","is_active":1}
STATS={"users_total":3,"users_active":2,"conversations_total":7,"sites_total":2,"sites_active":1,"advisor_today":4,"advisor_unconfirmed":1}
class SuperadminTests(unittest.TestCase):
    def setUp(self):
        self.client=chat.app.test_client()
        with self.client.session_transaction() as s:s.update(chat_user_id=1,csrf="test-csrf")
    def test_no_admin_access_for_regular_user(self):
        with patch("chat_store.user_by_id",return_value=USER),patch("chat_store.fetchone") as query,patch("chat_store.fetchall") as rows:
            for path in ("/admin","/admin/users","/admin/advisors","/admin/advisors/plugin","/admin/advisors/update","/admin/features"):
                self.assertEqual(self.client.get(path).status_code,403)
            query.assert_not_called();rows.assert_not_called()
        with patch("chat_store.user_by_id",return_value=USER):
            page=self.client.get("/account/profile")
            self.assertEqual(page.status_code,200)
            self.assertNotIn(b'href="/admin"',page.data)
            self.assertNotIn(b'href="/admin/advisors"',page.data)
    def test_dashboard_uses_only_counts_and_links_to_all_admin_modules(self):
        admin=dict(USER,role="admin")
        with patch("chat_store.user_by_id",return_value=admin),patch("chat_store.fetchone",return_value=STATS) as query:
            response=self.client.get("/admin")
        self.assertEqual(response.status_code,200)
        for link in ("/admin/users","/admin/advisors","/admin/advisors/plugin","/admin/advisors/update","/admin/features","/health","/ready","https://aiengine.freshcrackers.cz/admin/diagnostics"):
            self.assertIn(('href="'+link+'"').encode(),response.data)
        self.assertNotIn(b'href="/fresh-manifest.json"',response.data)
        self.assertIn(b"fresh-account-drawer-config",response.data)
        self.assertIn(b'<strong>7</strong>',response.data)
        self.assertEqual(query.call_count,1)
        self.assertNotIn("SELECT *",query.call_args.args[0])
    def test_mobile_user_rows_and_advisor_settings(self):
        admin=dict(USER,role="admin")
        site={"id":"12345678-1234-1234-1234-123456789abc","name":"Web","origin":"https://example.test","enabled":1,"today":2,"runs":5,"uncertain":1,"known_cost":1000,"installation_id":"test","last_seen":None,"guest_limit":5,"member_limit":30,"daily_limit":50,"monthly_limit":500,"max_cost_microusd":20000}
        with patch("chat_store.user_by_id",return_value=admin),patch("chat_store.fetchall",return_value=[dict(USER,conversation_count=3,created_at=datetime(2026,1,1))]):
            page=self.client.get("/admin/users")
            self.assertEqual(page.status_code,200)
            self.assertIn(b'account-user-row',page.data)
            self.assertIn(b'href="/admin/users/1"',page.data)
            self.assertEqual(page.data.count(b'id="account-sidebar"'),1)
            self.assertIn(b'data-account-menu-open',page.data)
            self.assertIn(b'data-account-menu-close',page.data)
            self.assertIn(b'account-navigation.js',page.data)
            self.assertNotIn(b'<details class="account-menu">',page.data)
        with patch("chat_store.user_by_id",return_value=admin),patch("chat_store.fetchall",side_effect=lambda sql,*args: [] if "chat_tool_settings" in sql else [site]):
            page=self.client.get("/admin/advisors")
            self.assertEqual(page.status_code,200)
            self.assertIn(b'fresh-account-drawer-config',page.data)
            for name in ("guest_limit","member_limit","daily_limit","monthly_limit","max_cost_microusd","enabled"):
                self.assertIn(('name="'+name+'"').encode(),page.data)
    def test_live_credit_overview_and_detail(self):
        admin=dict(USER,role="admin")
        rows=[dict(USER,id=3,fresh_user_id=632,conversation_count=3,created_at=datetime(2026,1,1)),
              dict(USER,id=4,fresh_user_id=71,conversation_count=1,created_at=datetime(2026,1,1)),
              dict(USER,id=5,fresh_user_id=None,conversation_count=0,created_at=datetime(2026,1,1))]
        credit={"state":"ready","credits":100.0,"credit_price_czk":.10,"billing_enabled":True,
                "activity":[{"date":"2026-12-15T10:00:00","type":"promo_manual","credits":100}]}
        usage={"3":{"credits":1.25,"jobs":2,"cost_usd":.01,"cost_czk":.2,"missing_fx":False,"input_tokens":10,"output_tokens":20,"unbilled":0}}
        with patch("chat_store.user_by_id",return_value=admin),patch("chat_store.fetchall",return_value=rows),patch("chat_auth.engine_usage",return_value=usage),patch("chat_auth.credit_summary",side_effect=lambda u,**kw: credit if u["id"]==3 else {"state":"unavailable"}) as read:
            page=self.client.get("/admin/users")
            self.assertEqual(page.status_code,200)
            self.assertIn(b"100.00 kr.",page.data)
            self.assertIn(b"1.25 kr.",page.data)
            self.assertIn("Účtování aktivní".encode(),page.data)
            self.assertIn("Engine nedostupný".encode(),page.data)
            self.assertIn("Nepropojeno s Engine".encode(),page.data)
            self.assertIn("no-store",page.headers["Cache-Control"])
            self.assertEqual(read.call_count,2)
            self.assertTrue(all(call.kwargs["admin_view"] for call in read.call_args_list))
            with patch("chat_store.fetchone",side_effect=[rows[0],{"n":3}]):
                detail=self.client.get("/admin/users/3")
                self.assertEqual(detail.status_code,200)
                self.assertIn(b"+100.0000 kr.",detail.data)
                self.assertIn(b"Promo kredit",detail.data)
                self.assertIn(b"1.25 kr.",detail.data)
                self.assertIn("no-store",detail.headers["Cache-Control"])
    def test_credit_overview_paginates_before_live_queries(self):
        admin=dict(USER,role="admin")
        rows=[dict(USER,id=i,conversation_count=0,created_at=datetime(2026,1,1)) for i in range(1,14)]
        with patch("chat_store.user_by_id",return_value=admin),patch("chat_store.fetchall",return_value=rows) as query,patch("chat_auth.engine_usage",return_value=None),patch("chat_auth.admin_credit_summary",return_value={"state":"unavailable"}) as read:
            response=self.client.get("/admin/users?page=2")
            self.assertEqual(response.status_code,200)
            self.assertEqual(query.call_args.args[1],(13,12))
            self.assertEqual(read.call_count,12)
            self.assertIn(b"/admin/users?page=3",response.data)
    def test_admin_navigation_is_in_admin_only(self):
        with patch("chat_store.user_by_id",return_value=dict(USER,role="admin")):
            page=self.client.get("/account/profile")
            self.assertIn(b'href="/admin"',page.data)
            self.assertNotIn(b'href="/admin/advisors"',page.data)
    def test_guest_redirects(self):
        guest=chat.app.test_client()
        for path in ("/admin","/admin/users","/admin/advisors"):
            self.assertEqual(guest.get(path).status_code,302)


def test_features_page_and_control_contract():
    client=chat.app.test_client()
    with client.session_transaction() as session: session.update(chat_user_id=1,csrf="test-csrf")
    admin=dict(USER,role="admin")
    cfg={"sites":[],"web_enabled":True,"advisor_shared":False}
    with patch("chat_store.user_by_id",return_value=admin),patch("chat_store.fetchall",return_value=[]),patch("chat_search.settings",return_value=cfg),patch("chat_search.engine_search_available",return_value=True):
        page=client.get("/admin/features")
        assert page.status_code==200
        assert "Dosud nedokončené funkce".encode() in page.data
        assert b'name="code" value="chat.vision"' not in page.data
        assert b'name="code" value="web_enabled"' in page.data
        with patch("chat_search.set_search_flag") as switch:
            assert client.post("/admin/features",data={"code":"web_enabled","enabled":"0"}).status_code==403
            switch.assert_not_called()
            assert client.post("/admin/features",data={"code":"web_enabled","enabled":"0","csrf":"test-csrf"}).status_code==302
            switch.assert_called_once_with("web_enabled",False)
        with patch("chat_store.transaction") as transaction:
            result=client.post("/admin/features",data={"code":"chat.vision","enabled":"1","csrf":"test-csrf"})
            assert result.status_code==400
            transaction.assert_not_called()
            assert client.post("/admin/features",data={"code":"chat.memory","enabled":"0","csrf":"test-csrf"}).status_code==302
            cursor=transaction.return_value.__enter__.return_value
            assert cursor.execute.call_args.args[1]==("chat","chat.memory",0)

def test_disabled_features_block_runtime_and_do_not_delete_data():
    from io import BytesIO
    client=chat.app.test_client()
    with client.session_transaction() as session: session.update(chat_user_id=1,csrf="test-csrf")
    with patch("chat_store.user_by_id",return_value=USER),patch("chat_tools.chat_flags",return_value={"chat.attachments":False,"chat.memory":False,"chat.share":False}),patch("chat_store.begin_turn") as claim,patch("chat_store.create_conversation_share") as create,patch("chat_store.read_conversation_share") as read:
        headers={"X-CSRF-Token":"test-csrf"}
        response=client.post("/api/chat",data={"message":"Přečti PDF","attachments":(BytesIO(b"data"),"test.txt")},headers=headers,content_type="multipart/form-data")
        assert response.status_code==403
        claim.assert_not_called()
        response=client.post("/api/conversations/12345678-1234-1234-1234-123456789abc/share",json={"confirmed":True},headers=headers)
        assert response.status_code==403
        create.assert_not_called()
        assert client.get("/share/private-token").status_code==404
        read.assert_not_called()


class ProductFeatureTests(unittest.TestCase):
    def test_registry_permissions_and_control(self):
        test_features_page_and_control_contract()
    def test_runtime_enforcement(self):
        test_disabled_features_block_runtime_and_do_not_delete_data()
