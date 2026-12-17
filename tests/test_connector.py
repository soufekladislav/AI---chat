import os,json,unittest
from unittest.mock import patch
os.environ.setdefault("CHAT_SESSION_SECRET","test-only-secret-do-not-use-in-production")
import app as chat
import chat_connector as connector

class ConnectorTests(unittest.TestCase):
    def setUp(self):
        chat.app.config.update(TESTING=True,SECRET_KEY='test-host-encryption-key-with-at-least-32-characters')
        self.client=chat.app.test_client()
        self.row_patch=patch.object(connector,'host_row',return_value=None)
        self.row_patch.start();self.addCleanup(self.row_patch.stop)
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

    def test_db_host_and_disabled_override(self):
        with chat.app.app_context():
            encrypted=connector.cipher().encrypt(b'z'*40).decode()
        row={'enabled':1,'origin':'https://hub.freshcrackers.cz','name':'Ema','secret_cipher':encrypted}
        with patch.object(connector,'host_row',return_value=row):
            response=self.client.get('/embed?app=ema')
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.headers['Content-Security-Policy'],'frame-ancestors https://hub.freshcrackers.cz')
            self.assertNotIn(b'z'*40,response.data)
        with patch.object(connector,'host_row',return_value=dict(row,enabled=0)),patch.dict(os.environ,{'FRESH_CHAT_HOSTS_JSON':json.dumps({'ema':self.host})}):
            self.assertEqual(self.client.get('/embed?app=ema').status_code,403)
    def test_admin_requires_login_and_invalid_pair_fails(self):
        self.assertIn(self.client.get('/admin/apps').status_code,(302,303))
        self.assertEqual(self.client.post('/v1/embed/pair',json={'app_code':'ema'}).status_code,403)


    def test_authenticated_admin_empty_registry_and_legacy_env(self):
        admin=dict(id=1,role='admin',display_name='Test admin',email='admin@example.test',is_active=1)
        with self.client.session_transaction() as session:session.update(chat_user_id=1,csrf='test-csrf')
        with patch('chat_store.user_by_id',return_value=admin),patch('chat_store.fetchall',side_effect=[(),(),[admin]]),patch.dict(os.environ,{'FRESH_CHAT_HOSTS_JSON':json.dumps({'ema':self.host})}):
            response=self.client.get('/admin/apps')
        self.assertEqual(response.status_code,200)
        self.assertIn(b'https://ema.example.test',response.data)
        self.assertIn(b'/admin/apps/pair',response.data)
        self.assertNotIn(self.host['secret'].encode(),response.data)

    def test_authenticated_admin_empty_registry_without_legacy_env(self):
        admin=dict(id=1,role='admin',display_name='Test admin',email='admin@example.test',is_active=1)
        with self.client.session_transaction() as session:session.update(chat_user_id=1,csrf='test-csrf')
        with patch('chat_store.user_by_id',return_value=admin),patch('chat_store.fetchall',side_effect=[(),(),[admin]]),patch.dict(os.environ,{'FRESH_CHAT_HOSTS_JSON':'{}'}):
            response=self.client.get('/admin/apps')
        self.assertEqual(response.status_code,200)
        self.assertIn(b'/admin/apps/pair',response.data)

    def test_authenticated_admin_missing_registry_explains_migration(self):
        from pymysql.err import ProgrammingError
        admin=dict(id=1,role='admin',display_name='Test admin',email='admin@example.test',is_active=1)
        with self.client.session_transaction() as session:session.update(chat_user_id=1,csrf='test-csrf')
        with patch('chat_store.user_by_id',return_value=admin),patch('chat_store.fetchall',side_effect=ProgrammingError(1146,'private database details')):
            response=self.client.get('/admin/apps')
        self.assertEqual(response.status_code,503)
        self.assertIn(b'chat_migrations.py --apply',response.data)
        self.assertNotIn(b'private database details',response.data)
        self.assertNotIn(b'action="/admin/apps/pair"',response.data)

    def test_regular_user_cannot_access_connected_apps(self):
        with self.client.session_transaction() as session:session.update(chat_user_id=1,csrf='test-csrf')
        with patch('chat_store.user_by_id',return_value={'id':1,'role':'user'}),patch('chat_store.fetchall') as query:
            self.assertEqual(self.client.get('/admin/apps').status_code,403)
            query.assert_not_called()


    def test_only_verified_host_can_provision_actor(self):
        host=dict(self.host,engine_key='app-connector-'+'x'*40)
        data={'app_code':'ema','origin':host['origin'],'external_user_id':'123','host_session_ref':'session-1','nonce':'a'*32}
        with patch.object(connector,'registered',return_value=host),patch.object(connector,'authorize_host',side_effect=connector.ConnectorError(403,'Denied')),patch.object(connector,'provision_identity') as provision:
            response=self.client.post('/v1/embed/sessions',json=data,headers={'Authorization':'Bearer '+host['secret']})
            self.assertEqual(response.status_code,403)
            provision.assert_not_called()
        with patch.object(connector,'registered',return_value=host),patch.object(connector,'authorize_host',return_value=('r1',{},{})),patch.object(connector,'provision_identity',return_value={'id':7}) as provision,patch.object(connector,'create_grant',return_value='grant') as grant:
            response=self.client.post('/v1/embed/sessions',json=data,headers={'Authorization':'Bearer '+host['secret']})
            self.assertEqual(response.status_code,201)
            provision.assert_called_once_with('ema','123')
            self.assertEqual(grant.call_args.args[1]['billing_key_hash'],connector.digest(host['engine_key']))
            self.assertNotIn(host['engine_key'].encode(),response.data)

class KarelWork(unittest.TestCase):
    def test_scoped_host_only(self):
        with chat.app.test_request_context('/api/embed/chat'):
            self.assertIsNone(connector.karel_work('id','cid',message='Přesuň #40'))
            chat.g.chat_context={'app_code':'karel'}
            chat.g.karel_connection=({'origin':'https://karel.test','secret':'test'},
                {'external_user_id':'1','project_id':'2','host_session_ref':'session'})
            with patch('chat_connector.httpx.Client') as client:
                post=client.return_value.__enter__.return_value.post
                post.return_value.json.return_value={'output':'Návrh','approval_token':'hidden'}
                result=connector.karel_work('id','cid',message='Přesuň #40')
                self.assertEqual(post.call_args.args[0],'https://karel.test/v1/chat/work')
                self.assertEqual(post.call_args.kwargs['json']['project_id'],'2')
                self.assertEqual(result['approval_token'],'hidden')
                connector.karel_work('id','cid',token='hidden')
                self.assertNotIn('message',post.call_args.kwargs['json'])
                self.assertEqual(post.call_args.kwargs['json']['approval_token'],'hidden')
                self.assertNotIn('_work_token',chat.public_chat_response({'_work_token':'hidden'}))
