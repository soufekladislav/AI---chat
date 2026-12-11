import os
import unittest
from unittest.mock import patch
os.environ.setdefault("CHAT_SESSION_SECRET","test-only-secret-do-not-use-in-production")
import chat_news_ai as ai
from news_default_sources import DEFAULT_SOURCES

class NewsAITests(unittest.TestCase):
    def test_extract(self):
        raw=("<html><nav>menu</nav><article><p>"+"Test text. "*20+"</p><aside><p>Ad</p></aside></article></html>").encode()
        out=ai.extract_article(raw)
        self.assertIn("Test text",out)
        self.assertNotIn("menu",out)
        self.assertNotIn("Ad",out)
    def test_paywall(self):
        with self.assertRaises(ai.NewsAIError):ai.extract_article(b'<script>{"isAccessibleForFree":false}</script>')
    def test_disabled_no_ai(self):
        with patch.object(ai,"enabled",return_value=False):
            with self.assertRaises(ai.NewsAIError):ai.engine("headlines",["x"])
    def test_seed_unique(self):
        self.assertEqual(len(DEFAULT_SOURCES),len({x[2] for x in DEFAULT_SOURCES}))
    def test_title_translation_ram_and_original(self):
        item={"title":"Test EN","language":"en","translate_titles":True}
        with patch.object(ai,"enabled",return_value=True),patch.object(ai,"engine",return_value={"output":["Test CZ"]}) as call:
            ai.translate_titles([item])
            self.assertEqual(item["title"],"Test EN")
            self.assertEqual(item["title_cs"],"Test CZ")
            ai.translate_titles([dict(item)])
            self.assertEqual(call.call_count,1)


    def test_explicit_chat_configuration_only(self):
        import chat_news
        self.assertTrue(chat_news.configuration_intent("Nastav mi Fresh News podle sportu"))
        self.assertFalse(chat_news.configuration_intent("Co je Fresh News?"))
        self.assertFalse(chat_news.configuration_intent("Nenastavuj Fresh News"))
    def test_proposal_validation(self):
        import chat_news
        with patch.object(ai,"engine",return_value={"output":{"categories":["Sport","unknown"],"regions":"Praha","foreign":False}}):
            self.assertEqual(chat_news.preference_proposal("sport"),{"categories":["Sport"],"regions":"Praha","foreign":False})
