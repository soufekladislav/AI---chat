import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import patch, MagicMock
import credit_rollout as rollout

class RolloutTests(unittest.TestCase):
    def test_explicit_positive_ids_only(self):
        self.assertEqual(rollout.id_set("4,5"),{4,5})
        for bad in ("0","4,","*","-2"):
            with self.assertRaises(Exception):rollout.id_set(bad)

    def test_no_pilot_allowlist_and_campaign_preserved(self):
        start=datetime(2026,12,15,8,tzinfo=timezone.utc)
        now=datetime(2026,12,15,10,tzinfo=timezone.utc)
        self.assertEqual(rollout.campaign_start({"FRESH_CHAT_WELCOME_START_AT":start.isoformat()},now),start)
        self.assertEqual(rollout.campaign_start({},now),now)
        chat,engine=rollout.config_values(start)
        self.assertEqual(engine["FRESH_CHAT_CUSTOMER_BILLING_FRESH_IDS"],"")
        self.assertEqual(chat["FRESH_CHAT_WELCOME_ENABLED"],"true")
        self.assertEqual(engine["FRESH_CHAT_WELCOME_ENABLED"],"true")

    def test_config_preserves_unrelated_values(self):
        from dotenv import dotenv_values
        with tempfile.TemporaryDirectory() as tmp:
            chat=Path(tmp)/"chat.env"; engine=Path(tmp)/"engine.env"
            chat.write_text("OTHER=keep\n");engine.write_text("OTHER=keep\nFRESH_CHAT_CUSTOMER_BILLING_FRESH_IDS=2\n")
            c,e=rollout.config_values(datetime.now(timezone.utc))
            rollout.activate(chat,engine,c,e)
            self.assertEqual(dotenv_values(engine)["FRESH_CHAT_CUSTOMER_BILLING_FRESH_IDS"],"")
            self.assertEqual(dotenv_values(chat)["OTHER"],"keep")
            self.assertEqual(engine.stat().st_mode & 0o777,0o600)

    def test_legacy_plan_requires_explicit_id_verified_profile_and_no_conflict(self):
        auth=MagicMock()
        store=MagicMock()
        rows=[{"id":4,"email":"test@example.test","role":"user","fresh_user_id":None}]
        store.local_credentials.return_value={"id":4,"is_active":1}
        store.user_by_fresh_id.return_value=None
        remote={"user_id":20,"email":"test@example.test","verified":True}
        with patch("credit_rollout.subprocess.run",return_value=MagicMock(returncode=0,stdout="20\n")) as wp,patch("credit_rollout.verified_profile",return_value=remote):
            plan,pending=rollout.legacy_plan(rows,set(),auth,store,Path("/wp"))
            self.assertEqual(pending,[4]);wp.assert_not_called()
            plan,pending=rollout.legacy_plan(rows,{4},auth,store,Path("/wp"))
            self.assertEqual(plan[0][:2],(4,20));self.assertFalse(pending)
            store.user_by_fresh_id.return_value={"id":1}
            plan,pending=rollout.legacy_plan(rows,{4},auth,store,Path("/wp"))
            self.assertEqual(plan,[]);self.assertEqual(pending,[4])
            store.link_local_user.assert_not_called()
