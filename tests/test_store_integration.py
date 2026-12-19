"""Real MariaDB tests run only in explicitly configured disposable CI database."""
import json,os,uuid,unittest
from pathlib import Path
from unittest.mock import patch
import chat_store as store

@unittest.skipUnless(os.getenv('CHAT_TEST_MARIADB')=='1','CI disposable MariaDB only')
class StoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.getenv('CHAT_DB_NAME')!='fresh_chat_test': raise RuntimeError('Refusing to test non-test database')
        for path in ('schema.sql','upgrade-0.4.1.sql','upgrade-0.4.1.sql','upgrade-0.4.2.sql','upgrade-0.4.2.sql'):
            raw=Path(path).read_text()
            sql='\n'.join(x for x in raw.splitlines() if not x.lstrip().startswith('--'))
            with store.transaction() as cur:
                for stmt in sql.split(';'):
                    if stmt.strip(): cur.execute(stmt)
    def setUp(self):
        with store.transaction() as cur:
            fresh_id=uuid.uuid4().int % (2**62)
            cur.execute("INSERT INTO chat_users(fresh_user_id,email,display_name,privacy_ack_at) VALUES(%s,%s,'Test',UTC_TIMESTAMP())",(fresh_id,'test-'+str(fresh_id)+'@example.test'))
            self.uid=cur.lastrowid
        self.addCleanup(self.cleanup_user)
        self.persona={'preset':'partak','assistant_name':'Fresh','avatar_key':'partak','greeting':'Ahoj!','tone':'Komunikuj věcně.'}
    def cleanup_user(self):
        with store.transaction() as cur: cur.execute('DELETE FROM chat_users WHERE id=%s',(self.uid,))
    def test_connected_apps_real_database_and_pairing(self):
        import app as chat
        import chat_connector as connector
        import chat_migrations
        chat_migrations.migrate()
        code='test-'+uuid.uuid4().hex[:12]
        origin='https://test-worker.freshcrackers.cz'
        secret='x'*48
        with store.transaction() as cur:
            cur.execute("UPDATE chat_users SET role='admin' WHERE id=%s",(self.uid,))
        client=chat.app.test_client()
        with client.session_transaction() as sess:sess.update(chat_user_id=self.uid,csrf='registry-test')
        try:
            with patch.dict(os.environ,{'FRESH_CHAT_HOSTS_JSON':json.dumps({code:{'origin':origin,'name':'Test worker','secret':secret}})}):
                page=client.get('/admin/apps')
                self.assertEqual(page.status_code,200)
                self.assertIn(origin.encode(),page.data)
                self.assertNotIn(secret.encode(),page.data)
                pair=client.post('/admin/apps/pair',data={'csrf':'registry-test','app_code':code,'name':'Test worker','origin':origin})
                self.assertEqual(pair.status_code,200)
                import re
                match=re.search(rb'<code>([A-Za-z0-9_-]{43})</code>',pair.data)
                self.assertIsNotNone(match)
                payload={'app_code':code,'origin':origin,'pair_code':match.group(1).decode()}
                header={'Authorization':'Bearer '+secret,'X-Fresh-Engine-Key':'test-connector-'+'k'*40}
                with patch.object(connector,'verify_engine_connector') as verify:
                    self.assertEqual(client.post('/v1/embed/pair',json=payload,headers=header).status_code,200)
                    verify.assert_called_once_with(header['X-Fresh-Engine-Key'],code)
                self.assertEqual(client.post('/v1/embed/pair',json=payload,headers=header).status_code,403)
                self.assertEqual(client.get('/embed?app='+code).status_code,200)
                data={'app_code':code,'origin':origin,'external_user_id':'1','host_session_ref':'session-1','nonce':'a'*32}
                with patch.object(connector,'authorize_host',return_value=('r1',{},{})):
                    self.assertEqual(client.post('/v1/embed/sessions',json=data,headers={'Authorization':'Bearer '+secret}).status_code,201)
                    uid=connector.identity(code,'1')['id']
                    self.assertNotEqual(uid,self.uid)
                    self.assertEqual(connector.identity(code,'1')['role'],'embedded')
                    self.assertEqual(client.post('/v1/embed/sessions',json=data,headers={'Authorization':'Bearer '+secret}).status_code,201)
                    self.assertEqual(connector.identity(code,'1')['id'],uid)
                    data['external_user_id']='2'
                    self.assertEqual(client.post('/v1/embed/sessions',json=data,headers={'Authorization':'Bearer '+secret}).status_code,201)
                    self.assertNotEqual(connector.identity(code,'2')['id'],uid)
                self.assertEqual(client.post('/admin/apps/identity',data={'csrf':'registry-test'}).status_code,404)
                self.assertEqual(client.get('/admin/apps').status_code,200)
                self.assertEqual(client.post('/admin/apps/disable',data={'csrf':'registry-test','app_code':code}).status_code,303)
                self.assertEqual(client.get('/embed?app='+code).status_code,403)
                with patch.object(connector,'verify_engine_connector'):
                    self.assertEqual(client.post('/admin/apps/enable',data={'csrf':'registry-test','app_code':code}).status_code,303)
                self.assertEqual(client.get('/embed?app='+code).status_code,200)
                self.assertEqual(connector.identity(code,'1')['id'],uid)
        finally:
            with store.transaction() as cur:
                cur.execute("DELETE u FROM chat_users u JOIN chat_embed_identities b ON b.chat_user_id=u.id WHERE b.app_code=%s AND u.role='embedded'",(code,))
                cur.execute('DELETE FROM chat_embed_identities WHERE app_code=%s',(code,))
                cur.execute('DELETE FROM chat_embed_hosts WHERE app_code=%s',(code,))

    def test_persist_dedup_and_scope(self):
        scope='a'*64
        cid=store.new_conversation(self.uid,self.persona,scope=scope)
        standalone=store.new_conversation(self.uid,self.persona)
        rid=str(uuid.uuid4())
        self.assertEqual(store.begin_turn(self.uid,cid,rid,'Dotaz',scope=scope)['state'],'claimed')
        self.assertEqual(store.get_messages(self.uid,cid,scope=scope)[0]['content'],'Dotaz')
        self.assertEqual(store.get_messages(self.uid,cid,scope=scope)[0]['request_state'],'pending')
        self.assertEqual(store.begin_turn(self.uid,cid,rid,'Dotaz',scope=scope)['state'],'pending')
        self.assertEqual(store.begin_turn(self.uid,cid,rid,'Jiný',scope=scope)['state'],'conflict')
        self.assertEqual(store.begin_turn(self.uid,cid,str(uuid.uuid4()),'Další',scope=scope)['state'],'busy')
        self.assertEqual(store.delete_conversation(self.uid,cid,scope=scope),-1)
        self.assertIsNone(store.get_messages(self.uid,cid))
        self.assertIsNone(store.request_status(self.uid,cid,rid))
        self.assertEqual([x['id'] for x in store.list_conversations(self.uid)],[standalone])
        self.assertEqual([x['id'] for x in store.list_conversations(self.uid,scope=scope)],[cid])
        self.assertEqual(store.begin_turn(self.uid,cid,rid,'Dotaz')['state'],'missing')
        self.assertEqual(store.delete_conversation(self.uid,cid),0)
        response={'ok':True,'reply':'Odpověď'}
        store.finish_turn(self.uid,cid,rid,{'output':'Odpověď'},response,self.persona,scope=scope)
        self.assertEqual(store.begin_turn(self.uid,cid,rid,'Dotaz',scope=scope)['response'],response)
        self.assertEqual(len(store.get_messages(self.uid,cid,scope=scope)),2)
        self.assertEqual(store.request_status(self.uid,cid,rid,scope=scope)['state'],'completed')
    def test_private_recall_sql_isolation_and_deleted_archived_source(self):
        own=store.new_conversation(self.uid,self.persona)
        current=store.new_conversation(self.uid,self.persona)
        embed=store.new_conversation(self.uid,self.persona,scope='b'*64)
        archived=store.new_conversation(self.uid,self.persona)
        with store.transaction() as cur:
            other_id=uuid.uuid4().int % (2**62)
            cur.execute("INSERT INTO chat_users(fresh_user_id,email,display_name,privacy_ack_at) VALUES(%s,%s,'Other',UTC_TIMESTAMP())",(other_id,'other-'+str(other_id)+'@example.test'))
            other=cur.lastrowid
        try:
            foreign=store.new_conversation(other,self.persona)
            with store.transaction() as cur:
                for cid,text in [(own,'owned source'),(current,'current source'),(embed,'embed source'),(archived,'archived source'),(foreign,'other source')]:
                    cur.execute("INSERT INTO chat_messages(conversation_id,role,content) VALUES(%s,'user',%s)",(cid,text))
                cur.execute('UPDATE chat_conversations SET archived_at=UTC_TIMESTAMP() WHERE id=%s',(archived,))
            results=store.private_recall_candidates(self.uid,current)
            self.assertEqual({r['conversation_id'] for r in results},{own})
            self.assertEqual([r['content'] for r in store.private_recall_thread(self.uid,current,own)],['owned source'])
            for blocked in (current,embed,archived,foreign):self.assertFalse(store.private_recall_thread(self.uid,current,blocked))
            self.assertEqual(store.delete_conversation(self.uid,own),1)
            self.assertFalse(store.private_recall_thread(self.uid,current,own))
        finally:
            with store.transaction() as cur:cur.execute('DELETE FROM chat_users WHERE id=%s',(other,))

    def test_search_middle_of_assistant_text_and_scope(self):
        cid=store.new_conversation(self.uid,self.persona)
        current=store.new_conversation(self.uid,self.persona)
        scoped=store.new_conversation(self.uid,self.persona,scope='d'*64)
        with store.transaction() as cur:
            cur.execute("INSERT INTO chat_messages(conversation_id,role,content) VALUES(%s,'assistant',%s)",(cid,'A'*4000+' Odolená Voda '+ 'B'*4000))
            mid=cur.lastrowid
            for _ in range(24):cur.execute("INSERT INTO chat_messages(conversation_id,role,content) VALUES(%s,'user','Jiné téma')",(cid,))
            cur.execute("INSERT INTO chat_messages(conversation_id,role,content) VALUES(%s,'assistant','Odolená Voda')",(scoped,))
        rows,total=store.search_conversations(self.uid,search='Odolená Voda')
        self.assertEqual(total,1);self.assertEqual([r['id'] for r in rows],[cid])
        hits=store.private_recall_candidates(self.uid,current,['odolena','voda'])
        self.assertEqual({r['conversation_id'] for r in hits},{cid})
        self.assertEqual(hits[0]['id'],mid);self.assertIn('Odolená Voda',hits[0]['content'])
        self.assertTrue(any(r['id']==mid for r in store.private_recall_thread(self.uid,current,cid,[mid])))
        self.assertEqual(store.search_conversations(self.uid,search='Odolená Voda',offset=1)[0],[])

    def test_history_display_limit_does_not_delete_saved_data(self):
        cid=store.new_conversation(self.uid,self.persona)
        with store.transaction() as cur:
            cur.executemany("INSERT INTO chat_messages(conversation_id,role,content) VALUES(%s,'user',%s)",[(cid,f'Message {i}') for i in range(305)])
            cur.executemany("INSERT INTO chat_conversations(id,user_id,persona_snapshot_json,scope_key) VALUES(%s,%s,%s,'')",[(str(uuid.uuid4()),self.uid,json.dumps(self.persona)) for _ in range(304)])
        self.assertEqual(len(store.list_conversations(self.uid)),300)
        messages=store.get_messages(self.uid,cid)
        self.assertEqual(len(messages),300)
        self.assertEqual(messages[0]['content'],'Message 5')
        self.assertEqual(messages[-1]['content'],'Message 304')
        self.assertEqual(store.fetchone("SELECT COUNT(*) AS n FROM chat_messages WHERE conversation_id=%s",(cid,))['n'],305)
        self.assertEqual(store.fetchone("SELECT COUNT(*) AS n FROM chat_conversations WHERE user_id=%s",(self.uid,))['n'],305)
        self.assertIsNone(store.get_messages(self.uid,cid,'other-scope'))
    def test_unknown_never_replays_same_id(self):
        cid=store.new_conversation(self.uid,self.persona)
        rid=str(uuid.uuid4())
        store.begin_turn(self.uid,cid,rid,'Dotaz')
        store.mark_turn_unknown(self.uid,cid,rid)
        self.assertEqual(store.begin_turn(self.uid,cid,rid,'Dotaz')['state'],'unknown')
        self.assertEqual(len(store.get_messages(self.uid,cid)),1)
        self.assertEqual(store.delete_conversation(self.uid,cid),1)
    def test_embed_grant_single_use_acl_and_scope(self):
        import chat_connector as connector
        host={'origin':'https://ema.example.test','secret':'test-secret-'+'a'*32,'name':'Ema','engine_key':'test-key-'+'x'*40}
        ctx={'external_user_id':'local1','host_session_ref':'session1','organization_id':'org1','project_id':'project1','module':'tasks','resource_id':None,'nonce':'a'*32,'mode':'drawer','authorization_revision':'r1','host_origin':host['origin'],'billing_key_hash':connector.digest(host['engine_key'])}
        with store.transaction() as cur: cur.execute("INSERT INTO chat_embed_identities(app_code,external_user_id,chat_user_id) VALUES('ema','local1',%s)",(self.uid,))
        labels={'organization_label':'Org','project_label':'Project','module_label':'Tasks'}
        with patch.dict(os.environ,{'FRESH_CHAT_HOSTS_JSON':json.dumps({'ema':host})}),patch.object(connector,'authorize_host',return_value=('r1',labels,{'tasks':[]})):
            grant=connector.create_grant('ema',ctx,self.uid)
            with self.assertRaises(connector.ConnectorError): connector.exchange(grant,'b'*32,'ema')
            with self.assertRaises(connector.ConnectorError): connector.exchange(grant,ctx['nonce'],'karel')
            token,*_=connector.exchange(grant,ctx['nonce'],'ema')
            with self.assertRaises(connector.ConnectorError): connector.exchange(grant,ctx['nonce'],'ema')
            row=connector.session_row(token,'session')
            self.assertEqual(connector.verify_row(row)[2]['id'],self.uid)
            with patch.object(connector,'authorize_host',return_value=('r2',labels,{})):
                with self.assertRaises(connector.ConnectorError): connector.verify_row(row)
            self.assertNotEqual(connector.scope_key('ema',ctx,'r1'),connector.scope_key('ema',ctx,'r2'))
            self.assertNotEqual(connector.scope_key('ema',ctx,'r1'),connector.scope_key('karel',ctx,'r1'))

    def test_attachment_archive_and_scope(self):
        import chat_attachments as a
        from werkzeug.datastructures import FileStorage
        from io import BytesIO
        scope='b'*64
        cid=store.new_conversation(self.uid,self.persona,scope=scope)
        files=a.prepare([FileStorage(stream=BytesIO(b'hello'),filename='test.txt')])
        rid=str(uuid.uuid4())
        self.assertEqual(store.begin_turn(self.uid,cid,rid,'File',scope=scope,attachments=files)['state'],'claimed')
        self.assertIsNone(store.attachment_for_user(self.uid,files[0]['id']))
        self.assertEqual(store.attachment_for_user(self.uid,files[0]['id'],scope)['content'],b'hello')
        self.assertEqual(store.get_messages(self.uid,cid,scope)[0]['meta']['attachments'][0]['name'],'test.txt')
        self.assertEqual(store.change_conversation(self.uid,cid,scope,archived=True),'busy')
        store.finish_turn(self.uid,cid,rid,{'output':'ok'},{'ok':True},scope=scope)
        self.assertEqual(store.change_conversation(self.uid,cid,'',title='wrong'),'missing')
        self.assertEqual(store.change_conversation(self.uid,cid,scope,title='new title',archived=True),'ok')
        self.assertEqual(store.list_conversations(self.uid,scope=scope),[])
        self.assertEqual(store.list_conversations(self.uid,scope=scope,archived=True,search='new')[0]['title'],'new title')
        self.assertEqual(store.begin_turn(self.uid,cid,str(uuid.uuid4()),'new',scope=scope)['state'],'archived')
        self.assertEqual(store.change_conversation(self.uid,cid,scope,archived=False),'ok')
        self.assertEqual(store.delete_conversation(self.uid,cid,scope),1)
        self.assertIsNone(store.attachment_for_user(self.uid,files[0]['id'],scope))

    def test_panel_attachment_followup_and_isolation(self):
        import chat_attachments as a
        from io import BytesIO
        from werkzeug.datastructures import FileStorage
        cid=store.new_conversation(self.uid,self.persona)
        other=store.new_conversation(self.uid,self.persona)
        files=a.prepare([FileStorage(stream=BytesIO(b"private panel value"),filename="panel.txt")])
        rid=str(uuid.uuid4())
        self.assertEqual(store.begin_turn(self.uid,cid,rid,"Soubor",attachments=files,page_context_key="profile")["state"],"claimed")
        store.finish_turn(self.uid,cid,rid,{"output":"ok"},{"ok":True})
        self.assertEqual(store.attachment_for_user(self.uid,files[0]["id"])["content"],b"private panel value")
        self.assertEqual(store.get_messages(self.uid,cid)[0]["meta"]["attachments"][0]["id"],files[0]["id"])
        follow=store.begin_turn(self.uid,cid,str(uuid.uuid4()),"Co je v souboru?")
        self.assertEqual(follow["previous_attachments"][0]["text"],"private panel value")
        self.assertEqual(store.begin_turn(self.uid,other,str(uuid.uuid4()),"Dotaz")["previous_attachments"],[])
        self.assertIsNone(store.attachment_for_user(self.uid,files[0]["id"],"c"*64))

    def test_local_accounts_separate_and_unique(self):
        import chat_migrations
        from werkzeug.security import generate_password_hash,check_password_hash
        chat_migrations.migrate()
        email='local-'+uuid.uuid4().hex+'@example.test'
        hashed=generate_password_hash('test-local-password',method='scrypt:32768:8:1')
        uid=store.create_local_user(email,hashed,10000)
        try:
            self.assertIsNone(store.user_by_id(uid)['fresh_user_id'])
            self.assertEqual(store.user_by_id(uid)['role'],'user')
            self.assertTrue(check_password_hash(store.local_credentials(email)['password_hash'],'test-local-password'))
            with self.assertRaises(ValueError):store.create_local_user(email,hashed,10000)
            central=store.user_by_id(self.uid)
            with self.assertRaises(ValueError):store.create_local_user(central['email'],hashed,10000)
            cid=store.new_conversation(uid,self.persona)
            for i in range(30):
                # Deleting history cannot reset the tester daily counter.
                rid=str(uuid.uuid4())
                self.assertEqual(store.begin_turn(uid,cid,rid,'Test')['state'],'claimed')
                store.finish_turn(uid,cid,rid,{'output':'ok'},{'ok':True})
                store.delete_conversation(uid,cid)
                cid=store.new_conversation(uid,self.persona)
            self.assertEqual(store.begin_turn(uid,cid,str(uuid.uuid4()),'Test')['state'],'tester_daily_limit')
        finally:
            with store.transaction() as cur:cur.execute('DELETE FROM chat_users WHERE id=%s',(uid,))


