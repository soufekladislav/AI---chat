import os
import unittest
from unittest.mock import patch
os.environ.setdefault("CHAT_SESSION_SECRET","test-only-secret-do-not-use-in-production")
import chat_news as news

class NewsTests(unittest.TestCase):
    def test_rss_links_only(self):
        data=b"""<rss><channel><item><title>A &amp; B</title><link>https://example.com/a</link><description>secret body</description><pubDate>Fri, 11 Dec 2026 10:00:00 GMT</pubDate></item><item><title>bad</title><link>javascript:alert(1)</link></item></channel></rss>"""
        self.assertEqual(news.parse_feed(data,"https://example.com/feed"),
            [{"title":"A & B","url":"https://example.com/a","date":"2026-12-11T10:00:00+00:00"}])
    def test_atom(self):
        raw=b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Test</title><link href="/story"/><updated>2026-12-11T10:00:00Z</updated></entry></feed>'
        self.assertEqual(news.parse_feed(raw,"https://example.com/rss")[0]["url"],"https://example.com/story")
    def test_invalid_urls(self):
        for value in ("http://example.com","https://127.0.0.1/x","https://example.com:8080/a","https://user@example.com","https://db.internal/","https://example.com/a?token=abc"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                news.url(value)
    def test_nonpublic_dns(self):
        with patch("chat_news.socket.getaddrinfo",return_value=[(0,0,0,"",("127.0.0.1",443))]):
            with self.assertRaises(ValueError):
                news.public_ips("example.com")
    def test_xml_entities_forbidden(self):
        with self.assertRaises(Exception):
            news.parse_feed(b'<!DOCTYPE rss [<!ENTITY x SYSTEM "file:///etc/passwd">]><rss>&x;</rss>',"https://example.com/feed")
    def test_preferences_foreign_and_regional(self):
        base={"website":"https://example.com","country":"CZ","language":"cs","category":"Regionální","region":"Teplice"}
        rows=[base,dict(base,website="https://other.com",country="US",language="en"),dict(base,website="https://third.com",region="Brno")]
        p={"categories":["Regionální"],"foreign":False,"regions":"Teplice"}
        self.assertEqual(news.select_sources(rows,p,"Pro mě",set()),[base])
    def test_publisher_request_always_pending(self):
        data={"name":"Test","website":"https://example.com","feed_url":"https://example.com/rss","language":"cs","country":"CZ","category":"Sport","contact_name":"Editor","contact_email":"editor@example.com","consent":"1","status":"active"}
        self.assertEqual(news.source_form(data,public=True)[-1],"pending")
    def test_media_grouping(self):
        row={"website":"https://www.example.com","country":"CZ","language":"cs","category":"Sport","region":""}
        rows=[row,dict(row),dict(row,website="https://other.com")]
        self.assertEqual([news.media_key(r) for r in news.select_sources(rows,news.DEFAULTS,"Pro mě",set())],["example.com","other.com","example.com"])

if __name__=="__main__":
    unittest.main()

class NewsImagesTests(unittest.TestCase):
    def test_media_thumbnail_and_enclosure(self):
        raw=b'<rss xmlns:media="http://search.yahoo.com/mrss/"><channel><item><title>A</title><link>https://example.com/a</link><media:thumbnail url="https://images.example.com/a.jpg"/></item><item><title>B</title><link>https://example.com/b</link><enclosure type="image/jpeg" url="/b.jpg"/></item></channel></rss>'
        rows=news.parse_feed(raw,"https://example.com/rss")
        self.assertEqual(rows[0]["image"],"https://images.example.com/a.jpg")
        self.assertEqual(rows[1]["image"],"https://example.com/b.jpg")
    def test_invalid_image_ignored(self):
        raw=b'<rss><channel><item><title>A</title><link>https://example.com/a</link><enclosure type="image/jpeg" url="http://127.0.0.1/a.jpg"/></item></channel></rss>'
        self.assertNotIn("image",news.parse_feed(raw,"https://example.com/rss")[0])
