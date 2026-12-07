import os,unittest,json
from unittest.mock import patch
os.environ.setdefault("CHAT_SESSION_SECRET","test-only-secret-do-not-use-in-production")
import chat_search as s

class SearchTests(unittest.TestCase):
    def config(self):
        return {"sites":[dict(x) for x in s.DEFAULT_SITES],"web_enabled":True,"advisor_shared":False}
    def test_auto_and_followup(self):
        self.assertTrue(s.plan_search("Sháním dárky na hory")["wanted"])
        self.assertFalse(s.plan_search("Ahoj")["wanted"])
        self.assertIn("dárky",s.plan_search("Konkrétně, nemám čas", [{"role":"user","content":"Sháním dárky na hory"}])["query"])
        self.assertFalse(s.plan_search("Najdi heslo k API")["safe"])
    def test_directory_without_paid_search(self):
        with patch("chat_advisor.web_lookup") as web:
            result=s.select_sources("Představ aplikace Fresh Crackers",[],config=self.config())
            self.assertTrue(any(x["name"]=="Eda" for x in result["profiles"]))
            web.assert_not_called()
    def test_web_auto_and_disabled_advisor(self):
        row={"title":"Test","url":"https://example.test/shop","excerpt":"Test"}
        with patch.dict(os.environ,{"FRESH_SEARCH_API_KEY":"test-key-not-real-123"}),patch("chat_advisor.web_lookup",return_value={"status":"ok","results":[row]}) as web:
            result=s.select_sources("Najdi konkrétní dárek",[],config=self.config())
            self.assertEqual(result["external_status"],"ok")
            reply,cards=s.render_results(result,"[[lookup:1]]")
            self.assertIn("https://example.test/shop",reply)
            self.assertEqual(cards[0]["source_kind"],"web")
            web.reset_mock()
            result=s.select_sources("/web test",[],advisor_knowledge={},advisor_key="test-key-not-real-123",allowed=False)
            self.assertEqual(result["external_status"],"unavailable");web.assert_not_called()
    def test_own_first(self):
        with patch("chat_advisor.web_lookup") as web:
            result=s.select_sources("Sháním karbonové kolo",[],advisor_knowledge={"sources":[{"type":"product","title":"Karbonové kolo"}]},advisor_key="test-key")
            self.assertEqual(result["external_status"],"not_requested");web.assert_not_called()
    def test_block_private_network(self):
        with patch.dict(os.environ,{"FRESH_CORE_SEARCH_KEYS_JSON":json.dumps({"https://example.test":"x"*40})}),patch("chat_search.socket.getaddrinfo",return_value=[(2,1,6,"",("127.0.0.1",443))]),patch("chat_search.http.client.HTTPSConnection") as conn:
            self.assertEqual(s.core_lookup({"origin":"https://example.test","core":True},"test"),[])
            conn.assert_not_called()
    def test_sensitive_query_no_network(self):
        with patch.dict(os.environ,{"FRESH_SEARCH_API_KEY":"test-key-not-real-123"}),patch("chat_advisor.web_lookup") as web:
            result=s.select_sources("Najdi účet user@example.com",[],config=self.config())
            self.assertEqual(result["external_status"],"not_sent");web.assert_not_called()

    def test_explicit_own_search_does_not_spend_brave(self):
        with patch("chat_advisor.web_lookup") as web:
            result=s.select_sources("Najdi karbonové kolo",[],advisor_knowledge={"sources":[{"type":"product","title":"Karbonové kolo"}]},advisor_key="test-key")
            self.assertEqual(result["external_status"],"not_requested")
            web.assert_not_called()
    def test_capability_is_not_purchase_request(self):
        self.assertTrue(s.capability_question("Umíš vyhledávat na internetu?"))
        self.assertFalse(s.capability_question("Můžeš mi doporučit produkty na internetu?"))
    def test_external_card_no_fabricated_refs(self):
        data={"results":[{"lookup_id":"1","title":"Test","url":"https://example.test/offer","type":"product","price":"199 CZK","source_kind":"web","source_origin":"https://example.test"}]}
        reply,cards=s.render_results(data,"[[lookup:99]] a [[lookup:1]]")
        self.assertNotIn("lookup:",reply)
        self.assertEqual(len(cards),1)
        self.assertEqual(cards[0]["price"],"199 CZK")
    def test_core_projection_and_reject_cross_site(self):
        from unittest.mock import MagicMock
        key="x"*40;host="https://example.test"
        payload={"success":True,"data":{"schema":"fresh-public-search/1","site":host+"/","as_of":"2026-12-07T00:00:00Z","items":[{"type":"product","title":"Hole","url":host+"/hole","image":host+"/hole.jpg","price":"999 Kč","in_stock":True},{"type":"post","title":"Unrelated","url":"https://other.test/x"}]}}
        with patch.dict(os.environ,{"FRESH_CORE_SEARCH_KEYS_JSON":json.dumps({host:key})}),patch("chat_search.socket.getaddrinfo",return_value=[(2,1,6,"",("93.184.216.34",443))]),patch("chat_search.http.client.HTTPSConnection") as factory:
            conn=factory.return_value;response=conn.getresponse.return_value;response.status=200;response.read.return_value=json.dumps(payload).encode()
            rows=s.core_lookup({"origin":host,"core":True},"hole")
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]["price"],"999 Kč");self.assertTrue(rows[0]["in_stock"])
            self.assertEqual(conn.request.call_args.args[1],"/wp-json/fresh-core/v1/public-search?q=hole")
            self.assertEqual(conn.request.call_args.kwargs["headers"]["X-Fresh-Core-Key"],key)

    def test_deepseek_contract_no_fake_product_data(self):
        item={"title":"Test výrobek","url":"https://example.test/offer","snippet":"Popis","summary":"Delší kontext pro model","site_icon":"https://example.test/favicon.ico","date":"2026-12-07T01:00:00Z","content":"not requested"}
        with patch("chat_search.httpx.Client") as factory:
            client=factory.return_value.__enter__.return_value
            response=client.stream.return_value.__enter__.return_value
            response.status_code=200;response.iter_bytes.return_value=[json.dumps({"results":[item,dict(item,url="https://evil.test/wp-admin/"),dict(item,url="https://example.test/offer")]}).encode()]
            out=s.deepseek_lookup("test-key","český dotaz")
            self.assertEqual(out["status"],"ok")
            self.assertEqual(len(out["results"]),1)
            row=out["results"][0]
            self.assertEqual(row["summary"],item["summary"])
            self.assertEqual(row["source_date"],item["date"])
            for field in ("image","price","in_stock","content","site_icon"):
                self.assertNotIn(field,row)
            self.assertEqual(client.stream.call_args.args,("POST","https://api.deepseek.com/v1/tools/search"))
            self.assertEqual(client.stream.call_args.kwargs["json"],{"query":"český dotaz","count":5,"need_content":False})
            self.assertEqual(client.stream.call_args.kwargs["headers"]["Authorization"],"Bearer test-key")
    def test_deepseek_selection_and_no_fallback(self):
        cfg=dict(self.config(),provider="deepseek")
        with patch.dict(os.environ,{"FRESH_DEEPSEEK_SEARCH_API_KEY":"test-key-not-real-123","FRESH_SEARCH_API_KEY":"another-test-key"}),patch("chat_search.deepseek_lookup",return_value={"status":"unavailable","results":[]}) as ds,patch("chat_advisor.web_lookup") as brave:
            result=s.select_sources("Najdi dárek na hory",[],config=cfg)
            self.assertEqual(result["provider"],"deepseek")
            ds.assert_called_once();brave.assert_not_called()
            ds.reset_mock()
            result=s.select_sources("Najdi dárek na hory",[],advisor_knowledge={},advisor_provider="deepseek",advisor_key="test-key",allowed=False)
            ds.assert_not_called();brave.assert_not_called()
            self.assertEqual(result["external_status"],"unavailable")
    def test_legacy_and_shared_provider(self):
        from chat_advisor import search_connection
        self.assertEqual(s.validate_settings(self.config())["provider"],"brave")
        with patch.dict(os.environ,{"FRESH_DEEPSEEK_SEARCH_API_KEY":"test-key-not-real-123","FRESH_ADVISOR_SEARCH_KEYS_JSON":json.dumps({"legacy":"legacy-brave-key-123"})}),patch("chat_search.settings",return_value=dict(self.config(),provider="deepseek",advisor_shared=True)):
            self.assertEqual(search_connection("legacy"),("brave","legacy-brave-key-123"))
            self.assertEqual(search_connection("new"),("deepseek","test-key-not-real-123"))
    def test_deepseek_bounds_and_single_attempt(self):
        with patch("chat_search.httpx.Client") as factory:
            client=factory.return_value.__enter__.return_value
            response=client.stream.return_value.__enter__.return_value
            response.status_code=429
            self.assertEqual(s.deepseek_lookup("test-key","český "*100)["status"],"unavailable")
            self.assertLessEqual(len(client.stream.call_args.kwargs["json"]["query"]),128)
            client.stream.assert_called_once()
