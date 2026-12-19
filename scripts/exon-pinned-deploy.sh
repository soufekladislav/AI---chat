#!/bin/bash
# Fixed release operations only. Install as existing forced-command wrapper.
set -euo pipefail
umask 077
export PATH=/usr/local/bin:/usr/bin:/bin
unset BASH_ENV ENV CDPATH PYTHONPATH PYTHONHOME
case "${SSH_ORIGINAL_COMMAND:-}" in
  probe|restart-chat|restart-engine)
    exec "$HOME/.fresh-ops/exon-ssh-control.pre-deploy.sh" ;;
  deploy-engine-0828|deploy-chat-062615) op="$SSH_ORIGINAL_COMMAND" ;;
  *) echo "Nepovolený příkaz." >&2; exit 64 ;;
esac
exec 9>"$HOME/.fresh-ops/control.lock"
flock -n 9 || { echo "Jiná provozní akce právě běží."; exit 1; }
python3 - "$op" <<'PY'
import hashlib,json,os,re,shutil,stat,subprocess,sys,tempfile,time,zipfile
from pathlib import Path,PurePosixPath
home=Path.home().resolve()
ops=home/".fresh-ops"
releases={
  "deploy-engine-0828": {
    "domain":"aiengine.freshcrackers.cz","service":"fresh-ai-engine","old":"0.8.27","new":"0.8.28",
    "health":"https://aiengine.freshcrackers.cz/v1/health",
    "url":"https://raw.githubusercontent.com/soufekladislav/AI-engine/fec4e8b976b59a5794873c3b911304b19af20537/download/fresh-ai-engine.zip",
    "sha":"4cc3b4a7c2c8a4e53fda72858c95f337829d5ea1b3d584bda2fcc940bc8b4e20",
    "size":305373,
    "files":["app/diagnostics.py","app/engine.py","app/providers/messages.py","app/search_tools.py","app/task_workflows.py","app/templates/base.html","app/templates/job_detail.html","app/templates/task_workflows.html","docs-search-deployment.md","flask_app.py"]},
  "deploy-chat-062615": {
    "domain":"chat.freshcrackers.cz","service":"fresh-ai-chat","old":"0.6.26.14","new":"0.6.26.15",
    "health":"https://chat.freshcrackers.cz/health",
    "url":"https://raw.githubusercontent.com/soufekladislav/AI---chat/22f286f6954b2da0a59f78e25333d3975596985f/download/fresh-chat.zip",
    "sha":"fb5ce93ed80db69aaece8585aa2a84cb243288775e438a99b30b1eb79b8a01c4",
    "size":74282408}
}
def require(ok, message):
    if not ok: raise RuntimeError(message)
def curl(url,timeout=10,output=None):
    cmd=["curl","--proto","=https","--proto-redir","=https","--connect-timeout","10","--max-time",str(timeout),"-fsSL",url]
    if output is not None: cmd+=["-o",str(output)]
    return subprocess.check_output(cmd)
def observed(r):
    try:
        data=json.loads(curl(r["health"]))
        if data.get("service")==r["service"] and data.get("ok") is True:return data.get("version")
    except Exception:pass
    return None
def matches(version,expected):return version in (expected,expected+"-cpanel-wsgi")
def ready_chat():
    try:
        d=json.loads(curl("https://chat.freshcrackers.cz/ready"))
        return d.get("ok") is True and d.get("version")=="0.6.26.15"
    except Exception:return False
def wait_health(r,version,ready=False):
    for _ in range(10):
        if matches(observed(r),version) and (not ready or ready_chat()):return True
        time.sleep(3)
    return False
def path_safe(root,name):
    p=root.joinpath(*PurePosixPath(name).parts)
    require(not p.is_symlink() and all(not x.is_symlink() for x in p.parents if x!=root and root in x.parents),"Symlink v cílové cestě.")
    require(root in p.resolve().parents,"Neplatná cesta.")
    return p
