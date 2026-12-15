import base64
import os
import unittest
from unittest.mock import patch,MagicMock
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import serialization
os.environ.setdefault("CHAT_SESSION_SECRET","test-only-secret-do-not-use-in-production")
import app as chat
import chat_store as store
import chat_notifications as notices

USER={"id":1,"display_name":"Tester","email":"test@example.test","role":"user","fresh_user_id":None}
def sub(endpoint="https://fcm.googleapis.com/fcm/send/test"):
    enc=lambda value:base64.urlsafe_b64encode(value).decode().rstrip("=")
    key=ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint)
    return {"endpoint":endpoint,"keys":{"p256dh":enc(key),"auth":enc(b"0"*16)}}

class NoticeTests(unittest.TestCase):
    def setUp(self):
        chat.app.config["TESTING"]=True
        self.client=chat.app.test_client()
        with self.client.session_transaction() as s:s.update(chat_user_id=1,csrf="test")
    def test_subscription_validation(self):
        self.assertEqual(notices.validate_subscription(sub())["endpoint"],"https://fcm.googleapis.com/fcm/send/test")
        for endpoint in ("https://127.0.0.1/x","https://fcm.googleapis.com.evil.example/x","https://user@fcm.googleapis.com/x","http://fcm.googleapis.com/x"):
            with self.assertRaises(ValueError):notices.validate_subscription(sub(endpoint))
    def test_no_admin_for_member(self):
        with patch("chat_store.user_by_id",return_value=USER):
            self.assertEqual(self.client.get("/admin/notifications").status_code,403)
            self.assertEqual(self.client.post("/api/notices/read",json={"all":True}).status_code,403)
    def test_read_scoped_to_user(self):
        with patch("chat_store.user_by_id",return_value=USER),patch("chat_store.transaction") as txn:
            cur=txn.return_value.__enter__.return_value
            r=self.client.post("/api/notices/read",json={"id":31},headers={"X-CSRF-Token":"test"})
            self.assertEqual(r.status_code,200)
            self.assertIn("user_id=%s AND id=%s",cur.execute.call_args.args[0])
            self.assertEqual(cur.execute.call_args.args[1],(1,31))
    def test_transient_database_error_retains_session(self):
        with patch("chat_store.user_by_id",side_effect=RuntimeError("temporary")):
            self.assertEqual(self.client.get("/account/notifications").status_code,503)
        with self.client.session_transaction() as s:self.assertEqual(s["chat_user_id"],1)
    def test_revoked_session_rejected(self):
        with self.client.session_transaction() as s:s["browser_session"]="revoked"
        with patch("chat_store.user_by_id",return_value=USER),patch("chat_store.browser_session_valid",return_value=False):
            self.assertEqual(self.client.get("/api/notices/count").status_code,401)
        with self.client.session_transaction() as s:self.assertNotIn("chat_user_id",s)
    def test_session_policy_admin_only(self):
        with patch("chat_store.user_by_id",return_value=USER):
            self.assertEqual(self.client.get("/admin/session-settings").status_code,403)
        with patch("chat_store.user_by_id",return_value={**USER,"role":"admin"}),patch("chat_store.set_session_days") as save:
            self.assertEqual(self.client.post("/admin/session-settings",data={"csrf":"test","lifetime_days":"7"}).status_code,302)
            save.assert_called_once_with(7)
    def test_long_lifetime(self):
        self.assertEqual(chat.app.permanent_session_lifetime.days,90) # cookie upper bound
        self.assertIn(30,store.SESSION_DAYS)
    def test_push_encrypts_and_never_redirects(self):
        import tempfile
        from pathlib import Path
        import requests
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"vapid.pem"
            key=ec.generate_private_key(ec.SECP256R1())
            path.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
            response=requests.Response();response.status_code=201;response._content=b""
            with patch.object(requests.Session,"post",return_value=response) as post:
                self.assertEqual(notices.deliver_one(sub(),(str(path),"mailto:operator@example.com","")),"sent")
                args=post.call_args.kwargs
                self.assertFalse(args["allow_redirects"])
                self.assertEqual(args["headers"]["content-encoding"],"aes128gcm")
                self.assertNotIn(b"Fresh Chat",args["data"])
                self.assertTrue(args["headers"].get("authorization"))
    def test_account_opt_out_removes_all_subscriptions_and_keeps_inbox(self):
        with patch("chat_store.user_by_id",return_value=USER),patch("chat_store.transaction") as txn:
            cur=txn.return_value.__enter__.return_value
            cur.fetchone.return_value={"id":1}
            r=self.client.post("/api/notices/preferences",json={"enabled":False},headers={"X-CSRF-Token":"test"})
            self.assertEqual(r.status_code,200)
            self.assertIn("INSERT INTO chat_notice_preferences",cur.execute.call_args_list[1].args[0])
            self.assertEqual(cur.execute.call_args_list[1].args[1],(1,0))
            self.assertEqual(cur.execute.call_args.args,("DELETE FROM chat_push_subscriptions WHERE user_id=%s",(1,)))
            self.assertFalse(any("DELETE FROM chat_notices " in call.args[0] for call in cur.execute.call_args_list))
    def test_old_subscriptions_still_count_as_enabled(self):
        with patch("chat_store.user_by_id",return_value=USER),patch("chat_store.fetchall",return_value=[]),patch("chat_store.fetchone",side_effect=[{"n":0},{"news_enabled":0},{"n":1,"current_count":0}]),patch("chat_notifications.push_config",return_value=None):
            data=self.client.get("/api/notices").json
            self.assertTrue(data["enabled"])
            self.assertFalse(data["news_enabled"])
            self.assertFalse(data["browser_registered"])
    def test_single_checkbox_and_read_all(self):
        with patch("chat_store.user_by_id",return_value=USER):
            page=self.client.get("/account/notifications")
            self.assertEqual(page.status_code,200)
            self.assertIn(b'type="checkbox" id="fc-push-toggle"',page.data)
            self.assertIn(b'id="fc-notices-read"',page.data)
            self.assertNotIn(b'id="fc-news-notice"',page.data)
            self.assertNotIn(b'class="fc-notice-nav"',page.data)
    def test_notice_dedupe(self):
        cur=MagicMock()
        cur.rowcount=0
        self.assertFalse(notices.insert_notice(cur,1,"system","T","B","/news","test"))
        self.assertEqual(cur.execute.call_count,1)
        cur.reset_mock();cur.rowcount=1;cur.lastrowid=12
        self.assertTrue(notices.insert_notice(cur,1,"system","T","B","/news","test"))
        self.assertEqual(cur.execute.call_count,2)

