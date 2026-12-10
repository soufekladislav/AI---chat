import os,unittest
from unittest.mock import patch
os.environ.setdefault("CHAT_SESSION_SECRET","test-only-secret-do-not-use-in-production")
import chat_tools as t
import app as chat
class ToolTests(unittest.TestCase):
    def test_catalog_planned_not_toggleable(self):
        self.assertFalse(t.controllable("app:ema","mail.search"))
        self.assertTrue(t.controllable("app:ema","ema.tasks.list"))
        self.assertFalse(t.controllable("advisor","ema.tasks.list"))
        with patch("chat_store.transaction") as db:
            with self.assertRaises(ValueError):t.change("app:ema","mail.search",True)
            db.assert_not_called()
    def test_snapshot_and_allowlist(self):
        with patch.object(t,"disabled",return_value={("app:ema","ema.tasks.list"),("app:ema","ema.tasks.complete")}):
            ctx=t.apply_policy({"app_code":"ema","scope_snapshot":{"open_tasks":[1],"open_tasks_count":1,"tasks_truncated":False,"projects":[2]}})
        self.assertNotIn("open_tasks",ctx["scope_snapshot"])
        self.assertEqual(ctx["scope_snapshot"]["projects"],[2])
        self.assertNotIn("ema.tasks.complete",ctx["enabled_tools"])
        self.assertIn("navigate",ctx["enabled_tools"])
    def test_admin_only_and_csrf(self):
        client=chat.app.test_client()
        self.assertIn(client.post("/admin/apps/tools",data={}).status_code,(302,303))
        with client.session_transaction() as s:s.update(chat_user_id=1,csrf="test-csrf")
        with patch("chat_store.user_by_id",return_value={"id":1,"role":"admin","is_active":1}),patch.object(t,"change") as change:
            self.assertEqual(client.post("/admin/apps/tools",data={"scope":"app:ema","tool_code":"ema.tasks.list","enabled":"0"}).status_code,403)
            self.assertEqual(client.post("/admin/apps/tools",data={"csrf":"test-csrf","scope":"app:ema","tool_code":"mail.search","enabled":"1"}).status_code,400)
            self.assertEqual(client.post("/admin/apps/tools",data={"csrf":"test-csrf","scope":"app:ema","tool_code":"ema.tasks.list","enabled":"0"}).status_code,303)
            change.assert_called_once_with("app:ema","ema.tasks.list",False)

    def test_sections_and_old_links(self):
        client=chat.app.test_client()
        with client.session_transaction() as s:s.update(chat_user_id=1,csrf="test-csrf")
        admin={"id":1,"role":"admin","is_active":1,"email":"admin@example.test","display_name":"Admin"}
        with patch("chat_store.user_by_id",return_value=admin),patch("chat_store.fetchall",return_value=[]):
            apps=client.get("/admin/apps")
            self.assertEqual(apps.status_code,200)
            self.assertIn(b"ema.tasks.list",apps.data)
            self.assertNotIn(b"advisor.web_search",apps.data)
            self.assertIn(b"/admin/apps/pair",apps.data)
            sites=client.get("/admin/advisors")
            self.assertEqual(sites.status_code,200)
            self.assertIn(b"advisor.web_search",sites.data)
            self.assertNotIn(b"ema.tasks.list",sites.data)
            self.assertIn(b"/admin/advisors/pair",sites.data)
            self.assertEqual(client.get("/admin/apps?tab=advisor").headers["Location"],"/admin/advisors#tools")
