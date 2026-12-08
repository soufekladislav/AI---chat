import os,unittest
from unittest.mock import patch,MagicMock
os.environ.setdefault("CHAT_SESSION_SECRET","test-only-secret-do-not-use-in-production")
import app as chat

class WorkApprovalTests(unittest.TestCase):
    def test_signed_proposal_not_returned_to_browser(self):
        self.assertEqual(chat.public_chat_response({"reply":"x","_work_token":"secret","work":{"state":"pending"}}),
            {"reply":"x","work":{"state":"pending"}})
    def test_embedded_approval_requires_session(self):
        response=chat.app.test_client().post("/api/embed/conversations/12345678-1234-4234-8234-123456789012/work/12345678-1234-4234-8234-123456789013/approve",json={"confirmed":True})
        self.assertEqual(response.status_code,401)
