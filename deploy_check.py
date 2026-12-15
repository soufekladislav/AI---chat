"""Local preflight/smoke check: no paid AI calls, no production data written."""
import argparse
import json
from pathlib import Path
import sys
import os
import importlib
ROOT=Path(__file__).resolve().parent

def check(database=True):
    if sys.version_info[:2]!=(3,11):raise RuntimeError("Požadován Python 3.11 (Passenger).")
    for module in ("flask","httpx","dotenv","pymysql","PIL.Image","pypdf","docx","openpyxl","defusedxml.ElementTree","cryptography.fernet","pywebpush"):
        importlib.import_module(module)
    for name in ("static/fresh-chat-ui/entry.js","static/fresh-chat-ui/style.css","templates/assistant.html","templates/embed.html","templates/admin_apps.html","static/brand/fresh-crackers-logo.png","static/brand/icon-192.png","static/brand/icon-512.png","static/brand/icon-maskable-512.png","static/pwa.js","static/service-worker.js","static/manifest.webmanifest","static/advisor-frame.js","templates/advisor_frame.html","download/fresh-advisor/fresh-advisor.zip","download/fresh-advisor/update.json"):
        if not (ROOT/name).is_file() or not (ROOT/name).stat().st_size:raise RuntimeError("Chybí soubor "+name)
    voice=ROOT/"static/fresh-chat-ui/voice/2.0.0"
    pin=json.loads((voice/"assets.json").read_text())
    for name,entry in pin["assets"].items():
        asset=voice/name
        if not asset.is_file() or asset.stat().st_size!=entry["bytes"]:raise RuntimeError("Chybí hlasový soubor "+name)
    if not (voice/"worker.js").is_file():raise RuntimeError("Chybí Fresh Voice worker")
    from passenger_wsgi import application
    version=application.config["CHAT_VERSION"]
    for stem,ext in (("entry","js"),("style","css")):
        stable=ROOT/f"static/fresh-chat-ui/{stem}.{ext}"
        versioned=ROOT/f"static/fresh-chat-ui/{stem}-{version}.{ext}"
        if not versioned.is_file() or stable.read_bytes()!=versioned.read_bytes():raise RuntimeError("Frontend release mismatch: "+str(versioned))
    bundle=(ROOT/f"static/fresh-chat-ui/entry-{version}.js").read_text()
    if "fc-notice-bell" not in bundle or "fc-notice-nav" in bundle:raise RuntimeError("Outdated standalone notification navigation")
    with application.test_client() as client:
        response=client.get("/health")
        if response.status_code!=200 or not response.json.get("ok"):raise RuntimeError("Backend health selhal.")
        manifest=client.get("/manifest.webmanifest")
        if manifest.status_code!=200 or manifest.json.get("id")!="/":raise RuntimeError("PWA manifest selhal.")
        landing=client.get("/install")
        if landing.status_code!=200 or b"data-fc-install" not in landing.data:raise RuntimeError("PWA install page selhala.")
        worker=client.get("/service-worker.js")
        if worker.status_code!=200 or application.config["CHAT_VERSION"].encode() not in worker.data:raise RuntimeError("PWA service worker selhal.")
        if database:
            import chat_migrations
            chat_migrations.check()
            # Exercise the real read path, including an empty registry with legacy hosts.
            # Do not log account rows or secrets, and never write production data here.
            import chat_connector
            with application.app_context():
                chat_connector.admin_apps_data()
                application.jinja_env.get_template("admin_apps.html")
            response=client.get("/ready")
            if response.status_code!=200 or not response.json.get("ok"):raise RuntimeError("Backend readiness selhal.")
    print("START OK: "+str(application.config["CHAT_VERSION"])+(" / DB OK" if database else ""))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--skip-db",action="store_true")
    args=p.parse_args()
    check(not args.skip_db)