@unittest.skipUnless(os.getenv('CHAT_TEST_MARIADB')=='1','CI disposable MariaDB only')
class ConversationShareTests(unittest.TestCase):
    def test_owned_snapshot_rotation_and_revocation(self):
        import chat_migrations
        chat_migrations.migrate()
        with store.transaction() as cur:
            users=[]
            for _ in range(2):
                fresh_id=uuid.uuid4().int % (2**62)
                cur.execute("INSERT INTO chat_users(fresh_user_id,email,display_name,privacy_ack_at) VALUES(%s,%s,'Test',UTC_TIMESTAMP())",(fresh_id,'share-'+str(fresh_id)+'@example.test'))
                users.append(cur.lastrowid)
        try:
            cid=store.new_conversation(users[0],{})
            with store.transaction() as cur:
                cur.execute("INSERT INTO chat_messages(conversation_id,role,content,metadata_json) VALUES(%s,'user',%s,%s)",(cid,"<script>alert(1)</script>","{\"private\":\"metadata\"}"))
            self.assertIsNone(store.create_conversation_share(users[1],cid))
            self.assertIsNone(store.create_conversation_share(users[0],store.new_conversation(users[0],{},scope='a'*64)))
            token=store.create_conversation_share(users[0],cid)
            snap=store.read_conversation_share(token)
            self.assertEqual(snap["messages"][0]["content"],"<script>alert(1)</script>")
            self.assertNotIn("metadata",str(snap))
            self.assertIsNone(store.revoke_conversation_share(users[1],cid))
            new=store.create_conversation_share(users[0],cid)
            self.assertNotEqual(token,new);self.assertIsNone(store.read_conversation_share(token))
            self.assertTrue(store.revoke_conversation_share(users[0],cid));self.assertIsNone(store.read_conversation_share(new))
            token=store.create_conversation_share(users[0],cid)
            with store.transaction() as cur:
                cur.execute("UPDATE chat_conversation_shares SET expires_at=UTC_TIMESTAMP()-INTERVAL 1 SECOND WHERE conversation_id=%s",(cid,))
            self.assertIsNone(store.read_conversation_share(token))
            token=store.create_conversation_share(users[0],cid)
            self.assertEqual(store.delete_conversation(users[0],cid),1)
            self.assertIsNone(store.read_conversation_share(token))
        finally:
            with store.transaction() as cur:
                for uid in users:cur.execute("DELETE FROM chat_users WHERE id=%s",(uid,))


@unittest.skipUnless(os.getenv('CHAT_TEST_MARIADB')=='1','CI disposable MariaDB only')
class DiagnosticsStoreTests(unittest.TestCase):
    def test_test_text_explicit_and_bounded(self):
        import chat_diagnostics as d
        import chat_migrations
        chat_migrations.migrate()
        one,two=str(uuid.uuid4()),str(uuid.uuid4())
        d.record("fresh-chat",one,{},"ORDINARY_PRIVATE_ANSWER",[],prompt="ORDINARY_PRIVATE_PROMPT")
        d.record("fresh-chat",two,{},"TEST_ANSWER",[],test=True,prompt="TEST_QUESTION")
        try:
            rows=d.events("events","fresh-chat",limit=50)
            self.assertNotIn("ORDINARY_PRIVATE",json.dumps(rows))
            self.assertNotIn("TEST_ANSWER",json.dumps(rows))
            rows=d.events("tests","fresh-chat",limit=50,include_test=True)
            self.assertIn("TEST_ANSWER",json.dumps(rows))
            self.assertIn("TEST_QUESTION",json.dumps(rows))
        finally:
            with store.transaction() as cur:cur.execute("DELETE FROM chat_diagnostic_events WHERE request_id IN (%s,%s)",(one,two))

