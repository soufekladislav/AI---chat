"""Advisor v2 contract and MariaDB isolation. Engine calls are mocked, never paid."""
import os,unittest,uuid,json
from unittest.mock import patch,MagicMock
os.environ.setdefault("CHAT_SESSION_SECRET","test-only-secret-do-not-use-in-production")
import app as chat
import chat_advisor as advisor
import chat_migrations as migrations
import chat_store as store

def uid():return str(uuid.uuid4())
class AdvisorUnit(unittest.TestCase):
    def test_strict_origin(self):
        for bad in ("http://example.test","https://example.test/","https://a@b.test","https://b.test:443","https://b.test/?x","https://b.test#x","https://localhost"):
            self.assertIsNone(advisor.origin(bad))
        self.assertEqual(advisor.origin("https://a.example.test"),"https://a.example.test")
    def test_prepare_bounded(self):
        data={"message":"test","request_id":uid(),"actor_hash":"a"*64,"actor_kind":"guest","history":[{"role":"system","content":"bad"},{"role":"user","content":"x"*4000}],"knowledge":{"page":"test"}}
        prompt,hist,knowledge,config,digest=advisor.prepare_turn(data)
        self.assertEqual(prompt,"test")
        self.assertEqual(hist,[{"role":"user","content":"x"*2000}])
        self.assertEqual(len(digest),64)
        with self.assertRaises(ValueError):advisor.prepare_turn(dict(data,knowledge={"x":"a"*15000}))
        with self.assertRaises(ValueError):advisor.prepare_turn(dict(data,actor_kind="admin"))
    def test_scenarios_and_external_search_validation(self):
        chosen=advisor.select_scenarios("Dárek: zjisti rozpočet.\nTuristika: doporuč trasu.", "turistika", [], 31)
        self.assertTrue(chosen.startswith("Turistika:"))
        self.assertLessEqual(len(chosen),31)
        for url in ("javascript:alert(1)","https://user:pass@example.com/","https://example.com/a b","https://example.com/<script>","http://localhost/"):
            self.assertEqual(advisor.public_search_url(url),"")
        self.assertEqual(advisor.public_search_url("https://example.com/article"),"https://example.com/article")
        with patch.dict(os.environ,{"FRESH_ADVISOR_SEARCH_KEYS_JSON":"{}"}):
            self.assertEqual(advisor.search_key("site"),"")
        with patch.dict(os.environ,{"FRESH_ADVISOR_SEARCH_KEYS_JSON":json.dumps({"site":"test-key-not-real-123"})}):
            self.assertEqual(advisor.search_key("site"),"test-key-not-real-123")
            self.assertEqual(advisor.search_key("other"),"")
    def test_search_provider_is_fixed_and_bounded(self):
        with patch("chat_advisor.httpx.Client") as engine:
            client=engine.return_value.__enter__.return_value
            response=client.stream.return_value.__enter__.return_value
            response.status_code=200
            response.iter_bytes.return_value=[json.dumps({"web":{"results":[{"title":"<b>Verified</b>","url":"https://example.com/article","description":"A snippet."},{"title":"Bad","url":"javascript:alert(1)"}]}}).encode()]
            result=advisor.web_lookup("test-key","query","cs-CZ")
            self.assertEqual(result["status"],"ok")
            self.assertEqual(result["results"],[{"title":"Verified","url":"https://example.com/article","excerpt":"A snippet."}])
            self.assertEqual(client.stream.call_args.args,("GET","https://api.search.brave.com/res/v1/web/search"))
            self.assertEqual(client.stream.call_args.kwargs["params"]["search_lang"],"cs")
            self.assertEqual(client.stream.call_args.kwargs["headers"]["X-Subscription-Token"],"test-key")
    def test_admin_requires_login_and_role(self):
        client=chat.app.test_client()
        self.assertEqual(client.get("/admin/advisors").status_code,302)
        with client.session_transaction() as s:s["chat_user_id"]=123
        with patch("chat_store.user_by_id",return_value={"id":123,"role":"user"}):
            self.assertEqual(client.get("/admin/advisors").status_code,403)
        with patch("chat_store.user_by_id",return_value={"id":123,"role":"admin"}):
            self.assertEqual(client.post("/admin/advisors/pair",data={"origin":"https://test.example","name":"test"}).status_code,403)

