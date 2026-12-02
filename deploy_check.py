"""Local preflight/smoke check: no paid AI calls, no production data written."""
import argparse
from pathlib import Path
import sys
import os
import importlib
ROOT=Path(__file__).resolve().parent

def check(database=True):
    if sys.version_info[:2]!=(3,11):raise RuntimeError("Požadován Python 3.11 (Passenger).")
    for module in ("flask","httpx","dotenv","pymysql","PIL.Image","pypdf"):
        importlib.import_module(module)
    for name in ("static/fresh-chat-ui/entry.js","static/fresh-chat-ui/style.css","templates/assistant.html","templates/embed.html"):
        if not (ROOT/name).is_file() or not (ROOT/name).stat().st_size:raise RuntimeError("Chybí soubor "+name)
    from passenger_wsgi import application
    with application.test_client() as client:
        response=client.get("/health")
        if response.status_code!=200 or not response.json.get("ok"):raise RuntimeError("Backend health selhal.")
        if database:
            import chat_migrations
            chat_migrations.check()
            response=client.get("/ready")
            if response.status_code!=200 or not response.json.get("ok"):raise RuntimeError("Backend readiness selhal.")
    print("START OK: "+str(application.config["CHAT_VERSION"])+(" / DB OK" if database else ""))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--skip-db",action="store_true")
    args=p.parse_args()
    check(not args.skip_db)
