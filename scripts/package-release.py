"""Create one full install/update archive from built, tested repository files."""
from pathlib import Path
import hashlib,json,re,zipfile,sys
ROOT=Path(__file__).resolve().parents[1]
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def build(out):
    version=re.search(r'^APP_VERSION = "([^"]+)"', (ROOT/"app.py").read_text(),re.M).group(1)
    names=["app.py","chat_store.py","chat_auth.py","karel_feedback.py","chat_connector.py","chat_tools.py","chat_advisor.py","chat_dialogue.py","chat_search.py","chat_news.py","chat_notifications.py","chat_news_ai.py","news_default_sources.py","chat_diagnostics.py","chat_diagnostic_log.py","chat_attachments.py","chat_pdf_worker.py","chat_office_worker.py",
           "personality.py","passenger_wsgi.py","chat_migrations.py","deploy_check.py","deploy.py","credit_rollout.py","requirements.txt",
           "schema.sql","upgrade-0.3.0.sql","upgrade-0.4.1.sql","upgrade-0.4.2.sql","upgrade-0.5.0.sql","upgrade-0.5.4.sql","upgrade-0.5.5.sql","upgrade-0.6.1.sql","upgrade-0.6.7.sql","upgrade-0.6.11.sql","upgrade-0.6.12.sql","upgrade-0.6.16.sql","upgrade-0.6.17.sql","upgrade-0.6.21.sql","upgrade-0.6.22.sql","upgrade-0.6.26.2.sql","upgrade-0.6.26.4.sql",".env.example","README.md",
           "docs/deployment.md","docs/fresh-news.md","docs/fresh-news-rollout.md","docs/fresh-news-launch.md","docs/karel-feedback-migration.md","docs/pwa.md","docs/fresh-advisor-v2.md","docs/shared-dialogue-process.md","docs/public-search.md","download/fresh-advisor/fresh-advisor.zip","download/fresh-advisor/update.json","frontend/THIRD_PARTY_NOTICES.md"]
    for folder in ("templates","static"):
        names.extend(str(p.relative_to(ROOT)) for p in (ROOT/folder).rglob("*") if p.is_file())
    for name in ("static/fresh-chat-ui/entry.js","static/fresh-chat-ui/style.css","static/brand/fresh-crackers-logo.png","static/brand/icon-192.png","static/brand/icon-512.png","static/brand/icon-maskable-512.png","static/pwa.js","static/service-worker.js","static/manifest.webmanifest"):
        if name not in names or not (ROOT/name).stat().st_size:raise RuntimeError("Frontend not built")
    for stem,ext in (("entry","js"),("style","css")):
        stable=ROOT/f"static/fresh-chat-ui/{stem}.{ext}"
        versioned=ROOT/f"static/fresh-chat-ui/{stem}-{version}.{ext}"
        if not versioned.is_file() or sha(stable)!=sha(versioned):raise RuntimeError("Standalone frontend version mismatch")
    if "fc-notice-bell" not in (ROOT/f"static/fresh-chat-ui/entry-{version}.js").read_text() or "fc-notice-nav" in (ROOT/f"static/fresh-chat-ui/entry-{version}.js").read_text():raise RuntimeError("Standalone notification navigation is outdated")
    voice=ROOT/"static/fresh-chat-ui/voice/2.0.0"
    pin=json.loads((voice/"assets.json").read_text())
    if pin["version"]!="2.0.0":raise RuntimeError("Wrong Fresh Voice version")
    for name,entry in pin["assets"].items():
        asset=voice/name
        if not asset.is_file() or asset.stat().st_size!=entry["bytes"] or sha(asset)!=entry["sha256"]:raise RuntimeError("Missing or invalid Fresh Voice asset: "+name)
    if not (voice/"worker.js").is_file():raise RuntimeError("Fresh Voice worker missing")
    manifest={"version":version,"files":{name:sha(ROOT/name) for name in sorted(set(names))}}
    out.mkdir(parents=True,exist_ok=True)
    path=out/"fresh-chat.zip"
    with zipfile.ZipFile(path,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for name in manifest["files"]:z.write(ROOT/name,name)
        z.writestr("release-manifest.json",json.dumps(manifest,indent=2))
    (out/"fresh-chat.sha256").write_text(sha(path)+"  fresh-chat.zip\n")
    (out/"manifest.json").write_text(json.dumps({"version":version,"archive":"fresh-chat.zip","sha256":sha(path),"pwa":{"manifest":"/manifest.webmanifest","service_worker":"/service-worker.js","version":version}},indent=2)+"\n")
if __name__=="__main__":build(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/"download")