@unittest.skipUnless(os.getenv("CHAT_TEST_MARIADB")=="1","CI MariaDB only")
class AdvisorDatabase(unittest.TestCase):
    def setUp(self):
        self.assertEqual(os.getenv("CHAT_DB_NAME"),"fresh_chat_test")
        migrations.migrate()
        self.client=chat.app.test_client();self.sites=[]
        self.key="fae_"+"k"*43;self.secret="a"*64;self.code="q"*43
    def tearDown(self):
        with store.transaction() as cur:
            for sid in self.sites:
                cur.execute("DELETE FROM chat_advisor_runs WHERE site_id=%s",(sid,))
                cur.execute("DELETE FROM chat_advisor_sites WHERE id=%s",(sid,))
    def site(self):
        sid=uid();self.sites.append(sid);origin="https://"+sid+".example.test";install=uid()
        with store.transaction() as cur:
            cur.execute("INSERT INTO chat_advisor_sites(id,origin,name,pair_hash,pair_expires,guest_limit,member_limit,daily_limit,monthly_limit) VALUES(%s,%s,'Test',%s,UTC_TIMESTAMP()+INTERVAL 30 MINUTE,1,3,2,2)",(sid,origin,advisor.sha(self.code)))
        return {"site_id":sid,"origin":origin,"installation_id":install}
    def pair(self,site):
        with patch("chat_advisor.verify_engine",return_value=200):
            result=self.client.post("/v2/advisor/pair",json=dict(site,pair_code=self.code,engine_key=self.key),headers={"X-Fresh-Advisor-Secret":self.secret})
        self.assertEqual(result.status_code,200,result.get_data(as_text=True))
    def run_turn(self,site,**overrides):
        data=dict(site,request_id=uid(),actor_hash="b"*64,actor_kind="guest",engine_key=self.key,message="test private text",knowledge={"sources":[{"title":"Test","url":site["origin"]+"/article"}]})
        data.update(overrides)
        return self.client.post("/v2/advisor/run",json=data,headers={"X-Fresh-Advisor-Secret":self.secret})
    def test_pair_frame_auth_and_isolation(self):
        site=self.site();self.pair(site)
        self.assertEqual(self.client.get("/advisor/frame?site="+site["site_id"]).headers["Content-Security-Policy"],"frame-ancestors "+site["origin"])
        self.assertEqual(self.client.get("/advisor/frame?site="+uid()).status_code,403)
        self.assertEqual(self.client.post("/v2/advisor/status",json=site).status_code,403)
        with patch("chat_advisor.verify_engine",return_value=200):
            self.assertEqual(self.client.post("/v2/advisor/pair",json=dict(site,pair_code=self.code,engine_key=self.key),headers={"X-Fresh-Advisor-Secret":self.secret}).status_code,403)
        row=advisor.get_site(site["site_id"])
        self.assertEqual(row["engine_hash"],advisor.sha(self.key))
        self.assertEqual(row["secret_hash"],advisor.sha(self.secret))
        self.assertNotEqual(row["engine_hash"],self.key)
        with patch("chat_advisor.httpx.Client") as engine:
            self.assertEqual(self.run_turn(site,engine_key="fae_"+"x"*43).status_code,403)
            self.assertEqual(self.run_turn(site,origin="https://evil.example").status_code,403)
            engine.assert_not_called()
    def test_quota_idempotence_and_receipt(self):
        site=self.site();self.pair(site);other=self.site();self.pair(other)
        rid=uid()
        with patch("chat_advisor.httpx.Client") as engine:
            client=engine.return_value.__enter__.return_value
            response=client.post.return_value;response.status_code=200;response.json.return_value={"status":"completed","output":"answer","run_id":"run-test","estimated_cost_usd":.001,"input_tokens":42,"output_tokens":20,"credits":{"billing_applied":True,"charged":1.25}}
            self.assertEqual(self.run_turn(site,request_id=rid).status_code,200)
            self.assertEqual(self.run_turn(site,request_id=rid).status_code,409)
            self.assertEqual(self.run_turn(site).status_code,429)
            self.assertEqual(self.run_turn(other,request_id=rid).status_code,200)
            self.assertEqual(self.run_turn(site,actor_hash="c"*64).status_code,200)
            self.assertEqual(self.run_turn(site,actor_hash="d"*64).status_code,429)
            self.assertEqual(client.post.call_count,3)
            args=client.post.call_args.kwargs
            self.assertEqual(args["headers"]["Authorization"],"Bearer "+self.key)
            self.assertEqual(args["json"]["project_id"],site["site_id"])
            self.assertEqual(args["json"]["max_cost_usd"],.02)
            self.assertNotIn("chat_identity",args["json"]["context"])
        row=store.fetchone("SELECT * FROM chat_advisor_runs WHERE site_id=%s AND request_id=%s",(site["site_id"],rid))
        self.assertEqual(row["state"],"completed");self.assertEqual(row["cost_microusd"],1000)
        self.assertNotIn("test private text",str(row))
    def test_explicit_search_only_after_quota_and_sources_in_reply(self):
        site=self.site();self.pair(site);rid=uid()
        with patch("chat_advisor.httpx.Client") as engine,patch("chat_advisor.web_lookup",return_value={"status":"ok","results":[{"title":"External result","url":"https://example.com/source","excerpt":"Evidence."}]}) as search,patch.dict(os.environ,{"FRESH_ADVISOR_SEARCH_KEYS_JSON":json.dumps({site["site_id"]:"test-key-not-real-123"})}):
            client=engine.return_value.__enter__.return_value
            response=client.post.return_value;response.status_code=200;response.json.return_value={"status":"completed","output":"Answer","job_id":"job-test","credits":{"billing_applied":True}}
            cfg={"name":"Test Paja","web_search":True,"scenarios":"Turistika: pomoz s trasou."}
            self.assertEqual(self.run_turn(site,request_id=uid(),message="Obecná otázka",advisor=cfg).status_code,200)
            search.assert_not_called()
            self.assertEqual(self.run_turn(site,request_id=uid(),message="/web test",advisor=cfg).status_code,429)
            search.assert_not_called()
            result=self.run_turn(site,request_id=rid,actor_hash="c"*64,message="/web test",advisor=cfg)
            self.assertEqual(result.status_code,200)
            search.assert_called_once_with("test-key-not-real-123","test","")
            self.assertIn("https://example.com/source",result.json["reply"])
            payload=client.post.call_args.kwargs["json"]
            self.assertEqual(payload["prompt"],"test")
            self.assertEqual(payload["context"]["application_context"]["external_search"]["status"],"ok")
            self.assertIn("Turistika",payload["context"]["system_instruction"])
            self.assertEqual(self.run_turn(site,request_id=rid,actor_hash="c"*64,message="/web test",advisor=cfg).status_code,409)
            search.assert_called_once()
        row=store.fetchone("SELECT run_id FROM chat_advisor_runs WHERE site_id=%s AND request_id=%s",(site["site_id"],rid))
        self.assertEqual(row["run_id"],"job-test")
    def test_uncertain_never_retried(self):
        site=self.site();self.pair(site);rid=uid()
        with patch("chat_advisor.httpx.Client") as engine:
            client=engine.return_value.__enter__.return_value
            client.post.side_effect=TimeoutError()
            self.assertEqual(self.run_turn(site,request_id=rid).status_code,502)
            self.assertEqual(self.run_turn(site,request_id=rid).status_code,409)
            client.post.assert_called_once()
        row=store.fetchone("SELECT state FROM chat_advisor_runs WHERE site_id=%s AND request_id=%s",(site["site_id"],rid))
        self.assertEqual(row["state"],"unknown")


