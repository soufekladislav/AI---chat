"""Fresh Chat installation/update, invoked from an extracted verified release outside webroot.
Run with the actual Passenger virtualenv interpreter. No secrets in command arguments.
"""
import argparse,hashlib,json,os,shutil,subprocess,sys,tempfile,datetime,fcntl,re
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def verify_package():
    manifest=json.loads((ROOT/"release-manifest.json").read_text())
    for name,digest in manifest["files"].items():
        p=ROOT/name
        if p.resolve()!=p.absolute() or not p.is_relative_to(ROOT) or not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=digest:
            raise RuntimeError("Neplatný soubor balíčku: "+name)
        if name.startswith(".") and name!=".env.example" or name in (".env",".htaccess") or name.startswith(("tmp/","download/")):
            raise RuntimeError("Nepovolený soubor balíčku: "+name)
    return manifest

def run(args,cwd=ROOT,env=None):
    subprocess.run(args,cwd=cwd,env=env,check=True)

def child(name,*args,env=None,cwd=ROOT):
    run([sys.executable,str(cwd/name),*args],cwd,env)

def atomic_copy(src,dest):
    dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.is_symlink() or any(p.is_symlink() for p in dest.parents):raise RuntimeError("Symlink v cílové cestě.")
    fd,tmp=tempfile.mkstemp(prefix=".fc-deploy-",dir=dest.parent)
    os.close(fd)
    try:
        shutil.copy2(src,tmp)
        os.replace(tmp,dest)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def quote_option(value):
    if "\n" in value or "\r" in value:raise RuntimeError("Nepodporovaný formát DB konfigurace.")
    return '"'+value.replace('\\','\\\\').replace('"','\\"')+'"'

def backup_db(env,backup):
    dump=shutil.which("mariadb-dump") or shutil.which("mysqldump")
    if not dump:raise RuntimeError("Chybí mariadb-dump/mysqldump. Aktualizace zastavena před změnou DB.")
    config=backup/"db-client.cnf"
    fd=os.open(config,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,"w") as stream:
            stream.write("[client]\n")
            for key,source in (("host","HOST"),("user","USER"),("password","PASSWORD"),("port","PORT")):
                stream.write(key+"="+quote_option(env.get("CHAT_DB_"+source,"3306" if key=="port" else ""))+"\n")
        # No password on command line; dump stored outside document root.
        with (backup/"database.sql").open("xb") as out:
            subprocess.run([dump,"--defaults-extra-file="+str(config),"--single-transaction","--quick","--skip-lock-tables","--no-tablespaces","--",env["CHAT_DB_NAME"]],stdout=out,check=True)
        if not (backup/"database.sql").stat().st_size:raise RuntimeError("Prázdná záloha DB.")
    finally:config.unlink(missing_ok=True)

