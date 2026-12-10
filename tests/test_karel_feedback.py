import os
import unittest
from unittest.mock import patch
os.environ.setdefault('CHAT_SESSION_SECRET','test-only-secret-do-not-use-in-production')
import app as chat
import karel_feedback

class CentralFeedbackTests(unittest.TestCase):
    def setUp(self):
        self.client=chat.app.test_client()
        with self.client.session_transaction() as s:s.update(chat_user_id=1,csrf='test-csrf')
        self.user={'id':1,'role':'user','display_name':'Tester','email':'test@example.test'}
        self.payload={'category':'bug','message':'Testovací chyba','source_id':'84bf707d-1316-4d7f-999f-e52848242cc5','user_id':999}
    def test_server_identity_no_local_write_and_failure(self):
        with patch.dict(os.environ,{'FRESH_FEEDBACK_MODE':'central'}),patch('chat_store.user_by_id',return_value=self.user),patch('chat_store.auth_attempt',return_value=True),patch('chat_store.transaction') as tx,patch('karel_feedback.submit') as submit:
            headers={'X-CSRF-Token':'test-csrf'}
            self.assertEqual(self.client.post('/api/feedback',json=self.payload,headers=headers).status_code,200)
            self.assertEqual(submit.call_args.args[0]['id'],1)
            tx.assert_not_called()
            submit.side_effect=karel_feedback.FeedbackUnavailable('unconfirmed')
            self.assertEqual(self.client.post('/api/feedback',json=self.payload,headers=headers).status_code,503)
    def test_admin_central_list_readonly(self):
        with patch.dict(os.environ,{'FRESH_FEEDBACK_MODE':'central'}),patch('chat_store.user_by_id',return_value=dict(self.user,role='admin')),patch('karel_feedback.list_page',return_value={'records':[dict(id=2,category='bug',message='<script>alert(1)</script>',status='new',display_name='Tester',created_at='2026-12-05',app_code='fresh-chat')],'has_more':False,'next_after_id':2}):
            response=self.client.get('/admin/feedback')
            self.assertEqual(response.status_code,200)
            self.assertIn(b'&lt;script&gt;',response.data)
            self.assertNotIn(b'/admin/feedback/2',response.data)
            self.assertEqual(self.client.post('/admin/feedback/2',data={'csrf':'test-csrf','status':'resolved'}).status_code,403)

    def test_own_list_does_not_expose_other_users_or_allow_status_changes(self):
        with patch.dict(os.environ,{'FRESH_FEEDBACK_MODE':'central'}),patch('chat_store.user_by_id',return_value=self.user),patch('karel_feedback.list_page',return_value={'records':[],'has_more':False,'next_after_id':0}) as page:
            self.assertEqual(self.client.get('/account/feedback').status_code,403)
            page.assert_not_called()
            self.assertEqual(self.client.get('/admin/feedback').status_code,403)
            self.assertEqual(self.client.post('/admin/feedback/1',data={'csrf':'test-csrf','status':'resolved'}).status_code,403)

    def test_customer_feedback_on_account_host_not_local_panel(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]
        host=(root/'templates/auth_base.html').read_text()
        frontend=(root/'frontend/src/main.tsx').read_text()
        self.assertIn('account-feedback-dialog',host)
        self.assertNotIn('href="/account/feedback"',host)
        self.assertIn('{!embedded&&!localPanel&&<Feedback/>}',frontend)
