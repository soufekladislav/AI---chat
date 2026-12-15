"""One-time, server-local Fresh Chat credit rollout. No web endpoint.

Dry-run by default; only the hosting operator can authorize explicit verified
legacy mappings and historical promo grants. No password copying or fake
verification. Central Fresh Account + Engine remain the only authorities.
"""
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlsplit
import argparse
import json
import os
import shutil
import subprocess
import tempfile
import time
import uuid

from dotenv import dotenv_values, set_key
from httpx import HTTPError

ROOT = Path(__file__).resolve().parent


def id_set(value):
    if not value:
        return set()
    parts = value.split(",")
    if any(not x.isascii() or not x.isdecimal() or int(x) <= 0 for x in parts):
        raise argparse.ArgumentTypeError("Použij kladná ID oddělená čárkou.")
    return {int(x) for x in parts}


def wp_path(home, central_url, explicit=None):
    """Find only the installation with the configured central account origin."""
    expected = urlsplit(central_url).hostname
    expected = (expected or "").removeprefix("www.")
    if not expected or urlsplit(central_url).scheme != "https":
        raise RuntimeError("Centrální Fresh Account URL není HTTPS.")
    candidates = []
    if explicit:
        candidates = [Path(explicit)]
    else:
        for folder, dirs, names in os.walk(home):
            relative = Path(folder).relative_to(home)
            dirs[:] = [d for d in dirs if not d.startswith(".") and
                       d not in ("node_modules", "vendor", "wp-content", "wp-admin", "wp-includes", "virtualenv", "mail", "tmp", "logs", "fresh-config-backups", "fresh-chat-backups")]
            if len(relative.parts) >= 3:
                dirs[:] = []
            if "wp-config.php" in names and (Path(folder) / "wp-load.php").is_file():
                candidates.append(Path(folder))
                dirs[:] = []
    matches = []
    for path in candidates:
        proc = subprocess.run(["wp", "--path="+str(path), "option", "get", "home"],
                              capture_output=True, text=True, timeout=30)
        if proc.returncode == 0:
            host = (urlsplit(proc.stdout.strip()).hostname or "").removeprefix("www.")
            if host == expected:
                matches.append(path.resolve())
    if len(set(matches)) != 1:
        raise RuntimeError("Nenalezena právě jedna centrální WP instalace; použij --wp-path.")
    return matches[0]


def verified_profile(auth, fresh_id):
    with auth.httpx.Client(timeout=12, follow_redirects=False) as client:
        response = client.get(auth.WP_API+"/account/profile", params={"user_id":fresh_id},
                              headers={"X-Fresh-App-Id":auth.APP_ID,"X-Fresh-App-Secret":auth.APP_SECRET})
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict) or data.get("verified") is not True or int(data.get("user_id",0)) != fresh_id:
        raise ValueError("Centrální účet není ověřený.")
    return data


def legacy_plan(rows, selected, auth, store, wordpress):
    pending, plan = [], []
    for row in rows:
        uid = int(row["id"])
        if row.get("fresh_user_id"):
            continue
        if uid not in selected or row.get("role") != "user":
            pending.append(uid)
            continue
        email = str(row["email"]).strip().lower()
        local = store.local_credentials(email)
        if not local or int(local["id"]) != uid or not local["is_active"]:
            pending.append(uid)
            continue
        result = subprocess.run(["wp","--path="+str(wordpress),"user","get",email,"--field=ID"],
                                capture_output=True,text=True,timeout=30)
        if result.returncode or not result.stdout.strip().isascii() or not result.stdout.strip().isdecimal():
            print(f"Chat ID {uid}: centrální účet nenalezen.")
            pending.append(uid)
            continue
        fid = int(result.stdout.strip())
        try:
            remote = verified_profile(auth, fid)
            if str(remote.get("email","")).strip().lower() != email or store.user_by_fresh_id(fid):
                raise ValueError("Konflikt identity.")
        except (ValueError, HTTPError):
            print(f"Chat ID {uid}: centrální účet neověřený nebo konflikt.")
            pending.append(uid)
            continue
        plan.append((uid, fid, email, remote))
    if len({item[1] for item in plan}) != len(plan):
        raise RuntimeError("Více původních účtů ukazuje na stejné Fresh ID.")
    return plan, pending


def campaign_start(config, now):
    raw = config.get("FRESH_CHAT_WELCOME_START_AT")
    if raw:
        parsed = datetime.fromisoformat(raw.replace("Z","+00:00"))
        if parsed.tzinfo is None:
            raise ValueError("Začátek kampaně musí mít časovou zónu.")
        if parsed <= now:
            return parsed.astimezone(timezone.utc)
    return now


