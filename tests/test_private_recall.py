"""Private previous-thread retrieval; no real user, model or public lookup."""
import os
import unittest
from unittest.mock import patch, MagicMock
from datetime import datetime
os.environ.setdefault('CHAT_SESSION_SECRET','test-only-secret-do-not-use-in-production')
import app as chat
from chat_dialogue import private_recall_intent, rank_private_threads, recall_evidence

PROMPT='Rád bych navázal na stavební projekt v Oddolene vodě, dokážeš si dohledat co už jsme si řekli?'
CURRENT='12345678-1234-1234-1234-123456789abc'
SOURCE='12345678-1234-1234-1234-123456789ade'
OTHER='12345678-1234-1234-1234-123456789adf'
RID='12345678-1234-1234-1234-123456789abd'
PERSONA={'assistant_name':'Fresh','avatar_key':'partak','greeting':'Ahoj'}
USER={'id':17,'fresh_user_id':31,'display_name':'Test','email':'test@example.test'}

def row(cid,mid,text,title='Dotační projekt',updated='2026-12-19 13:01:00'):
    return dict(conversation_id=cid,id=mid,role='user',content=text,title=title,updated_at=updated)

ROWS=[row(OTHER,1,'Jaké jsou platy poslanců?',title='Platy politiků'),
      row(SOURCE,2,'Řeším stavební projekt v Odolené Vodě. Wellness, lesní školka, 4 domky.'),
      row(SOURCE,3,'Žadatel firma, domky na pronájem se sociálními službami.'),
      row(SOURCE,4,'Pozemek firma má.')]

class RecallLogic(unittest.TestCase):
    def test_explicit_intent_and_selection(self):
        query=private_recall_intent(PROMPT,[])
        self.assertIsNotNone(query)
        chosen=rank_private_threads(query['terms'],ROWS)
        self.assertEqual(chosen['status'],'matched')
        self.assertEqual(chosen['threads'][0]['conversation_id'],SOURCE)
        evidence=recall_evidence(chosen['threads'][0],ROWS[1:],query['terms'])
        self.assertIn('Pozemek firma má.',str(evidence))
        self.assertNotIn('platy poslanců',str(evidence))
        follow=private_recall_intent('Vůbec, bavíme se o předchozím chatu.',[dict(role='user',content=PROMPT)])
        self.assertEqual(follow,query)
        follow=private_recall_intent('Bavili jsme se o projektu Odolena voda, Středočeský kraj. Zvládneš dohledat?', [{'role':'user','content':PROMPT}])
        self.assertIsNotNone(follow)
    def test_normal_queries_and_current_recap_not_cross_thread(self):
        for msg in ['Vyhledej aktuální platy politiků','Dohledej mi historii Odoleny Vody','Najdi dotační výzvy','Co si pamatuješ o mně?']:
            self.assertIsNone(private_recall_intent(msg,[]),msg)
        self.assertIsNone(private_recall_intent('Připomeň co jsme si řekli.',[dict(role='user',content='Jdeme na výlet.')]))
    def test_ambiguity_and_missing(self):
        q=private_recall_intent(PROMPT,[])['terms']
        tied=ROWS[1:]+[row(OTHER,5,ROWS[1]['content'],title='Dotační projekt')]
        self.assertEqual(rank_private_threads(q,tied)['status'],'ambiguous')
        self.assertEqual(rank_private_threads(['neexistujici'],ROWS)['status'],'not_found')
        self.assertEqual(rank_private_threads(q,[row(OTHER,6,'Stavební projekt v Brně')])['status'],'not_found')
    def test_bounds_and_previous(self):
        result=rank_private_threads([],ROWS)
        self.assertEqual(result['threads'][0]['conversation_id'],OTHER)
        group=rank_private_threads(['stavebni','odolene'],ROWS)['threads'][0]
        source=[dict(id=i,role='assistant',content='x'*3000) for i in range(10,45)]
        data=recall_evidence(group,source,['odolene'])
        self.assertLessEqual(sum(len(x['excerpt']) for x in data['messages']),7500)
        self.assertLessEqual(len(data['messages']),12)

