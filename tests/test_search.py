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