class SourceCardTests(unittest.TestCase):
    def test_exact_verified_source_cards(self):
        base="https://advisor.example.test"
        row={"type":"product","url":base+"/bag","title":"Batoh","image":base+"/bag.jpg","price":"500 Kč","in_stock":True}
        knowledge={"sources":[row,dict(row,url="https://evil.example/bag"),dict(row,url=base+"/other",image="https://evil.example/pixel")]}
        self.assertEqual(advisor.source_cards(knowledge,"[Batoh]("+base+"/bag-long)",base),[])
        cards=advisor.source_cards(knowledge,"[Batoh]("+base+"/bag) [Další]("+base+"/other)",base)
        self.assertEqual(len(cards),2)
        self.assertEqual(cards[0]["price"],"500 Kč")
        self.assertEqual(cards[0]["image"],base+"/bag.jpg")
        self.assertEqual(cards[1]["image"],"")


class CommerceInstructionTests(unittest.TestCase):
    def test_operator_instruction_preserved_and_alias_not_prompt(self):
        config={"name":"Paja","tone":"T"*600,"instruction":"Z"*1480+" END_OF_BUSINESS_RULE","scenarios":"Vandr: nabídni vybavení. | hledat: batoh, spacák"}
        result=advisor.advisor_instruction(config,"https://advisor.example.test","vandr",[])
        self.assertIn("END_OF_BUSINESS_RULE",result)
        self.assertIn("Vandr: nabídni vybavení.",result)
        self.assertNotIn("| hledat:",result)
        self.assertLessEqual(len(result),3900)