class RecallAPI(unittest.TestCase):
    def setUp(self):
        chat.app.config.update(TESTING=True)
        self.client=chat.app.test_client()
        with self.client.session_transaction() as sess:sess.update(chat_user_id=USER['id'],csrf='recall-test')
        self.addCleanup(patch.stopall)
        patch('chat_store.user_by_id',return_value=USER).start()
        patch('chat_store.get_persona',return_value=PERSONA).start()
        patch('personality.public',side_effect=lambda p:p).start()
        patch('personality.system_instruction',side_effect=lambda base,p:base).start()
        patch('chat_store.conversation_persona',return_value=PERSONA).start()
        patch('chat_store.begin_turn',return_value={'state':'claimed','history':[]}).start()
        patch('chat_store.finish_turn').start()
        patch('chat_diagnostics.record').start()
    def post(self,message=PROMPT):
        return self.client.post('/api/chat',json=dict(message=message,conversation_id=CURRENT,request_id=RID),headers={'X-CSRF-Token':'recall-test'})
    def test_recall_uses_only_owned_source_and_no_web(self):
        with patch('chat_tools.chat_flags',return_value={'chat.memory':True}),patch('chat_store.private_recall_candidates',return_value=ROWS) as candidates,patch('chat_store.private_recall_thread',return_value=ROWS[1:]) as thread,patch('chat_search.select_sources') as search,patch('chat_store.relevant_notes') as notes,patch.object(chat,'_engine_request',return_value={'output':'Navazujeme na wellness.'}) as engine:
            result=self.post()
            self.assertEqual(result.status_code,200)
            self.assertIn('/?conversation='+SOURCE,result.json['reply'])
            candidates.assert_called_once_with(17,CURRENT,private_recall_intent(PROMPT,[])["terms"])
            thread.assert_called_once_with(17,CURRENT,SOURCE,[2,3,4])
            self.assertEqual(engine.call_args.kwargs['private_history']['conversation_id'],SOURCE)
            self.assertNotIn('public_search',engine.call_args.kwargs)
            search.assert_not_called();notes.assert_not_called()
    def test_disabled_no_match_deleted_source_do_not_fall_back_to_web(self):
        for enabled,rows,thread_rows in [(False,ROWS,ROWS[1:]),(True,[],[]),(True,ROWS,[])]:
            with self.subTest(enabled=enabled,rows=len(rows),thread=len(thread_rows)),patch('chat_tools.chat_flags',return_value={'chat.memory':enabled}),patch('chat_store.private_recall_candidates',return_value=rows) as candidates,patch('chat_store.private_recall_thread',return_value=thread_rows),patch('chat_search.select_sources') as search,patch.object(chat,'_engine_request') as engine:
                result=self.post();self.assertEqual(result.status_code,200)
                search.assert_not_called();engine.assert_not_called()
                if not enabled:candidates.assert_not_called()
    def test_shared_reference_and_revoked_token(self):
        token='A'*43
        link='https://chat.freshcrackers.cz/share/'+token
        snapshot={'title':'Dlouhý rozhovor','messages':[{'role':'assistant','content':'Předchozí téma'},{'role':'user','content':'Projekt: wellness a školka v Odolené Vodě.'}]}
        with patch('chat_tools.chat_flags',return_value={'chat.share':True}),patch('chat_store.read_conversation_share',return_value=snapshot) as share,patch('chat_search.select_sources') as search,patch.object(chat,'_engine_request',return_value={'output':'Pokračování'}) as engine:
            result=self.post('Navazujeme na wellness '+link)
            self.assertEqual(result.status_code,200);share.assert_called_once_with(token);search.assert_not_called()
            self.assertIn('Odolené Vodě',str(engine.call_args.kwargs['private_history']))
            self.assertNotIn(token,str(engine.call_args.kwargs['private_history']))
        with patch('chat_tools.chat_flags',return_value={'chat.share':True}),patch('chat_store.read_conversation_share',return_value=None),patch('chat_search.select_sources') as search,patch.object(chat,'_engine_request') as engine:
            result=self.post(link);self.assertEqual(result.status_code,200)
            self.assertIn('vypršel',result.json['reply']);search.assert_not_called();engine.assert_not_called()
    def test_owned_reference_searches_only_selected_thread(self):
        link='https://chat.freshcrackers.cz/?conversation='+SOURCE
        with patch('chat_tools.chat_flags',return_value={'chat.memory':True}),patch('chat_store.owned_conversation',return_value={'title':'Stavba'}),patch('chat_store.private_recall_candidates',return_value=ROWS[1:]) as matches,patch('chat_store.private_recall_thread',return_value=ROWS[1:]),patch('chat_search.select_sources') as search,patch.object(chat,'_engine_request',return_value={'output':'Pokračování'}) as engine:
            result=self.post('Navazujeme na wellness '+link)
            self.assertEqual(result.status_code,200);search.assert_not_called()
            self.assertEqual(matches.call_args.kwargs['selected_id'],SOURCE)
            self.assertEqual(engine.call_args.kwargs['private_history']['conversation_id'],SOURCE)
    def test_share_token_redacted_from_engine_payload(self):
        token='B'*43;url='https://chat.freshcrackers.cz/share/'+token
        response=MagicMock(status_code=200);response.is_error=False;response.json.return_value={'status':'completed','output':'ok'}
        with patch.object(chat,'ENGINE_API_KEY','test-only'),patch('app.httpx.Client') as client:
            remote=client.return_value.__enter__.return_value;remote.post.return_value=response
            chat._engine_request(url,[{'role':'user','content':url}],private_history={'messages':[{'role':'user','excerpt':url}]})
            self.assertNotIn(token,str(remote.post.call_args.kwargs['json']))
    def test_engine_payload_drops_public_search_even_if_supplied(self):
        response=MagicMock(status_code=200);response.is_error=False;response.json.return_value={'status':'completed','output':'ok'}
        evidence={'kind':'private_thread_evidence','messages':[{'role':'user','excerpt':'Private project'}]}
        with patch.object(chat,'ENGINE_API_KEY','test-only'),patch('app.httpx.Client') as client:
            remote=client.return_value.__enter__.return_value
            remote.post.return_value=response
            chat._engine_request('Navazujeme',[],private_history=evidence,public_search={'internet_configured':True})
            body=remote.post.call_args.kwargs['json']
            self.assertEqual(body['context']['private_history'],evidence)
            self.assertNotIn('public_search',body['context'])
            self.assertNotIn('operation',body)

if __name__=='__main__':unittest.main()

