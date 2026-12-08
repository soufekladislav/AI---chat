import os
import unittest
from unittest.mock import patch,MagicMock
os.environ.setdefault("CHAT_SESSION_SECRET","test-only-secret-do-not-use-in-production")
import app as chat
import chat_auth


class UnifiedAccountsTests(unittest.TestCase):
    def test_bootstrap_no_local_or_password_data(self):
        with patch.dict(os.environ,{"FRESH_ENGINE_API_KEY":"test-key","FRESH_ENGINE_URL":"https://engine.test"}),patch("chat_auth.httpx.Client") as c:
            remote=c.return_value.__enter__.return_value
            remote.post.return_value=MagicMock(status_code=200)
            remote.post.return_value.json.return_value={"ok":True}
            self.assertEqual(chat_auth.engine_bootstrap({"id":4,"fresh_user_id":None}),"needs_verification")
            remote.post.assert_not_called()
            self.assertEqual(chat_auth.engine_bootstrap({"id":4,"fresh_user_id":8,"email":"secret@example.test","password":"ignored"}),"linked")
            self.assertEqual(remote.post.call_args.kwargs["json"],{"chat_identity":{"chat_user_id":4,"fresh_user_id":8,"account_kind":"central"}})
    def test_migration_dry_run_and_apply(self):
        runner=chat.app.test_cli_runner()
        with patch("chat_store.fetchall",return_value=[{"id":1,"fresh_user_id":12},{"id":2,"fresh_user_id":None}]),patch("chat_auth.engine_bootstrap",return_value="linked") as boot:
            r=runner.invoke(args=["account","migrate-engine-accounts"])
            self.assertEqual(r.exit_code,0,r.output)
            boot.assert_not_called()
            r=runner.invoke(args=["account","migrate-engine-accounts","--apply"])
            self.assertEqual(r.exit_code,0,r.output)
            boot.assert_called_once_with({"id":1,"fresh_user_id":12})

    def test_new_registration_uses_central_verification_not_local_credentials(self):
        chat.app.config.update(TESTING=True)
        client=chat.app.test_client()
        with patch.dict(os.environ,{"FRESH_CHAT_UNIFIED_ACCOUNTS":"true","CHAT_TESTER_INVITE_CODE":""}),patch("chat_auth._throttle",return_value=True),patch("chat_auth.central_request",return_value={"verified":False}) as central,patch("chat_store.create_local_user") as local:
            client.get("/account/register")
            with client.session_transaction() as s:
                token=s["csrf"]
            response=client.post("/account/register",data={"email":"new@example.test","password":"long-enough-password","password_confirm":"long-enough-password","privacy":"1","csrf":token})
            self.assertEqual(response.status_code,200)
            self.assertIn("Zkontroluj e-mail".encode(),response.data)
            self.assertEqual(central.call_args.args[0],"account/register")
            local.assert_not_called()
