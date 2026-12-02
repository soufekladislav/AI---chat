import os,json,unittest
from unittest.mock import patch
os.environ.setdefault("CHAT_SESSION_SECRET","test-only-secret-do-not-use-in-production")
import app as chat
import chat_connector as connector

class ConnectorTests(unittest.TestCase):
    def setUp(self):
        chat.app.config.update(TESTING=True)
        self.client=chat.app.test_client()
        self.host={'origin':'https://ema.example.test','secret':'x'*40,'name':'Ema'}
    def test_unregistered_disabled(self):
        with patch.dict(os.environ,{'FRESH_CHAT_HOSTS_JSON':'{}'}):
            self.assertEqual(self.client.get('/embed?app=ema').status_code,403)
            self.assertEqual(self.client.post('/v1/embed/sessions',json={'app_code':'ema'}).status_code,401)
    def test_origin_frame_and_host_secret(self):
        with patch.dict(os.environ,{'FRESH_CHAT_HOSTS_JSON':json.dumps({'ema':self.host})}):
            response=self.client.get('/embed?app=ema')
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.headers['Content-Security-Policy'],'frame-ancestors https://ema.example.test')
            self.assertNotIn('X-Frame-Options',response.headers)
            self.assertNotIn(self.host['secret'].encode(),response.data)
            self.assertEqual(self.client.get('/health').headers['X-Frame-Options'],'SAMEORIGIN')
            response=self.client.post('/v1/embed/sessions',json={'app_code':'ema','origin':'https://wrong.example.test'},headers={'Authorization':'Bearer '+self.host['secret']})
            self.assertEqual(response.status_code,403)
    def test_embed_does_not_accept_cookie_or_unverified_identity(self):
        with patch('chat_store.user_by_id',return_value={'id':1}):
            with self.client.session_transaction() as s:s['chat_user_id']=1
            self.assertEqual(self.client.get('/api/embed/conversations').status_code,401)
        with patch.dict(os.environ,{'FRESH_CHAT_HOSTS_JSON':json.dumps({'ema':self.host})}),patch.object(connector,'identity',return_value=None):
            data={'app_code':'ema','origin':self.host['origin'],'external_user_id':'1','host_session_ref':'session-1','nonce':'a'*32}
            self.assertEqual(self.client.post('/v1/embed/sessions',json=data,headers={'Authorization':'Bearer '+self.host['secret']}).status_code,403)
