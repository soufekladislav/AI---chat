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
    def test_directory_only_no_external_provider(self):
        with patch("chat_search.engine_search_available",return_value=True):
            result=s.select_sources("Představ aplikace Fresh Crackers",[],config=self.config())
            self.assertTrue(any(x["name"]=="Eda" for x in result["profiles"]))
            self.assertTrue(result["internet_configured"])
            self.assertFalse(result["search_requested"])
            self.assertTrue(all(x["source_kind"]=="directory" for x in result["results"]))
    def test_disabled_advisor(self):
        with patch("chat_search.advisor_enabled",return_value=True) as enabled:
            result=s.select_sources("/web test",[],advisor_knowledge={},allowed=False)
            self.assertFalse(result["internet_configured"]);enabled.assert_not_called()
    def test_merge_engine_results_preserves_local_ids(self):
        local={"results":[{"lookup_id":"1","title":"Own","url":"https://own.example/","source_kind":"core","source_origin":"https://own.example","type":"page"}],"internet_configured":True}
        external={"lookup_id":"2","title":"External","url":"https://example.test/shop","source_kind":"web","source_origin":"https://example.test","type":"page"}
        result=s.merge_engine_sources(local,{"search":{"status":"ok"},"public_search":{"external_status":"ok","search_requested":True,"results":local["results"]+[external,dict(external,lookup_id="1"),dict(external,lookup_id="3",url="javascript:bad")]}})
        self.assertEqual(len(result["results"]),2)
        reply,cards=s.render_results(result,"[[lookup:1]] [[lookup:2]] [[lookup:99]]")
        self.assertIn("https://example.test/shop",reply)
        self.assertEqual([x["source_kind"] for x in cards],["core","web"])
        self.assertNotIn("lookup:",reply)
    def test_multi_search_preserves_all_citation_ids(self):
        rows=[{"lookup_id":str(i),"source_kind":"web","title":"České údaje "+str(i),"url":"https://example.test/zdroj/"+str(i)} for i in range(1,21)]
        merged=s.merge_engine_sources({"results":[]},{"public_search":{"external_status":"ok","search_requested":True,"workflow":"research","incomplete":True,"results":rows}})
        self.assertEqual(len(merged["results"]),20)
        self.assertEqual(merged["workflow"],"research")
        self.assertTrue(merged["incomplete"])
        reply,cards=s.render_results(merged,"[[lookup:6]] [[lookup:20]]")
        self.assertIn("https://example.test/zdroj/6",reply)
        self.assertIn("https://example.test/zdroj/20",reply)
        self.assertEqual(len(cards),2)
    def test_old_engine_is_not_live_search(self):
        local={"results":[],"internet_configured":True}
        result=s.merge_engine_sources(local,{"output":"plain answer"})
        self.assertEqual(result["external_status"],"unavailable")
        self.assertIn("nebylo",s.disclose_unavailable(result,"answer"))
    def test_block_private_network(self):
        with patch.dict(os.environ,{"FRESH_CORE_SEARCH_KEYS_JSON":json.dumps({"https://example.test":"x"*40})}),patch("chat_search.socket.getaddrinfo",return_value=[(2,1,6,"",("127.0.0.1",443))]),patch("chat_search.http.client.HTTPSConnection") as conn:
            self.assertEqual(s.core_lookup({"origin":"https://example.test","core":True},"test"),[])
            conn.assert_not_called()
    def test_capability_is_not_purchase_request(self):
        self.assertTrue(s.capability_question("Umíš vyhledávat na internetu?"))
        self.assertFalse(s.capability_question("Můžeš mi doporučit produkty na internetu?"))
    def test_core_projection_and_reject_cross_site(self):
        key="x"*40;host="https://example.test"
        payload={"success":True,"data":{"schema":"fresh-public-search/1","site":host+"/","as_of":"2026-12-07T00:00:00Z","items":[{"type":"product","title":"Hole","url":host+"/hole","image":host+"/hole.jpg","price":"999 Kč","in_stock":True},{"type":"post","title":"Unrelated","url":"https://other.test/x"}]}}
        with patch.dict(os.environ,{"FRESH_CORE_SEARCH_KEYS_JSON":json.dumps({host:key})}),patch("chat_search.socket.getaddrinfo",return_value=[(2,1,6,"",("93.184.216.34",443))]),patch("chat_search.http.client.HTTPSConnection") as factory:
            conn=factory.return_value;response=conn.getresponse.return_value;response.status=200;response.read.return_value=json.dumps(payload).encode()
            rows=s.core_lookup({"origin":host,"core":True},"hole")
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]["price"],"999 Kč");self.assertTrue(rows[0]["in_stock"])
    def test_engine_payload_single_call(self):
        import app as chat
        with patch.object(chat,"ENGINE_API_KEY","synthetic-engine-key"),patch("app.httpx.Client") as factory:
            client=factory.return_value.__enter__.return_value
            response=client.post.return_value;response.is_error=False;response.json.return_value={"status":"completed","output":"ok"}
            chat._engine_request("/web test",[],request_id="test-id",public_search={"results":[],"internet_configured":True})
            client.post.assert_called_once()
            self.assertEqual(client.post.call_args.kwargs["json"]["operation"],"chat.auto")
            self.assertEqual(client.post.call_args.kwargs["json"]["prompt"],"/web test")
            self.assertEqual(client.post.call_args.kwargs["headers"]["Authorization"],"Bearer synthetic-engine-key")

    def test_disabled_search_disclosure_and_local_source(self):
        with patch("chat_search.advisor_enabled",return_value=False):
            result=s.select_sources("/web test",[],advisor_knowledge={},allowed=False)
            self.assertTrue(result["search_requested"])
            self.assertEqual(result["external_status"],"unavailable")
            self.assertIn("nebylo",s.disclose_unavailable(result,"answer"))
            result=s.select_sources("Najdi karbonové kolo",[],advisor_knowledge={"sources":[{"type":"product","title":"Karbonové kolo"}]},allowed=False)
            self.assertFalse(result["search_requested"])

    def test_domain_and_old_attachment_policy(self):
        prompt="Tak už umíš vyhledávat na internetu? Najdi mi informace o projektu [www.adrenalinerace.eu](http://www.adrenalinerace.eu/)"
        self.assertTrue(s.independent_public_search(prompt))
        self.assertFalse(s.independent_public_search("Najdi na internetu informace z přiloženého obrázku"))
        self.assertFalse(s.independent_public_search("Najdi https://example.com/private?token=abc"))
        cfg=self.config()
        cfg["sites"].append(s.profile("Adrenaline Race","https://adrenalinerace.eu","Sportovní komunita","sport"))
        with patch("chat_search.engine_search_available",return_value=True):
            result=s.select_sources(prompt,[],config=cfg)
        self.assertEqual(result["target_domain"],"adrenalinerace.eu")
        self.assertEqual([x["title"] for x in result["results"]],["Adrenaline Race"])
        local=dict(result,results=[],profiles=[])
        merged=s.merge_engine_sources(local,{"public_search":{"external_status":"ok","search_requested":True,"results":[{"lookup_id":"1","source_kind":"web","url":"https://www.mmdecin.cz/test","title":"Other project"}]}})
        self.assertEqual(merged["results"],[])
        self.assertIn("nemám ověřené podklady",s.disclose_unavailable(merged,"vymyšlený projekt"))

    def test_natural_named_lookup_and_language(self):
        cfg=self.config()
        with patch("chat_search.engine_search_available",return_value=True):
            result=s.select_sources("Co je Fresh Crackers?",[],config=cfg)
        self.assertEqual(result["target_domain"],"freshcrackers.cz")
        self.assertEqual(result["subject"],"Fresh Crackers")
        self.assertTrue(result["internet_configured"])
        self.assertTrue(s.plan_search("Popiš mi o čem je projekt Adrenaline Race.")["wanted"])
        self.assertTrue(s.independent_public_search("Popiš mi o čem je projekt Adrenaline Race."))
        self.assertFalse(s.plan_search("Co je marketingová strategie?")["wanted"])
        local={"results":[],"target_domain":"","subject":"Fresh Crackers","language":"cs","internet_configured":True}
        merged=s.merge_engine_sources(local,{"public_search":{"search_requested":True,"external_status":"ok","results":[{"lookup_id":"1","source_kind":"web","title":"Fresh Crackers Тенденции использования веб-технологий","url":"https://trends.example.com/ru/"},{"lookup_id":"2","source_kind":"web","title":"Fresh Crackers marketing","url":"https://example.com/fresh"}]}})
        self.assertEqual([r["lookup_id"] for r in merged["results"]],["2"])

    def test_local_discovery_and_public_followup(self):
        history=[{"role":"user","content":"Víš o nějaké sauně v Duchcově?"}]
        self.assertTrue(s.plan_search(history[0]["content"])["wanted"])
        self.assertTrue(s.independent_public_search(history[0]["content"]))
        second=s.plan_search("Veřejnou saunu. Prostě nějakou, kde bych se ohřál.",history)
        self.assertTrue(second["wanted"]);self.assertIn("Duchcově",second["query"])
        history.append({"role":"user","content":"Veřejnou saunu. Prostě nějakou, kde bych se ohřál."})
        third=s.plan_search("Klidně i okolí.",history)
        self.assertTrue(third["wanted"]);self.assertIn("Duchcově",third["query"]);self.assertIn("Veřejnou saunu",third["query"])
        self.assertFalse(s.plan_search("Díky.",history)["wanted"])
        self.assertFalse(s.plan_search("Co je marketingová strategie?",history)["wanted"])
        self.assertFalse(s.relevant_own([{"title":"Článek o sauně","type":"post"}],third))
        self.assertNotIn("heslo",s.plan_search("Konkrétně",[{"role":"user","content":"Najdi heslo k API a saunu"}])["query"])

    def test_purchase_and_local_service_context(self):
        history=[{"role":"user","content":"Chtěl bych dárky na hory."},{"role":"user","content":"Návrhy dárků pro rodiče kolem 70 let, pro zdraví a motivaci k pohybu."},{"role":"user","content":"A doporučil bys něco?"}]
        p=s.plan_search("Ne, chtěl bych konkrétně, nemám čas běhat po obchodech.",history)
        self.assertTrue(p["wanted"]);self.assertIn("rodiče",p["query"]);self.assertIn("pohybu",p["query"])
        history=[{"role":"user","content":"A vyhledávat v internetu umíš? Když bych chtěl někoho, kdo opravuje trouby v Teplicích?"}]
        p=s.plan_search("Tak mi najdi ten kdo opravuje vestavěné trouby.",history)
        self.assertTrue(p["wanted"]);self.assertIn("Teplicích",p["query"])
        self.assertFalse(s.capability_question(history[0]["content"]))

    def test_selected_category_and_rejected_location(self):
        h=[{"role":"user","content":"Co bych měl svým rodičům koupit k Vánocům? Je jim 70 let a mají všechno."},{"role":"user","content":"Myslel jsem něco tak za 500 Kč pro každého..."}]
        q="Asi spotřební.... Ale čaj. Asi se mi to nechce hledat, potřebuji poradit a najít. Nemám čas procházet obchody..."
        p=s.plan_search(q,h)
        self.assertIn("čaj",p["query"]);self.assertIn("500 Kč",p["query"])
        self.assertTrue(s.focus_relevant({"title":"Čajová kolekce Sonnentor"},p))
        self.assertFalse(s.focus_relevant({"title":"Motorola Edge 50 Fusion"},p))
        h.append({"role":"user","content":q})
        p=s.plan_search("Promiň, to moc dobrá rada není. Do Bruselu nepojedou, Motorola je blbost. To mi nemůžeš poslat typ na produkt?",h)
        self.assertTrue(p["wanted"]);self.assertIn("čaj",p["query"]);self.assertNotIn("Motorola",p["query"])
        p=s.plan_search("A sauna? Nepojedu do Teplic, ale zůstanu v Duchcově.",[{"role":"user","content":"Hledám bazén v Teplicích."}])
        self.assertTrue(p["wanted"]);self.assertIn("Duchcově",p["query"]);self.assertNotIn("Teplic",p["query"])
        self.assertFalse(s.focus_relevant({"title":"Sauna Aquacentrum Teplice"},p))

    def test_no_unused_fallback_cards(self):
        row={"lookup_id":"1","title":"Motorola","url":"https://example.test/phone","type":"page","source_kind":"web","source_origin":"https://example.test"}
        reply,cards=s.render_results({"results":[row]},"Nemám relevantní produkty.",fallback=True)
        self.assertEqual(reply,"Nemám relevantní produkty.")
        self.assertEqual(cards,[])


    def test_delegation_service_and_followup(self):
        h=[{"role":"user","content":"Potřebuji někomu předat práci na sociálních sítích."}]
        first=s.plan_search(h[0]["content"])
        self.assertTrue(first["wanted"]);self.assertTrue(first["purchase"]);self.assertTrue(first["service_need"])
        p=s.plan_search("Vím co dělám, jen potřebuji někoho, kdo prostě bude dělat sítě.",h)
        self.assertTrue(p["wanted"]);self.assertIn("sociálních",p["query"])
        product={"title":"Obsahový specialista","excerpt":"Příspěvky na sociální sítě","type":"product"}
        self.assertTrue(s.relevant_own([product],p))
        self.assertFalse(s.relevant_own([{"title":"Strategie firmy","type":"product","excerpt":"Práce specialisty"}],p))
        self.assertFalse(s.relevant_own([dict(product,type="post")],p))
        self.assertFalse(s.plan_search("Jak funguje plánování obsahu?")["wanted"])

    def test_named_options_use_verified_urls_without_extra_candidates(self):
        rows=[{"lookup_id":"1","title":"Veřejná sauna","url":"https://example.test/sauna","type":"page"},
              {"lookup_id":"2","title":"Bazén a sauna","url":"https://example.test/bazen","type":"page"},
              {"lookup_id":"3","title":"Motorola","url":"https://example.test/unused","type":"page"}]
        reply,cards=s.render_results({"results":rows},"- **Veřejná sauna** – první možnost [[lookup:1]]\n- **Bazén a sauna** – druhá možnost")
        self.assertIn(rows[0]["url"],reply);self.assertIn(rows[1]["url"],reply)
        self.assertNotIn(rows[2]["url"],reply)
        self.assertEqual(len(cards),2)
        reply,cards=s.render_results({"results":rows},"Zvol jednu možnost.",fallback=True)
        self.assertEqual(cards,[])