def config_values(start):
    return (
        {"FRESH_CHAT_UNIFIED_ACCOUNTS":"true","FRESH_CHAT_BILLING_UI":"true",
         "FRESH_CHAT_WELCOME_ENABLED":"true","CHAT_TESTER_INVITE_CODE":""},
        {"FRESH_CHAT_CUSTOMER_BILLING":"true","FRESH_CHAT_CUSTOMER_BILLING_FRESH_IDS":"",
         "FRESH_CHAT_WELCOME_ENABLED":"true","FRESH_CHAT_WELCOME_START_AT":start.isoformat()},
    )


def stage_env(path, values):
    fd, filename = tempfile.mkstemp(prefix=".fc-credit-",dir=path.parent)
    os.close(fd)
    temp = Path(filename)
    try:
        shutil.copyfile(path,temp)
        for key,value in values.items():
            set_key(str(temp),key,value)
        temp.chmod(0o600)
        return temp
    except Exception:
        temp.unlink(missing_ok=True)
        raise


def activate(chat_env, engine_env, chat_values, engine_values):
    staged = []
    try:
        for path, values in ((chat_env,chat_values),(engine_env,engine_values)):
            staged.append((path,stage_env(path,values)))
        # These are independently atomic replacements, not a distributed transaction.
        for path,temp in staged:
            os.replace(temp,path)
    finally:
        for _,temp in staged:
            temp.unlink(missing_ok=True)


ENGINE_AUDIT = """
import json,sys
from sqlalchemy import select,inspect
from app.db import SessionLocal,engine
from app.models import ExternalIdentity,PromoCreditGrant
if not inspect(engine).has_table('promo_credit_grants'):
    raise RuntimeError('Engine promo ledger missing; deploy compatible Engine first.')
out={}
with SessionLocal() as db:
    for fid in json.loads(sys.argv[1]):
        external=db.scalar(select(ExternalIdentity).where(
            ExternalIdentity.provider=='freshcrackers',
            ExternalIdentity.external_user_id==str(fid)))
        if not external:out[str(fid)]=None;continue
        grants=db.scalars(select(PromoCreditGrant).where(
            PromoCreditGrant.account_id==external.account_id)).all()
        out[str(fid)]=[{'kind':g.kind,'credits':g.credits} for g in grants]
print(json.dumps(out))
"""


def engine_audit(engine, python, fresh_ids):
    result = subprocess.run([str(python),"-c",ENGINE_AUDIT,json.dumps(sorted(fresh_ids))],
                            cwd=engine,text=True,capture_output=True,timeout=45)
    if result.returncode:
        # Never echo subprocess logs: they may contain database credentials.
        raise RuntimeError("Nelze ověřit centrální promo ledger; zkontroluj Engine verzi a venv.")
    return json.loads(result.stdout.strip().splitlines()[-1])


