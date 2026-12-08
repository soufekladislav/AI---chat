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