class BalancedCardReferenceTests(unittest.TestCase):
    def test_verified_id_and_canonical_link_cards(self):
        base="https://advisor.example.test"
        product={"source_id":"12","type":"product","url":base+"/bike/","title":"Carbon MTB","image":base+"/bike.jpg","price":"43000 Kč"}
        post={"source_id":"13","type":"post","url":base+"/guide/","title":"Guide","image":base+"/guide.jpg"}
        k={"sources":[product,post,dict(product,source_id="14",url="https://evil.example/bike")]}
        reply=advisor.render_source_references(k,"[[zdroj:12]] [[zdroj:14]] [[zdroj:999]] [Guide](/guide)",base)
        self.assertIn(product["url"],reply)
        self.assertNotIn("evil.example",reply)
        self.assertNotIn("[[zdroj:",reply)
        cards=advisor.source_cards(k,reply,base)
        self.assertEqual([x["type"] for x in cards],["product","post"])
        self.assertEqual(cards[0]["image"],product["image"])
        self.assertEqual(advisor.source_cards(k,"[Wrong](/bike?variant=other)",base),[])


class PublicSearchCardTests(unittest.TestCase):
    def test_indexed_price_and_brave_image_only(self):
        item={"title":"Test product","url":"https://shop.example/offer","description":"Example","thumbnail":{"src":"https://imgs.search.brave.com/test.jpg"},"schemas":[{"@type":"Product","offers":{"price":"999.00","priceCurrency":"CZK"}}]}
        with patch("chat_advisor.httpx.Client") as engine:
            response=engine.return_value.__enter__.return_value.stream.return_value.__enter__.return_value
            response.status_code=200;response.iter_bytes.return_value=[json.dumps({"web":{"results":[item,dict(item,schemas=[],thumbnail={"src":"https://evil.example/track.jpg"})]}}).encode()]
            rows=advisor.web_lookup("test-key","query")["results"]
            self.assertEqual(rows[0]["price"],"999.00 CZK")
            self.assertEqual(rows[0]["type"],"product")
            self.assertIn("image",rows[0])
            self.assertNotIn("price",rows[1]);self.assertNotIn("image",rows[1])