def main():
    os.umask(0o077)
    p=argparse.ArgumentParser()
    p.add_argument("--target",required=True,type=Path)
    p.add_argument("--backup-dir",required=True,type=Path)
    p.add_argument("--apply",action="store_true")
    p.add_argument("--maintenance-confirmed",action="store_true")
    args=p.parse_args()
    target=args.target.resolve();backups=args.backup_dir.resolve()
    if ROOT==target or ROOT.is_relative_to(target) or target.is_relative_to(ROOT):raise RuntimeError("Rozbal balíček mimo cílovou aplikaci.")
    if backups==target or backups.is_relative_to(target) or backups.is_relative_to(ROOT):raise RuntimeError("Zálohy musí být mimo webroot a balíček.")
    if (target/".env").is_symlink() or (target/".htaccess").is_symlink():raise RuntimeError("Konfigurační soubor nesmí být symlink.")
    if not (target/".env").is_file():raise RuntimeError("Nejdřív nastav .env cílové aplikace.")
    if not (target/".htaccess").is_file():raise RuntimeError("Chybí cPanel Passenger konfigurace.")
    if sys.version_info[:2]!=(3,11) or sys.prefix==sys.base_prefix:raise RuntimeError("Použij Python 3.11 z Passenger virtualenv.")
    configured=re.search(r'^\s*PassengerPython\s+"?([^"\s]+)"?\s*
    names=list(manifest["files"])
    names.append("release-manifest.json")
    print("Balíček "+manifest["version"]+" ověřen; cíl "+str(target),flush=True)
    if not args.apply:
        print("DRY RUN: žádný zápis. --apply zálohuje, instaluje závislosti, migruje, testuje, publikuje a restartuje.")
        return
    if not args.maintenance_confirmed:raise RuntimeError("Potvrď servisní okno pomocí --maintenance-confirmed.")
    backups.mkdir(parents=True,exist_ok=True)
    # Serialize releases even when multiple SSH sessions run simultaneously.
    with (target/".fresh-chat-deploy.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        backup=Path(tempfile.mkdtemp(prefix=datetime.datetime.now().strftime("%Y%m%d-%H%M%S-"),dir=backups))
        print("Záloha: "+str(backup),flush=True)
        previous=[];copied=[]
        for name in names:
            dest=target/name
            if dest.is_file():
                path=backup/"files"/name;path.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(dest,path);previous.append(name)
        (backup/"previous-files.json").write_text(json.dumps(previous))
        with (backup/"pip-freeze.txt").open("w") as out:subprocess.run([sys.executable,"-m","pip","freeze"],stdout=out,check=True)
        # python-dotenv is installed in all previously supported Chat releases.
        from dotenv import dotenv_values
        config=dotenv_values(target/".env")
        env=dict(os.environ);env.update({k:v for k,v in config.items() if v is not None})
        if not all(env.get("CHAT_DB_"+k) for k in ("HOST","USER","NAME")):raise RuntimeError("Chybí DB nastavení.")
        child("chat_migrations.py","--preflight",env=env)
        backup_db(env,backup)
        # Existing versions remain installed unless requirements demand a change.
        run([sys.executable,"-m","pip","install","--disable-pip-version-check","-r",str(ROOT/"requirements.txt")])
        run([sys.executable,"-m","pip","check"])
        child("deploy_check.py","--skip-db",env=env)
        child("chat_migrations.py","--apply",env=env)
        child("deploy_check.py",env=env)
        try:
            for name in names:
                atomic_copy(ROOT/name,target/name);copied.append(name)
            child("deploy_check.py",env=env,cwd=target)
        except Exception:
            for name in reversed(copied):
                if name in previous:atomic_copy(backup/"files"/name,target/name)
                else:(target/name).unlink(missing_ok=True)
            print("Soubory vráceny. DB migrace jsou aditivní; DB nebyla automaticky obnovena. Závislosti zkontroluj podle pip-freeze.txt.",file=sys.stderr)
            raise
        (target/"tmp").mkdir(exist_ok=True)
        (target/"tmp"/"restart.txt").touch()
        print("DEPLOY OK: "+manifest["version"]+"; Passenger restart vyžádán. Ověř /ready a /health přes HTTPS.",flush=True)
if __name__=="__main__":
    try:main()
    except Exception as exc:
        # Do not print DB credentials or raw subprocess environment.
        print("DEPLOY FAILED: "+type(exc).__name__+": "+str(exc),file=sys.stderr)
        sys.exit(1)
,(target/".htaccess").read_text(),re.M)
    if not configured or Path(configured.group(1)).absolute().parent!=Path(sys.executable).absolute().parent:
        raise RuntimeError("Python neodpovídá PassengerPython v .htaccess.")
    manifest=verify_package()
    names=list(manifest["files"])
    names.append("release-manifest.json")
    print("Balíček "+manifest["version"]+" ověřen; cíl "+str(target),flush=True)
    if not args.apply:
        print("DRY RUN: žádný zápis. --apply zálohuje, instaluje závislosti, migruje, testuje, publikuje a restartuje.")
        return
    backups.mkdir(parents=True,exist_ok=True)
    # Serialize releases even when multiple SSH sessions run simultaneously.
    with (target/".fresh-chat-deploy.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        backup=Path(tempfile.mkdtemp(prefix=datetime.datetime.now().strftime("%Y%m%d-%H%M%S-"),dir=backups))
        print("Záloha: "+str(backup),flush=True)
        previous=[];copied=[]
        for name in names:
            dest=target/name
            if dest.is_file():
                path=backup/"files"/name;path.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(dest,path);previous.append(name)
        (backup/"previous-files.json").write_text(json.dumps(previous))
        with (backup/"pip-freeze.txt").open("w") as out:subprocess.run([sys.executable,"-m","pip","freeze"],stdout=out,check=True)
        # python-dotenv is installed in all previously supported Chat releases.
        from dotenv import dotenv_values
        config=dotenv_values(target/".env")
        env=dict(os.environ);env.update({k:v for k,v in config.items() if v is not None})
        if not all(env.get("CHAT_DB_"+k) for k in ("HOST","USER","NAME")):raise RuntimeError("Chybí DB nastavení.")
        backup_db(env,backup)
        # Existing versions remain installed unless requirements demand a change.
        run([sys.executable,"-m","pip","install","--disable-pip-version-check","-r",str(ROOT/"requirements.txt")])
        run([sys.executable,"-m","pip","check"])
        child("deploy_check.py","--skip-db",env=env)
        child("chat_migrations.py","--apply",env=env)
        child("deploy_check.py",env=env)
        try:
            for name in names:
                atomic_copy(ROOT/name,target/name);copied.append(name)
            child("deploy_check.py",env=env,cwd=target)
        except Exception:
            for name in reversed(copied):
                if name in previous:atomic_copy(backup/"files"/name,target/name)
                else:(target/name).unlink(missing_ok=True)
            print("Soubory vráceny. DB migrace jsou aditivní; DB nebyla automaticky obnovena. Závislosti zkontroluj podle pip-freeze.txt.",file=sys.stderr)
            raise
        (target/"tmp").mkdir(exist_ok=True)
        (target/"tmp"/"restart.txt").touch()
        print("DEPLOY OK: "+manifest["version"]+"; Passenger restart vyžádán. Ověř /ready a /health přes HTTPS.",flush=True)
if __name__=="__main__":
    try:main()
    except Exception as exc:
        # Do not print DB credentials or raw subprocess environment.
        print("DEPLOY FAILED: "+type(exc).__name__+": "+str(exc),file=sys.stderr)
        sys.exit(1)
