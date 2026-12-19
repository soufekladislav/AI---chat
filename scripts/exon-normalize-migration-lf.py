"""One-time audited normalization, no schema DDL, no migration replay."""
import hashlib, json, os, shutil, tempfile, stat
from pathlib import Path
from dotenv import load_dotenv
import chat_migrations as m

EXPECTED = {
  "upgrade-0.3.0.sql": {
    "lf": "0446cb74f3ef91aa6210b714930b7cbbe9d3acb4a08f0b263d825b560505063e",
    "crlf": "d1fcc7f88ea3f758f67f4ea2577ab5a6d83a445d3b64b29075ed3c9dfeb05282"
  },
  "upgrade-0.4.1.sql": {
    "lf": "c6a1fbed6b48e09d1d4f75dfd2ed20cd32978d43b82ac152c8a4364ebeb22959",
    "crlf": "2c13e76c4ad0f02a8abb7c978dddc40d6c50a3cee272f7fbe11a116d5322c2b4"
  },
  "upgrade-0.4.2.sql": {
    "lf": "e79b7c6f4de435afc9f2be3d6286bb6245bd1eb38f5775b025831a2b93f7ab49",
    "crlf": "cbd93637cc46f0cb8833b9cb79d3583b8f6db9395e67abc1892d68b6d469b369"
  },
  "upgrade-0.5.0.sql": {
    "lf": "d3b06c298925dee10c9fa8259cdb8c27c545ce4b5de9944aa3205e3bb7a368b3",
    "crlf": "748aa4fb8f620a96ab541c2b666c1e4b98d4e1d26233eb1b80abbbcd3d2d31f1"
  },
  "upgrade-0.5.4.sql": {
    "lf": "5856bef00d98245f98e0b717fd7e360a4b5a3a332f1023b574059bce24002bdb",
    "crlf": "ec5351a451b7ef06634601e8408191c4636e0fb95a052167f053cce22f182922"
  },
  "upgrade-0.5.5.sql": {
    "lf": "66aeb37a879dc8a783286ac09d1a17c373d850fba59f8568ab76e2af02b9a670",
    "crlf": "923c20d1972936d4679b9e4dbf4fd651a54c9356ec1c9b6a80e2adee743beff9"
  },
  "upgrade-0.6.1.sql": {
    "lf": "aaff89d260fd936845703e2831af2cc9c73b4b3469985af52766012f20fcdc09",
    "crlf": "ddaf8d6d47bf0e7db82ac15121954ff6d4d29c43cec1b2d762de43a91e33f606"
  },
  "upgrade-0.6.7.sql": {
    "lf": "02466b4f41b171a31358397681aa2d5f4afb1b61885cd75c74acd3da670d2a7b",
    "crlf": "c10e02db9214745ae9fc94cc831f540479892d1bb71da0dfedf765154be5b8bb"
  },
  "upgrade-0.6.11.sql": {
    "lf": "d2e3f5034a25a2f5ca64c7f3486b013a9d49b48f1bfb9a4da0b3ed2a9e1f160d",
    "crlf": "e90ec311447cae5b0de50e3442d4201f6c71f76dd8a5a7d82ea23e338f47f816"
  },
  "upgrade-0.6.12.sql": {
    "lf": "e9dab2a975b9a93c6f4494d97bce229acd8ac01d10f5f7aa5c83144576b593fa",
    "crlf": "e4871fb815c1613bba1b89ead1dd025bfdcd47fa701203b257ea336bcd9e00b4"
  },
  "upgrade-0.6.16.sql": {
    "lf": "3aabdb3819ee52604815312916fd811bf1e5261e2149e82e364678af3689dc4f",
    "crlf": "482ac1b121871935c0978d8d57bb2cfd65c46d47013ee7bedaa9dbb778d5dee0"
  },
  "upgrade-0.6.17.sql": {
    "lf": "69f64b15e5e7485d6b73ba323b871cf1039f081056fa964f992fc555d1a728bd",
    "crlf": "3157b73734b3c2dd623fe029ee4ce0e7e1e27ac5c16c8a78a2fd08cf9b813b66"
  },
  "upgrade-0.6.21.sql": {
    "lf": "da6f9c5969875af7fd76f3deb2a1d7b40057b8d402a246ca58bb3e6a869c579d",
    "crlf": "38ccbddb779ab3948cf77c4e8cc41df9c66d31ef7716d3e56107f1efc37256f9"
  },
  "upgrade-0.6.22.sql": {
    "lf": "f3b12cd5cd24616d0e0c455eff91601d634431e7c9b0cb2ea610a9fc71169845",
    "crlf": "dabcfa0cd8f7a1624fece5c3f79797d6fd7444accbcf9366e316f2b8f054be57"
  },
  "upgrade-0.6.26.2.sql": {
    "lf": "f65a332f20b9ee57c378168099575efc2a6ec1f67590c9eeecb2e8c37f41dc03",
    "crlf": "96eebffb641f21176d43cd386251a66bc744781c6b615bb95989b375e5324d90"
  },
  "upgrade-0.6.26.4.sql": {
    "lf": "65378efee852854d292e46d08e3c38cd5a20dd5706a374dbcf274c28aa45edab",
    "crlf": "d628105787c74114bf19ca17a151be94f052cface18619c7647c6763f0f29183"
  }
}
def digest(data):
    return hashlib.sha256(data).hexdigest()
