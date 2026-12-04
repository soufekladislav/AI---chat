"""Build WordPress plugin with stable directory and the official update contract."""
from pathlib import Path
import hashlib,json,re,sys,zipfile
ROOT=Path(__file__).resolve().parents[1]
source=ROOT/"wordpress"/"fresh-advisor"
version=re.search(r"^\s*\* Version: ([0-9.]+)$",(source/"fresh-advisor.php").read_text(),re.M).group(1)
target=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/"download"/"fresh-advisor"
target.mkdir(parents=True,exist_ok=True)
archive=target/"fresh-advisor.zip"
with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_DEFLATED) as z:
    for name in ("fresh-advisor.php","bridge.js","updater.php","readme.txt"):
        z.write(source/name,"fresh-advisor/"+name)
manifest={"version":version,"download_url":"https://www.freshcrackers.cz/wp-content/uploads/fresh-crackers/fresh-advisor/fresh-advisor.zip","sha256":hashlib.sha256(archive.read_bytes()).hexdigest(),"product_url":"https://www.freshcrackers.cz/","requires":"6.2","requires_php":"7.4","description":"Fresh Advisor – webový AI poradce.","changelog":version+" – znalosti webu, obchodní scénáře, HTML branding, zachování otevřeného okna a volitelné webové vyhledávání."}
(target/"update.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
