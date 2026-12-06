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