def require(ok, message):
    if not ok:
        raise RuntimeError(message)
def atomic_write(path, data):
    mode=stat.S_IMODE(path.stat().st_mode)
    fd,tmp=tempfile.mkstemp(prefix=".lf-normalize-",dir=str(path.parent))
    try:
        with os.fdopen(fd,"wb") as stream:
            stream.write(data);stream.flush();os.fsync(stream.fileno())
        os.chmod(tmp,mode)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def normalize_plan(rows,root):
    require(set(rows)==set(EXPECTED),"Seznam migrací odlišný od ověřeného balíčku.")
    plan={}
    for name,pins in EXPECTED.items():
        p=root/name
        require(p.is_file() and not p.is_symlink(),"Neplatný soubor: "+name)
        source=p.read_bytes()
        new=source.replace(b"\r\n",b"\n")
        old_hash=rows[name]["checksum"]
        require(digest(source)==old_hash,"Soubor neodpovídá evidenci: "+name)
        require(old_hash in (pins["lf"],pins["crlf"]) and digest(new)==pins["lf"],"Obsah není schválený: "+name)
        if old_hash!=pins["lf"]:plan[name]=(source,new,old_hash,pins["lf"])
    return plan
def main():
    os.umask(0o077)
    home=Path.home().resolve()
    root=home/"chat.freshcrackers.cz"
    require(m.ROOT.resolve()==root.resolve() and Path.cwd().resolve()==root.resolve(),"Nesprávný kořen aplikace.")
    load_dotenv(root/".env",override=True)
    ops=home/".fresh-ops"
    require(ops.is_dir() and not ops.is_symlink(),"Neplatný provozní adresář.")
    backup_root=ops/"release-backups"
    require(not backup_root.is_symlink(),"Neplatný adresář záloh.")
    backup_root.mkdir(mode=0o700,exist_ok=True)
    db=m.connect()
    lock="fresh-chat:"+hashlib.sha256(os.environ["CHAT_DB_NAME"].encode()).hexdigest()[:40]
    acquired=False;changed=[];commit_attempted=False
    try:
        with db.cursor() as cur:
            cur.execute("SELECT GET_LOCK(%s,30) AS acquired",(lock,))
            acquired=cur.fetchone()["acquired"]==1
            require(acquired,"Migrace právě běží.")
            db.begin()
            m.verify(cur)
            cur.execute("SELECT ENGINE AS engine FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='chat_schema_migrations'")
            require((cur.fetchone() or {}).get("engine")=="InnoDB","Ledger není transakční InnoDB.")
            cur.execute("SELECT version,checksum,applied_at FROM chat_schema_migrations FOR UPDATE")
            rows={r["version"]:r for r in cur.fetchall()}
            plan=normalize_plan(rows,root)
            if not plan:
                db.rollback();print("OK - součty již normalizovány",flush=True);return
            backup=Path(tempfile.mkdtemp(prefix="chat-migration-lf-",dir=str(backup_root)))
            with (backup/"ledger-before.json").open("x") as f:json.dump(list(rows.values()),f,default=str,indent=2)
            for name,(source,new,old_hash,new_hash) in plan.items():
                with (backup/name).open("xb") as f:f.write(source);f.flush();os.fsync(f.fileno())
            with (backup/"normalization.json").open("x") as f:json.dump({k:{"old":v[2],"new":v[3],"reason":"CRLF -> LF; verified same SQL bytes except line endings"} for k,v in plan.items()},f,indent=2)
            print("Auditní záloha: "+str(backup),flush=True)
            for name,(source,new,old_hash,new_hash) in plan.items():
                require((root/name).read_bytes()==source,"Soubor se změnil během kontroly: "+name)
                atomic_write(root/name,new);changed.append((root/name,source))
                cur.execute("UPDATE chat_schema_migrations SET checksum=%s WHERE version=%s AND checksum=%s",(new_hash,name,old_hash))
                require(cur.rowcount==1,"Záznam se změnil během kontroly: "+name)
            m.verify(cur)
            commit_attempted=True
            db.commit()
            print("OK - sjednoceno %d migrací; schéma beze změny"%len(plan),flush=True)
    except BaseException:
        if not commit_attempted:
            try:db.rollback()
            finally:
                for path,source in reversed(changed):atomic_write(path,source)
            print("STOP - změny vráceny",flush=True)
        else:
            print("STOP - výsledek COMMIT vyžaduje kontrolu; auditní záloha zachována.",flush=True)
        raise
    finally:
        if acquired:
            with db.cursor() as cur:cur.execute("SELECT RELEASE_LOCK(%s)",(lock,))
        db.close()

if __name__=="__main__":
    main()
