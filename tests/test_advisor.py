"""Advisor v2 contract and MariaDB isolation. Engine calls are mocked, never paid."""
import os,unittest,uuid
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
