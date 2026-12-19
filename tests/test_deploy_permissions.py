"""Reproduce the private ZIP extraction and external asset acceptance regression."""
import hashlib
import os
import tempfile
import unittest
from pathlib import Path
import httpx
from deploy import atomic_copy, is_public_release_file, verify_public_permissions
from deploy_check import live_public_check


class PublicDeploymentTests(unittest.TestCase):
    def test_private_stage_public_modes_and_private_files(self):
        with tempfile.TemporaryDirectory() as work:
            root=Path(work)/"target";root.mkdir()
            stage=Path(work)/"stage";stage.mkdir()
            src=stage/"file";src.write_bytes(b"public");src.chmod(0o600)
            old=os.umask(0o077)
            try:
                public=root/"static"/"nested"/"asset.js"
                private=root/"templates"/"private.html"
                cfg=root/".env";cfg.write_text("test-only");cfg.chmod(0o600)
                atomic_copy(src,public,public_root=root)
                atomic_copy(src,private)
                manifest={"files":{"static/nested/asset.js":"unused","templates/private.html":"unused"}}
                verify_public_permissions(root,manifest)
                self.assertEqual(public.stat().st_mode & 0o777,0o644)
                self.assertEqual(public.parent.stat().st_mode & 0o777,0o755)
                self.assertEqual(private.stat().st_mode & 0o777,0o600)
                self.assertEqual(cfg.stat().st_mode & 0o777,0o600)
                self.assertFalse(is_public_release_file("static/../.env"))
                with self.assertRaises(RuntimeError):atomic_copy(src,cfg,public_root=root)
                public.chmod(0o600)
                with self.assertRaises(RuntimeError):verify_public_permissions(root,manifest)
            finally:os.umask(old)

    def test_advisor_public_download_but_not_other_downloads(self):
        self.assertTrue(is_public_release_file("download/fresh-advisor/fresh-advisor.zip"))
        self.assertTrue(is_public_release_file("download/fresh-advisor/update.json"))
        self.assertFalse(is_public_release_file("download/arbitrary.zip"))
        self.assertFalse(is_public_release_file("/static/x.js"))

    def test_live_acceptance_detects_403_even_with_healthy_backend(self):
        version="0.6.26.16"
        sources={
            "/static/account.css":("text/css",b"body{}"),
            f"/static/fresh-chat-ui/entry-{version}.js":("application/javascript",b"console.log(1)"),
            f"/static/fresh-chat-ui/style-{version}.css":("text/css",b".x{}"),
            "/static/brand/fresh-crackers-logo.png":("image/png",b"png"),
            "/static/pwa.js":("text/javascript",b"pwa"),
        }
        manifest={"version":version,"files":{path[1:]:hashlib.sha256(body).hexdigest() for path,(_,body) in sources.items()}}
        issue=None
        def handler(req):
            path=req.url.path
            if path in ("/health","/ready"):return httpx.Response(200,json={"ok":True,"version":version,"service":"fresh-ai-chat"})
            if path=="/static/account.css" and issue=="403":return httpx.Response(403,text="Forbidden")
            mime,body=sources[path]
            if path=="/static/account.css" and issue=="wrong":body=b"old"
            return httpx.Response(200,headers={"content-type":mime},content=body)
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            live_public_check("https://example.test",manifest,client=client,attempts=1)
            issue="403"
            with self.assertRaisesRegex(RuntimeError,"HTTP 403"):live_public_check("https://example.test",manifest,client=client,attempts=1)
            issue="wrong"
            with self.assertRaisesRegex(RuntimeError,"zastaralý soubor"):live_public_check("https://example.test",manifest,client=client,attempts=1)
