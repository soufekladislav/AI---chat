import json,unittest,os
from pathlib import Path
from unittest.mock import patch
from PIL import Image
os.environ.setdefault("CHAT_SESSION_SECRET","test-only-secret-do-not-use-in-production")
import app as chat

class PWATests(unittest.TestCase):
    def test_manifest_stable_and_local_icons(self):
        client=chat.app.test_client()
        response=client.get("/app.webmanifest")
        self.assertEqual(response.status_code,200)
        data=response.json
        self.assertEqual(data["id"],"/")
        self.assertEqual(data["name"],"Fresh Chat")
        self.assertEqual(data["display"],"standalone")
        self.assertEqual(data["start_url"],"/")
        self.assertEqual(data["scope"],"/")
        self.assertEqual(len(data["icons"]),3)
        for icon in data["icons"]:
            self.assertTrue(icon["src"].startswith("/static/brand/"))
            path=chat.BASE_DIR/icon["src"].split("?")[0].lstrip("/")
            with Image.open(path) as image:
                self.assertEqual(image.size,tuple(map(int,icon["sizes"].split("x"))))
                self.assertEqual(image.format,"PNG")
        self.assertIn("no-store",response.headers["Cache-Control"])
        self.assertEqual(response.content_type,"application/manifest+json")
        self.assertEqual(data["icons"][-1]["purpose"],"maskable")
    def test_worker_version_network_only(self):
        response=chat.app.test_client().get("/service-worker.js")
        self.assertEqual(response.status_code,200)
        self.assertIn(("const FC_BUILD = "+json.dumps(chat.APP_VERSION)).encode(),response.data)
        self.assertEqual(response.headers["Service-Worker-Allowed"],"/")
        self.assertIn("no-store",response.headers["Cache-Control"])
        self.assertNotIn(b"cache.put(",response.data)
        self.assertNotIn(b"caches.open(",response.data)
    def test_personality_no_photo_selector(self):
        user={"id":1,"fresh_user_id":11,"display_name":"Test","email":"test@example.test","role":"user"}
        client=chat.app.test_client()
        with client.session_transaction() as session:session["chat_user_id"]=1
        with patch("chat_store.user_by_id",return_value=user),patch("chat_store.get_persona",return_value=None):
            response=client.get("/account/personality")
        self.assertEqual(response.status_code,200)
        self.assertNotIn(b'name="avatar_key"',response.data)
        self.assertNotIn(b"/static/avatars/",response.data)
        self.assertIn(b"/static/brand/fresh-crackers-logo.png",response.data)

    def test_public_install_and_canonical_manifest(self):
        client=chat.app.test_client()
        a=client.get("/manifest.webmanifest")
        b=client.get("/app.webmanifest")
        self.assertEqual(a.status_code,200)
        self.assertEqual(a.json,b.json)
        result=client.get("/install")
        self.assertEqual(result.status_code,200)
        self.assertIn(b'href="/manifest.webmanifest"',result.data)
        self.assertIn(b'data-fc-install',result.data)
        self.assertNotIn(b'fresh-chat-config',result.data)
        # Tester login deliberately offers only login and registration.
        self.assertNotIn(b'data-fc-install',client.get("/account/login").data)
        self.assertIn(b'data-fc-install',client.get("/install").data)

    def test_round_brand_icons_and_opaque_maskable(self):
        for name in ("icon-192.png","icon-512.png"):
            with Image.open(chat.BASE_DIR/"static"/"brand"/name) as image:
                self.assertEqual(image.mode,"RGBA")
                self.assertEqual(image.getpixel((0,0))[3],0)
        with Image.open(chat.BASE_DIR/"static"/"brand"/"icon-maskable-512.png") as image:
            self.assertEqual(image.mode,"RGB")
