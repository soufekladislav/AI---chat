"""Explicit, additive MariaDB migrations. Never run DDL in a web request."""
from pathlib import Path
import hashlib
import re
import pymysql
import os

ROOT=Path(__file__).resolve().parent
MIGRATIONS=("upgrade-0.3.0.sql","upgrade-0.4.1.sql","upgrade-0.4.2.sql","upgrade-0.5.0.sql","upgrade-0.5.4.sql","upgrade-0.5.5.sql","upgrade-0.6.1.sql","upgrade-0.6.7.sql","upgrade-0.6.11.sql","upgrade-0.6.12.sql","upgrade-0.6.16.sql","upgrade-0.6.17.sql","upgrade-0.6.21.sql","upgrade-0.6.22.sql","upgrade-0.6.26.2.sql","upgrade-0.6.26.4.sql")
CORE={"chat_users","chat_conversations","chat_messages","chat_personas","chat_persona_generation_limits"}
LEDGER="chat_schema_migrations"

def connect():
    params={k:os.getenv("CHAT_DB_"+k.upper(),"") for k in ("host","user","password","name")}
    if not all(params[k] for k in ("host","user","name")):raise RuntimeError("Chybí konfigurace databáze.")
    return pymysql.connect(host=params["host"],user=params["user"],password=params["password"],
        database=params["name"],port=int(os.getenv("CHAT_DB_PORT","3306")),charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,connect_timeout=8,read_timeout=90,write_timeout=90,autocommit=True)

def statements(path):
    raw=path.read_text(encoding="utf-8")
    sql="\n".join(line for line in raw.splitlines() if not line.lstrip().startswith("--"))
    for stmt in sql.split(";"):
        stmt=stmt.strip()
        if not stmt:continue
        if path.name=="upgrade-0.5.4.sql" and stmt=="ALTER TABLE chat_users MODIFY COLUMN fresh_user_id BIGINT UNSIGNED NULL":
            yield stmt
            continue
        if not re.match(r"^(CREATE TABLE IF NOT EXISTS chat_[a-z_]+\s*\(|ALTER TABLE chat_[a-z_]+ ADD COLUMN IF NOT EXISTS [a-z_]+\s)",stmt,re.I):
            raise RuntimeError("Nepovolená migrace: "+path.name)
        yield stmt

def required_columns():
    # Canonical schema has one column per line. Ignore constraints and keys.
    result={}
    for stmt in statements(ROOT/"schema.sql"):
        name=re.match(r"CREATE TABLE IF NOT EXISTS (chat_[a-z_]+)",stmt,re.I).group(1)
        result[name]=set(re.findall(r"^\s*([a-z_][a-z_0-9]*)\s+(?:BIGINT|INT|TINYINT|CHAR|VARCHAR|TEXT|LONGTEXT|DATETIME|DATE|MEDIUMBLOB)\b",stmt,re.M|re.I))
    return result

def columns(cur):
    cur.execute("SELECT TABLE_NAME AS t,COLUMN_NAME AS c FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE()")
    out={}
    for row in cur.fetchall():out.setdefault(row["t"],set()).add(row["c"])
    return out

def verify(cur):
    actual=columns(cur)
    missing=[t+"."+c for t,cs in required_columns().items() for c in sorted(cs-actual.get(t,set()))]
    if missing:raise RuntimeError("Chybí databázová struktura: "+", ".join(missing))
    cur.execute("SELECT IS_NULLABLE AS nullable FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='chat_users' AND COLUMN_NAME='fresh_user_id'")
    if cur.fetchone()["nullable"]!="YES":raise RuntimeError("Chybí migrace lokální identity.")
    return True

def validate_target(cur):
    existing=set(columns(cur))
    unexpected=existing-(set(required_columns())|{LEDGER})
    if unexpected or (existing and not CORE<=existing):raise RuntimeError("Neúplná nebo cizí databáze; migrace zastavena.")
    return existing

def preflight():
    db=connect()
    try:
        with db.cursor() as cur:validate_target(cur)
    finally:db.close()

def check():
    db=connect()
    try:
        with db.cursor() as cur:verify(cur)
    finally:db.close()

def migrate():
    db=connect()
    try:
        with db.cursor() as cur:
            lock="fresh-chat:"+hashlib.sha256(os.environ["CHAT_DB_NAME"].encode()).hexdigest()[:40]
            cur.execute("SELECT GET_LOCK(%s,30) AS acquired",(lock,))
            if cur.fetchone()["acquired"]!=1:raise RuntimeError("Migraci právě provádí jiný proces.")
            try:
                existing=validate_target(cur)
                if not existing:
                    for stmt in statements(ROOT/"schema.sql"):cur.execute(stmt)
                elif not CORE<=existing:
                    raise RuntimeError("Neúplná nebo cizí databáze; migrace zastavena.")
                # MariaDB DDL auto-commits. All migrations are additive and repeatable.
                cur.execute("""CREATE TABLE IF NOT EXISTS chat_schema_migrations (
                    version VARCHAR(64) NOT NULL PRIMARY KEY, checksum CHAR(64) NOT NULL,
                    applied_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
                applied=[]
                for name in MIGRATIONS:
                    path=ROOT/name
                    digest=hashlib.sha256(path.read_bytes()).hexdigest()
                    cur.execute("SELECT checksum FROM chat_schema_migrations WHERE version=%s",(name,))
                    old=cur.fetchone()
                    if old:
                        if old["checksum"]!=digest:raise RuntimeError("Změněná již evidovaná migrace: "+name)
                        continue
                    for stmt in statements(path):cur.execute(stmt)
                    cur.execute("INSERT INTO chat_schema_migrations(version,checksum) VALUES(%s,%s)",(name,digest))
                    applied.append(name)
                verify(cur)
                return applied
            finally:cur.execute("SELECT RELEASE_LOCK(%s)",(lock,))
    finally:db.close()

if __name__=="__main__":
    import argparse
    from dotenv import load_dotenv
    load_dotenv(ROOT/".env",override=True)
    p=argparse.ArgumentParser()
    group=p.add_mutually_exclusive_group()
    group.add_argument("--apply",action="store_true")
    group.add_argument("--preflight",action="store_true")
    args=p.parse_args()
    if args.apply:print("Migrace:",migrate())
    elif args.preflight:preflight();print("Cíl DB OK")
    else:check();print("DB OK")
