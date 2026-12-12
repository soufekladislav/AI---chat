"""Render actual Flask templates, then exercise their real CSS and navigation in Chrome.
No real accounts, RSS feeds, provider calls, or production endpoints are involved.
"""
import os
import re
import sys
import shutil
import tempfile
import threading
import subprocess
from pathlib import Path
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
os.environ.setdefault("CHAT_SESSION_SECRET","test-only-secret-do-not-use-in-production")
import app as chat
import personality

USER={"id":1,"fresh_user_id":11,"display_name":"Test","email":"test@example.test","role":"admin"}
PREF={"categories":["Sport","Technologie","Kultura","Zdraví","Finance","Svět","Česko","Věda"],"foreign":True,"regions":""}
PERSONA=personality.validate({"assistant_name":"Test Fresh","preset":"strateg"})

def fixture(client,path):
    response=client.get(path)
    assert response.status_code==200,(path,response.status_code)
    html=response.get_data(as_text=True)
    # The layout test uses the real markup/CSS and drawer script. Disable
    # unrelated scripts and external font fetching for deterministic CI.
    html=re.sub(r"<script\b[^>]*>[\s\S]*?</script>",lambda m:m.group(0) if "/static/account-navigation.js?" in m.group(0) else "",html)
    html=re.sub(r'<link\b[^>]*https://fonts\.[^>]*>',"",html)
    return html

def main():
    chrome=shutil.which("google-chrome") or shutil.which("chromium")
    assert chrome,"Chrome required"
    chat.app.config.update(TESTING=True)
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        (folder/"static").symlink_to(ROOT/"static",target_is_directory=True)
        client=chat.app.test_client()
        with client.session_transaction() as s:s.update(chat_user_id=1,csrf="test-csrf")
        with patch("chat_store.user_by_id",return_value=USER),patch("chat_store.get_persona",return_value=PERSONA),patch("chat_news.sources",return_value=[]),patch("chat_news._favorite_keys",return_value=set()),patch("chat_news.preferences",return_value=PREF),patch("chat_auth.credit_summary",return_value=None):
            (folder/"news.html").write_text(fixture(client,"/news?category=Sport"),encoding="utf-8")
            (folder/"profile.html").write_text(fixture(client,"/account/profile"),encoding="utf-8")
        shutil.copyfile(ROOT/"tests/mobile-navigation-browser.html",folder/"index.html")
        server=ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=tmp))
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            result=subprocess.run([chrome,"--headless","--no-sandbox","--disable-gpu","--disable-dev-shm-usage","--window-size=1280,900","--virtual-time-budget=15000","--dump-dom",f"http://127.0.0.1:{server.server_port}/"],capture_output=True,text=True,timeout=60)
            assert result.returncode==0,result.stderr[-2000:]
            assert 'data-result="pass"' in result.stdout,result.stdout[-5000:]
            print("Mobile navigation browser regression passed")
        finally:server.shutdown();server.server_close()
if __name__=="__main__":main()