@unittest.skipUnless(os.getenv("CHAT_TEST_MARIADB")=="1","CI MariaDB only")
class NoticeDBTests(unittest.TestCase):
    def test_session_and_notice_lifecycle(self):
        import chat_migrations
        chat_migrations.migrate()
        with store.transaction() as cur:
            cur.execute("INSERT INTO chat_users(email,display_name,privacy_ack_at) VALUES(%s,'Notice test',UTC_TIMESTAMP())",("notice-test@example.test",))
            uid=cur.lastrowid
        try:
            self.assertEqual(store.session_days(),30)
            raw=store.create_browser_session(uid)
            self.assertTrue(store.browser_session_valid(uid,raw))
            with store.transaction() as cur:
                cur.execute("UPDATE chat_browser_sessions SET expires_at=DATE_ADD(UTC_TIMESTAMP(),INTERVAL 15 DAY) WHERE user_id=%s",(uid,))
            self.assertTrue(store.browser_session_valid(uid,raw))
            self.assertEqual(store.fetchone("SELECT expires_at>DATE_ADD(UTC_TIMESTAMP(),INTERVAL 29 DAY) AS renewed FROM chat_browser_sessions WHERE user_id=%s",(uid,))["renewed"],1)
            with store.transaction() as cur:
                self.assertTrue(notices.insert_notice(cur,uid,"system","Test","Body","/news","event"))
                self.assertFalse(notices.insert_notice(cur,uid,"system","Test","Body","/news","event"))
            self.assertEqual(store.fetchone("SELECT COUNT(*) AS n FROM chat_notices WHERE user_id=%s",(uid,))["n"],1)
            try:
                store.set_session_days(7)
                self.assertEqual(store.session_days(),7)
                self.assertEqual(store.fetchone("SELECT expires_at<=DATE_ADD(UTC_TIMESTAMP(),INTERVAL 7 DAY) AS capped FROM chat_browser_sessions WHERE user_id=%s",(uid,))["capped"],1)
                self.assertTrue(store.browser_session_valid(uid,raw))
            finally:
                store.set_session_days(30)
            store.revoke_browser_session(uid,raw)
            self.assertFalse(store.browser_session_valid(uid,raw))
        finally:
            with store.transaction() as cur:cur.execute("DELETE FROM chat_users WHERE id=%s",(uid,))
