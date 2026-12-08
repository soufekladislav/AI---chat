import unittest
from chat_dialogue import DIALOGUE_POLICY,chat_instruction,select_scenarios

class DialogueTests(unittest.TestCase):
    def test_same_policy_independent_of_personality(self):
        for base in ("Friendly assistant", "Technical assistant"):
            self.assertTrue(chat_instruction(base,"dárky",[]).startswith(DIALOGUE_POLICY))
    def test_latest_intent_beats_older_topic(self):
        scenarios="Hory: Plánuj výlet.\nDárky: Sestav nabídku podle příjemce."
        history=[{"role":"user","content":"hory"},{"role":"assistant","content":"hory hory hory"}]
        chosen=select_scenarios(scenarios,"Spíše dárky",history,38)
        self.assertEqual(chosen,"Dárky: Sestav nabídku podle příjemce.")
    def test_alias_metadata_not_instruction(self):
        self.assertEqual(select_scenarios("Vandr: poraď. | hledat: batoh","vandr",[],100),"Vandr: poraď.")
    def test_advisor_uses_identical_policy(self):
        from chat_advisor import advisor_instruction
        cfg={"name":"Paja","tone":"T"*600,"instruction":"Z"*1480+" END_OF_BUSINESS_RULE","scenarios":"Vandr: nabídni vybavení. | hledat: batoh"}
        result=advisor_instruction(cfg,"https://advisor.example.test","vandr",[])
        self.assertTrue(result.startswith(DIALOGUE_POLICY))
        self.assertIn("END_OF_BUSINESS_RULE",result)
        self.assertLessEqual(len(result),3900)

    def test_long_context_keeps_referenced_old_user_fact(self):
        from chat_dialogue import context_bundle
        history=[{"id":1,"role":"user","content":"Rozpočet pro dárky 1000 Kč na osobu."}]
        history.extend({"id":i,"role":"assistant" if i%2==0 else "user","content":"Jiná zpráva "+str(i)} for i in range(2,65))
        recent,work=context_bundle("Kolik byl rozpočet na dárky?",history)
        self.assertLessEqual(len(recent),10)
        self.assertEqual(work["older_messages"][0]["message_ref"],"1")
        self.assertIn("1000 Kč",work["older_messages"][0]["excerpt"])
        self.assertGreater(work["omitted_older_count"],0)
        self.assertLessEqual(len(work["older_messages"]),6)
    def test_short_followup_preserves_previous_user_goal_without_inference(self):
        from chat_dialogue import context_bundle
        history=[{"id":"old","role":"user","content":"Dárky pro rodiče, nikoli výlet."}]+[{"role":"assistant","content":"Text "+str(i)} for i in range(11)]
        recent,work=context_bundle("A konkrétně?",history)
        self.assertEqual(work["older_messages"][0]["message_ref"],"old")
        self.assertIn("nikoli výlet",work["older_messages"][0]["excerpt"])
        self.assertNotIn("intent",work)
    def test_context_is_bounded_and_excludes_system_rows(self):
        from chat_dialogue import context_bundle
        recent,work=context_bundle("téma",[{"role":"system","content":"invalid"}]+[{"role":"user","content":"téma "*1000} for _ in range(130)])
        self.assertLessEqual(sum(len(x["content"]) for x in recent),18000)
        self.assertLessEqual(sum(len(x["excerpt"]) for x in work["older_messages"]),6000)
        self.assertNotIn("invalid",str(work))

    def test_shared_preflight_and_decision_output(self):
        for phrase in ("Jasné zadání splň rovnou","stručně shrň pochopení","jednu cílenou otázku","2–3 relevantní možnosti","zachovej neovlivněné části","Vision/OCR zde zatím nejsou aktivní"):
            self.assertIn(phrase,DIALOGUE_POLICY)
        from chat_advisor import advisor_instruction
        cfg={"name":"Pája","tone":"T"*600,"instruction":"Z"*1480+" END_OF_BUSINESS_RULE","scenarios":"Vandr: nabídni vybavení. | hledat: batoh"}
        rules=advisor_instruction(cfg,"https://advisor.example.test","vandr",[],"\nInternetové vyhledávání není dostupné.")
        self.assertTrue(rules.startswith(DIALOGUE_POLICY))
        self.assertIn("END_OF_BUSINESS_RULE",rules)
        self.assertIn("Internetové vyhledávání není dostupné.",rules)
        self.assertLessEqual(len(rules),3900)

    def test_user_refinements_are_explicit_and_bounded(self):
        from chat_dialogue import context_bundle
        history=[{"id":1,"role":"user","content":"Dárky pro rodiče, ne výlet."},
                 {"id":2,"role":"assistant","content":"Neověřená nabídka"},
                 {"id":3,"role":"user","content":"Rozpočet 2000 Kč na osobu."}]
        recent,work=context_bundle("Chci konkrétní výběr.",history)
        self.assertEqual([x["message_ref"] for x in work["recent_user_evidence"]],["1","3"])
        self.assertIn("Rozpočet 2000",work["recent_user_evidence"][1]["excerpt"])
        self.assertNotIn("Neověřená nabídka",str(work["recent_user_evidence"]))
        self.assertLessEqual(sum(len(x["excerpt"]) for x in work["recent_user_evidence"]),2000)


    def test_choice_is_conditional_and_direct_advice_is_direct(self):
        for phrase in ("2–3 relevantní možnosti","přímými ověřenými odkazy","Existuje-li jen jedna","Na konkrétní radu odpověz přímo","Respektuj hotovou strategii"):
            self.assertIn(phrase,DIALOGUE_POLICY)
