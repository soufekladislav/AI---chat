import os
import unittest
from unittest.mock import patch
from werkzeug.security import check_password_hash, generate_password_hash

os.environ.setdefault("CHAT_SESSION_SECRET","test-only-secret-do-not-use-in-production")
import app as chat

EMAIL="tester@example.test"
PASSWORD="strong-test-password"

class LocalAuthTests(unittest.TestCase):
    def setUp(self):
        self.client=chat.app.test_client()
        p=patch('chat_store.create_browser_session',return_value='test-session-token');p.start();self.addCleanup(p.stop)
        with self.client.session_transaction() as s:s["csrf"]="test-csrf"
        self.form={"csrf":"test-csrf","email":EMAIL,"password":PASSWORD,"password_confirm":PASSWORD,"privacy":"1"}

    def test_public_forms_only(self):
        page=self.client.get("/account/login")
        self.assertEqual(page.status_code,200)
        self.assertIn(b'/account/register',page.data)
        self.assertNotIn(b'/account/fresh/start',page.data)
        self.assertNotIn(b'data-fc-install',page.data)
        self.assertEqual(self.client.get("/account/register").status_code,200)

    def test_register_without_central_and_session(self):
        with patch.dict(os.environ,{"CHAT_TESTER_INVITE_CODE":""}),patch("chat_store.auth_attempt",return_value=True),patch("chat_store.create_local_user",return_value=42) as create,patch("chat_auth.central_request") as central:
            response=self.client.post("/account/register",data=self.form)
        self.assertEqual(response.status_code,302)
        self.assertEqual(response.location,"/")
        self.assertEqual(create.call_args.args[0],EMAIL)
        self.assertTrue(check_password_hash(create.call_args.args[1],PASSWORD))
        self.assertNotEqual(create.call_args.args[1],PASSWORD)
        central.assert_not_called()
        with self.client.session_transaction() as s:self.assertEqual(s["chat_user_id"],42)

    def test_registration_csrf_and_invite(self):
        with patch.dict(os.environ,{"CHAT_TESTER_INVITE_CODE":"private-code"}),patch("chat_store.auth_attempt",return_value=True),patch("chat_store.create_local_user") as create:
            self.assertEqual(self.client.post("/account/register",data=dict(self.form,csrf="wrong")).status_code,403)
            page=self.client.post("/account/register",data=self.form)
            self.assertEqual(page.status_code,200)
            self.assertIn(b'Pozv',page.data)
            create.assert_not_called()

    def test_local_login_wrong_password_and_deactivation(self):
        row={"id":42,"is_active":1,"password_hash":generate_password_hash(PASSWORD,method="scrypt:32768:8:1")}
        with patch("chat_store.auth_attempt",return_value=True),patch("chat_store.local_credentials",return_value=row),patch("chat_auth.central_request") as central:
            self.assertEqual(self.client.post("/account/login",data=dict(self.form,password="wrong")).status_code,200)
            row["is_active"]=0
            self.assertEqual(self.client.post("/account/login",data=self.form).status_code,200)
            row["is_active"]=1
            self.assertEqual(self.client.post("/account/login",data=self.form).status_code,302)
            central.assert_not_called()
        with self.client.session_transaction() as s:self.assertEqual(s["chat_user_id"],42)

    def test_existing_account_uses_same_login_form(self):
        remote={"verified":True,"user_id":99,"email":EMAIL}
        with patch("chat_store.auth_attempt",return_value=True),patch("chat_store.local_credentials",return_value=None),patch("chat_auth.central_request",return_value=remote) as central,patch("chat_store.user_by_fresh_id",return_value={"id":7,"is_active":1}),patch("chat_store.update_identity"):
            self.assertEqual(self.client.post("/account/login",data=self.form).status_code,302)
            central.assert_called_once()
        with self.client.session_transaction() as s:self.assertEqual(s["chat_user_id"],7)

    def test_throttle_stops_auth(self):
        with patch("chat_store.auth_attempt",return_value=False),patch("chat_store.local_credentials") as lookup:
            self.assertEqual(self.client.post("/account/login",data=self.form).status_code,429)
            lookup.assert_not_called()