def restart(root):
    (root/"tmp").mkdir(exist_ok=True)
    (root/"tmp"/"restart.txt").touch()


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine",type=Path,default=ROOT.parent/"aiengine.freshcrackers.cz")
    p.add_argument("--engine-python",type=Path)
    p.add_argument("--wp-path",type=Path)
    p.add_argument("--legacy-ids",type=id_set,default=set())
    p.add_argument("--promo-ids",type=id_set,default=set())
    p.add_argument("--admin-id",type=int)
    p.add_argument("--allow-pending-legacy",action="store_true",help="Activate new users even if old local identities cannot be migrated; those local accounts will be blocked from AI until verified.")
    p.add_argument("--apply",action="store_true")
    args = p.parse_args()
    engine = args.engine.resolve()
    engine_python = args.engine_python or ROOT.parent/"virtualenv"/engine.name/"3.11"/"bin"/"python"
    if not engine_python.is_file() or not (engine/".env").is_file():
        raise RuntimeError("Chybí Engine venv nebo konfigurace.")
    import app
    import chat_auth as auth
    import chat_store as store
    import chat_migrations
    from deploy import backup_db
    if not auth.central_configured():
        raise RuntimeError("Fresh Account služba není nakonfigurována.")
    chat_migrations.check()
    rows = store.fetchall("SELECT id,email,role,fresh_user_id,created_at FROM chat_users WHERE is_active=1 AND role<>'embedded' ORDER BY id")
    by_id = {int(row["id"]):row for row in rows}
    if not args.legacy_ids <= set(by_id) or not args.promo_ids <= set(by_id):
        raise RuntimeError("Zadané ID není aktivní uživatelský účet Chatu.")
    if args.promo_ids:
        actor = store.user_by_id(args.admin_id) if args.admin_id else None
        if not actor or actor.get("role") != "admin":
            raise RuntimeError("Pro připsání promo je nutné aktivní --admin-id.")
        if any(by_id[i]["role"] != "user" for i in args.promo_ids):
            raise RuntimeError("Tento nástroj připisuje historické promo pouze běžným uživatelům.")
    engine_audit(engine,engine_python,set())
    needs_lookup = any(not row.get("fresh_user_id") and row["id"] in args.legacy_ids for row in rows)
    wordpress = wp_path(ROOT.parent,auth.FRESH_URL,args.wp_path) if needs_lookup else None
    plan,pending = legacy_plan(rows,args.legacy_ids,auth,store,wordpress)
    for uid,fid,email,_ in plan:
        print(f"Navržený převod: Chat ID {uid} -> Fresh ID {fid}, {email}")
    print("Nepropojené účty:",pending)
    print("Vybrané historické promo (100 kreditů):",sorted(args.promo_ids))
    start = campaign_start(dotenv_values(engine/".env"),datetime.now(timezone.utc))
    print("Začátek kampaně UTC:",start.isoformat())
    if pending and not args.allow_pending_legacy:
        raise RuntimeError("Neověřené účty ponechány beze změny. Pro nový rollout s jejich dočasným blokováním použij --allow-pending-legacy.")
    if not args.apply:
        print("DRY RUN: žádné změny.")
        return
    if plan and input("Potvrď, že jsi nezávisle ověřil vlastnictví identit výše (napiš POTVRZUJI): ").strip()!="POTVRZUJI":
        raise RuntimeError("Migrace nepotvrzena.")
    backup = Path(tempfile.mkdtemp(prefix="credit-",dir=ROOT.parent))
    shutil.copyfile(ROOT/".env",backup/"chat.env")
    shutil.copyfile(engine/".env",backup/"engine.env")
    backup_db(dict(os.environ),backup)
    print("Záloha konfigurace a Chat DB mimo webroot:",backup,flush=True)
    # Bootstrap verified existing identities first; preserve all original Chat IDs.
    for uid,fid,email,remote in plan:
        store.link_local_user(uid,remote)
        print(f"Chat ID {uid}: propojen s Fresh ID {fid}")
    rows = store.fetchall("SELECT id,fresh_user_id,role,created_at,is_active FROM chat_users WHERE is_active=1 AND role<>'embedded' ORDER BY id")
    linked = [row for row in rows if row.get("fresh_user_id")]
    for row in linked:
        state = auth.engine_bootstrap(row)
        if state != "linked":
            raise RuntimeError(f"Chat ID {row['id']}: bootstrap {state}. Propojené účty zachovány; opravit a příkaz zopakovat.")
    chat_values,engine_values = config_values(start)
    activate(ROOT/".env",engine/".env",chat_values,engine_values)
    os.environ.update(chat_values)
    restart(engine)
    restart(ROOT)
    # Wait for the actual HTTPS Engine workers to pick up the new configuration.
    for attempt in range(12):
        if linked and all((auth.credit_summary(row) or {}).get("billing_enabled") is True for row in linked):
            break
        time.sleep(3)
    else:
        raise RuntimeError("Engine zatím nepotvrdil účtování všech propojených účtů. Zkontroluj restart a zopakuj příkaz.")
    for row in linked:
        if auth.engine_bootstrap(row)!="linked":
            raise RuntimeError(f"Chat ID {row['id']}: bootstrap po aktivaci nepotvrzen.")
    grants = engine_audit(engine,engine_python,{int(row["fresh_user_id"]) for row in linked})
    missing_promos = []
    for row in linked:
        uid,fid = int(row["id"]),int(row["fresh_user_id"])
        if uid not in args.promo_ids:
            continue
        prior = grants.get(str(fid))
        if prior is None:
            raise RuntimeError(f"Chat ID {uid}: Engine účet chybí.")
        if prior:
            print(f"Chat ID {uid}: promo již evidováno; nepřipisuji znovu.")
            continue
        created = row["created_at"]
        created = created.replace(tzinfo=timezone.utc) if created.tzinfo is None else created.astimezone(timezone.utc)
        if created >= start:
            # Eligible for automatic welcome. Never issue a second manual grant.
            missing_promos.append(uid)
            continue
        request_id = str(uuid.uuid5(uuid.NAMESPACE_URL,f"fresh-chat-legacy-welcome-v1:{fid}"))
        auth.grant_promo(row,args.admin_id,request_id,100,"Jednorázový promo kredit původního testera")
        print(f"Chat ID {uid}: historické promo potvrzeno.")
    if missing_promos:
        raise RuntimeError(f"Automatické promo nepotvrzeno pro Chat ID {missing_promos}; ověř Engine kampaň.")
    print("Aktivované jednotné účtování bez pilotního seznamu.")
    for row in linked:
        summary = auth.credit_summary(row)
        if not summary or summary.get("billing_enabled") is not True:
            raise RuntimeError(f"Chat ID {row['id']}: účtování nepotvrzeno.")
        print(f"Chat ID {row['id']}: billing_enabled, {summary['credits']:.2f} kreditů")
    if pending:
        print("Stále neověřené lokální účty (AI blokováno):",pending)
        raise SystemExit(2)
    print("ROLLOUT OK. Proveď registraci nového účtu a skutečný test spotřeby.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Domain errors only; never print request/DB stack traces or credentials.
        if isinstance(exc,(RuntimeError,ValueError)):
            print("STOP:",str(exc))
        else:
            print("STOP:",type(exc).__name__,"– zkontroluj lokální provozní log.")
        raise SystemExit(1)