def sha256(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()
def unpack(r,archive,stage):
    require(archive.stat().st_size==r["size"] and sha256(archive)==r["sha"],"Nesouhlasí kontrolní součet/velikost balíčku.")
    with zipfile.ZipFile(str(archive)) as z:
        names=set()
        require(sum(x.file_size for x in z.infolist())<160*1024*1024,"Balíček příliš velký.")
        for item in z.infolist():
            name=item.filename;p=PurePosixPath(name)
            require(name not in names and not p.is_absolute() and ".." not in p.parts and "\\" not in name and not stat.S_ISLNK(item.external_attr>>16),"Nebezpečná cesta v ZIP.")
            names.add(name)
        require(z.testzip() is None,"Poškozený ZIP.")
        z.extractall(str(stage))
    print("Ověřený balíček "+r["new"],flush=True)
def get_python(target):
    raw=(target/".htaccess").read_text()
    m=re.search(r'^\s*PassengerPython\s+"?([^"\s]+)"?\s*$',raw,re.M)
    require(m is not None,"Chybí PassengerPython.")
    p=Path(m.group(1))
    require(p.is_absolute() and p.parent.name=="bin","Neplatná cesta Pythonu.")
    for candidate in (p,p.parent/"python3.11_bin",p.parent/"python3.11",p.parent/"python"):
        if not os.access(str(candidate),os.X_OK):continue
        try:
            subprocess.run([str(candidate),"-c","import sys; assert sys.version_info[:2]==(3,11) and sys.prefix!=sys.base_prefix"],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            return str(candidate)
        except (OSError,subprocess.CalledProcessError):pass
    raise RuntimeError("Python 3.11 Passenger virtualenv nelze spustit.")
def copy_atomic(src,dst):
    dst.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".fresh-deploy-",dir=str(dst.parent));os.close(fd)
    try:
        shutil.copyfile(str(src),tmp)
        os.chmod(tmp,stat.S_IMODE(dst.stat().st_mode) if dst.exists() else 0o644)
        os.replace(tmp,str(dst))
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def restart(target):
    tmp=target/"tmp"
    require(not tmp.is_symlink(),"Symlink tmp.")
    tmp.mkdir(exist_ok=True)
    marker=tmp/"restart.txt"
    require(not marker.is_symlink(),"Symlink restart.txt.")
    marker.touch()
def engine_install(r,target,stage,backup,py):
    names=r["files"]
    previous=[];copied=[]
    for name in names:
        src=stage/name;dst=path_safe(target,name)
        require(src.is_file(),"Chybí soubor balíčku.")
        if name.endswith(".py"):
            subprocess.run([py,"-m","py_compile",str(src)],check=True)
        if dst.exists():
            require(dst.is_file(),"Cílový soubor není běžný soubor.")
            path=backup/"files"/name;path.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(str(dst),str(path));previous.append(name)
    (backup/"previous-files.json").write_text(json.dumps(previous))
    print("Záloha Engine: "+str(backup),flush=True)
    # This release changes source and runtime profiles only, no schema/dependencies.
    try:
        for name in names:
            copy_atomic(stage/name,path_safe(target,name));copied.append(name)
        restart(target)
        require(wait_health(r,r["new"]),"Nová verze Engine se neohlásila.")
        print("ENGINE DEPLOY OK: "+r["new"],flush=True)
    except BaseException:
        for name in reversed(copied):
            dst=path_safe(target,name)
            if name in previous:copy_atomic(backup/"files"/name,dst)
            elif dst.exists():dst.unlink()
        restart(target)
        print("Engine rollback; "+("stará verze dostupná" if wait_health(r,r["old"]) else "stav vyžaduje kontrolu"),flush=True)
        raise
def main():
    r=releases[sys.argv[1]]
    if "files" not in r:
        e=releases["deploy-engine-0828"]
        require(matches(observed(e),e["new"]),"Nejdřív nasadit a ověřit Engine 0.8.28.")
    target=home/r["domain"]
    require(target.is_dir() and not target.is_symlink() and (target/".htaccess").is_file() and (target/".env").is_file(),"Neplatný aplikační adresář.")
    current=observed(r)
    if matches(current,r["new"]):
        require("files" in r or ready_chat(),"Chat má cílovou verzi, ale /ready selhává.")
        print("Cílová verze již dostupná: "+str(current),flush=True);return
    require(matches(current,r["old"]),"Neočekávaná živá výchozí verze; nic nezměněno.")
    py=get_python(target)
    require(shutil.disk_usage(str(ops)).free>(500 if "files" not in r else 25)*1024*1024,"Nedostatek volného místa pro bezpečnou instalaci.")
    backups=ops/"release-backups";backups.mkdir(exist_ok=True)
    require(not backups.is_symlink(),"Neplatná cesta zálohy.")
    with tempfile.TemporaryDirectory(prefix="release-",dir=str(ops)) as work:
        work=Path(work);archive=work/"release.zip";stage=work/"stage";stage.mkdir()
        curl(r["url"],180,archive);unpack(r,archive,stage)
        if "files" in r:
            backup=Path(tempfile.mkdtemp(prefix="engine-0828-",dir=str(backups)))
            engine_install(r,target,stage,backup,py)
        else:
            # Standard tested release installer: preflight, DB & file backup,
            # dependency verification, additive migration, rollback on copy/check failure.
            cmd=[py,str(stage/"deploy.py"),"--target",str(target),"--backup-dir",str(backups/"chat")]
            subprocess.run(cmd,check=True)
            subprocess.run(cmd+["--apply","--maintenance-confirmed"],check=True)
            require(wait_health(r,r["new"],True),"Chat instalátor skončil, ale živá verze nebo /ready zatím není ověřena.")
            print("CHAT DEPLOY OK: "+r["new"],flush=True)
try:
    main()
except Exception as exc:
    # Only controlled error text; never dump environment, configuration or credentials.
    print("DEPLOY STOP: "+(str(exc) if isinstance(exc,RuntimeError) else type(exc).__name__),file=sys.stderr,flush=True)
    sys.exit(1)
PY
