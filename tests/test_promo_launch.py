import os
import unittest
from datetime import datetime,timezone
from unittest.mock import patch,MagicMock
os.environ.setdefault("CHAT_SESSION_SECRET","test-only-secret-do-not-use-in-production")
import app as chat
import chat_auth as auth

class PromoLaunchTests(unittest.TestCase):
    def test_banner_gate(self):
        chat.app.config.update(TESTING=True)
        client=chat.app.test_client()
        with patch.dict(os.environ,{"FRESH_CHAT_UNIFIED_ACCOUNTS":"true","FRESH_CHAT_WELCOME_ENABLED":"true"}):
            self.assertIn(b"100 kredit",client.get("/account/login").data)
        with patch.dict(os.environ,{"FRESH_CHAT_WELCOME_ENABLED":"false"}):
            self.assertNotIn(b"100 kredit",client.get("/account/login").data)
    def test_timestamp_only_from_server(self):
        with patch.dict(os.environ,{"FRESH_CHAT_UNIFIED_ACCOUNTS":"true","FRESH_CHAT_WELCOME_ENABLED":"true"}):
            self.assertEqual(auth.welcome_payload({"created_at":datetime(2026,12,11,20,0)}),{"chat_created_at":"2026-12-11T20:00:00+00:00"})
            self.assertEqual(auth.welcome_payload({"created_at":"invalid"}),{})
    def test_migration_preserves_welcome_timestamp(self):
        row={"id":3,"fresh_user_id":4,"created_at":datetime(2026,12,12,9,0)}
        with patch("chat_store.fetchall",return_value=[row]) as query,patch("chat_auth.engine_bootstrap",return_value="linked") as bootstrap:
            result=chat.app.test_cli_runner().invoke(args=["account","migrate-engine-accounts","--apply"])
            self.assertEqual(result.exit_code,0,result.output)
            self.assertIn("created_at",query.call_args.args[0])
            bootstrap.assert_called_once_with(row)
    def test_billing_audit_checks_regular_accounts(self):
        rows=[{"id":1,"fresh_user_id":1,"role":"admin"},{"id":2,"fresh_user_id":2,"role":"user"},{"id":3,"fresh_user_id":None,"role":"user"}]
        with patch("chat_store.fetchall",return_value=rows),patch("chat_auth.credit_summary",side_effect=[{"state":"ready","billing_enabled":True},{"state":"ready","billing_enabled":False}]):
            result=chat.app.test_cli_runner().invoke(args=["account","verify-engine-billing"])
            self.assertEqual(result.exit_code,1)
            self.assertIn("user:billing_disabled",result.output)
            self.assertIn("user:needs_verification",result.output)
    def test_manual_grant_contract(self):
        user={"id":3,"fresh_user_id":4,"is_active":1}
        with patch.dict(os.environ,{"FRESH_ENGINE_API_KEY":"test-only","FRESH_ENGINE_URL":"https://engine.test"}),patch("chat_auth.httpx.Client") as c:
            response=c.return_value.__enter__.return_value.post.return_value
            response.status_code=200;response.json.return_value={"ok":True,"granted":True}
            rid="12345678-1234-1234-1234-123456789abc"
            self.assertTrue(auth.grant_promo(user,2,rid,"100","Test"))
            payload=c.return_value.__enter__.return_value.post.call_args.kwargs["json"]
            self.assertEqual(payload["credits"],100)
            self.assertEqual(payload["actor"],"chat-admin:2")
            self.assertEqual(payload["request_id"],rid)
            with self.assertRaises(ValueError):auth.grant_promo(user,2,rid,"-1","Test")
    def test_promo_requires_admin(self):
        chat.app.config.update(TESTING=True)
        client=chat.app.test_client()
        self.assertIn(client.post("/admin/users/3/promo",data={}).status_code,(302,403))
