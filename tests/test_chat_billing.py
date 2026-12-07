import os
import unittest
from unittest.mock import patch, MagicMock
os.environ.setdefault('CHAT_SESSION_SECRET','test-only-secret-do-not-use-in-production')
import app as chat
import chat_auth


class BillingTests(unittest.TestCase):
    def test_account_summary_uses_authenticated_id_not_email(self):
        user={'id':17,'fresh_user_id':31,'email':'private@example.test'}
        response=MagicMock(status_code=200)
        response.json.return_value={'ok':True,'credits':21.25,'credit_price_czk':.10,
                                    'billing_enabled':True,'activity':[]}
        with patch.dict(os.environ,{'FRESH_CHAT_BILLING_UI':'true','FRESH_ENGINE_API_KEY':'service-secret',
                                    'FRESH_ENGINE_URL':'https://engine.example.test'}), patch('chat_auth.httpx.Client') as client:
            remote=client.return_value.__enter__.return_value
            remote.post.return_value=response
            self.assertEqual(chat_auth.credit_summary(user)['credits'],21.25)
            body=remote.post.call_args.kwargs['json']
            self.assertEqual(body['chat_identity']['fresh_user_id'],31)
            self.assertNotIn('email',body['chat_identity'])
            self.assertEqual(chat_auth.credit_summary({'id':17,'fresh_user_id':None})['state'],'unlinked')
            self.assertEqual(remote.post.call_count,1)

    def test_missing_credit_is_not_a_generic_unknown_result(self):
        with patch.object(chat,'ENGINE_API_KEY','service-secret'), patch('app.httpx.Client') as client:
            remote=client.return_value.__enter__.return_value
            remote.post.return_value=MagicMock(status_code=402)
            with self.assertRaises(chat.EngineBillingRejected) as exc:
                chat._engine_request('test',[],chat_user={'id':17,'fresh_user_id':31})
            self.assertEqual(exc.exception.status,402)
            self.assertTrue(remote.post.call_args.kwargs['json']['context']['chat_request_id'])