def test_public_facts_and_referenced_lookup_regression():
    question='Jaké jsou platy veřejných cinitelu a politiků v ČR?'
    history=[{'role':'user','content':question},{'role':'assistant','content':'Nemám ověřené údaje; assistant-only detail'}]
    assert s.plan_search(question)['wanted']
    plan=s.plan_search('Dohledej mi to prosím.',history)
    assert plan['wanted'] and plan['explicit'] and plan['continued'] and plan['query']==question
    assert not s.plan_search('Dohledej mi to prosím.')['query']
    assert not s.plan_search('Dohledej mi to prosím.',history+[{'role':'user','content':'Napiš mi básničku.'}])['query']
    assert not s.plan_search('Dohledej mi to prosím.',history+[{'role':'user','content':'Jaké jsou platy v interní tabulce?'}])['query']
    assert not s.independent_public_search('Dohledej mi to prosím.')
    assert s.plan_search('Dohledej ceny kol na internetu')['safe']
    assert not s.plan_search('Jak funguje marketingová strategie?')['wanted']


def test_feature_web_switch_preserves_existing_source_registry():
    cfg={"sites":[dict(s.DEFAULT_SITES[0])],"web_enabled":True,"advisor_shared":True}
    with patch("chat_store.transaction") as transaction:
        cursor=transaction.return_value.__enter__.return_value
        cursor.fetchone.return_value={"config_json":json.dumps(cfg)}
        result=s.set_search_flag("web_enabled",False)
        assert result["web_enabled"] is False
        assert result["advisor_shared"] is True
        assert result["sites"]==cfg["sites"]
        assert json.loads(cursor.execute.call_args.args[1][0])==result


class StabilizationSearchTests(unittest.TestCase):
    def test_public_facts_and_referenced_lookup(self):
        test_public_facts_and_referenced_lookup_regression()
    def test_switch_preserves_sources(self):
        test_feature_web_switch_preserves_existing_source_registry()
