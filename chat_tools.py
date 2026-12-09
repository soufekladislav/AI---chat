"""Fresh Tools catalog managed by Fresh Chat, not a second work executor.
Catalog status describes reviewed source code, never claims live deployment.
Only implemented controls can be toggled. Unknown or planned tools cannot run.
"""
import chat_store as store

# code, label, implementation state, executor, note, controllable
APPLICATIONS=(
 ("chat.session","Přihlášení a automatická identita","hotovo","Všechny aplikace","Jedno párování, lokální oprávnění a oddělená historie.",False),
 ("chat.billing","Účtování provoznímu konektoru","hotovo","Všechny aplikace","Existující API konektor, bez osobních kreditů.",False),
 ("context.page","Kontext aktuálního modulu","hotovo","Ema","Modul a projekt; detail konkrétního záznamu zatím chybí.",False),
 ("navigate","Navigace – odkaz na sekci","pilot","Ema","Stávající typovaná operace v Enginu; ověřit živý průchod.",True),
 ("ema.projects.list","Výpis projektů","pilot","Ema","ACL aplikace, stránkování; ověřit živý pracovní nástroj.",True),
 ("ema.tasks.list","Výpis úkolů","pilot","Ema","Snapshot i pracovní API; ověřit živý průchod a termíny.",True),
 ("ema.tasks.create","Vytvořit úkol","pilot","Ema","Typovaný návrh, potvrzení a skutečný zápis v Emě.",True),
 ("ema.tasks.update","Upravit úkol","pilot","Ema","Typovaný návrh a potvrzení.",True),
 ("ema.tasks.complete","Dokončit úkol","pilot","Ema","Typovaný návrh a potvrzení.",True),
 ("context.record","Přesný kontext otevřeného záznamu","rozpracováno","Ema","ID detailu e-mailu a přesná URL nejsou předávány.",False),
 ("tasks.overdue","Přehled úkolů po termínu","rozpracováno","Ema","Datum a stav jsou dostupné, chybí deterministické seskupení.",False),
 ("tools.direct","Univerzální přímé pracovní API","plán","Všechny aplikace","Společný kontrakt; současný Engine pilot je přechodný.",False),
 ("mail.search","Vyhledat e-mail / poslední od odesílatele","plán","Ema","Existují mailové funkce, nejsou vystavené chatu.",False),
 ("mail.read","Načíst konkrétní e-mail","plán","Ema","Pouze oprávněné schránky.",False),
 ("mail.draft","Připravit odpověď","plán","Ema","AI pro text, Ema vlastní koncept.",False),
 ("mail.send","Odeslat e-mail","plán","Ema","Potvrzení a skutečný výsledek SMTP.",False),
 ("mail.trash","Přesunout zprávu do koše","plán","Ema","Vratná operace, ne trvalé mazání.",False),
 ("mail.flag","Označit důležitost / přečtení","plán","Ema","Oprávnění schránky.",False),
 ("mail.to_task","Vytvořit úkol z e-mailu","plán","Ema","Zachovat odkaz na zdroj.",False),
 ("mail.assign_project","Přiřadit e-mail k projektu","plán","Ema","Bez přesunu do IMAP složky.",False),
 ("crm.contacts.search","Vyhledat kontakt","plán","Ema","Přístup podle firmy.",False),
 ("crm.contacts.update","Upravit kontakt","plán","Ema","Potvrzení zápisu.",False),
 ("github.issue.create","Zapsat Issue do GitHubu","plán","Karel","Doménová implementace není ověřena jako Fresh Tool.",False),
 ("social.post.publish","Publikovat příspěvek","plán","Linda","Doménový nástroj k integraci.",False),
 ("catalog.product.update","Aktualizovat produkt","plán","Viki","Doménový nástroj k integraci.",False),
 ("seo.audit","Spustit SEO audit","plán","Boban","Doménový nástroj k integraci.",False),
 ("finance.document.process","Zpracovat účetní doklad","plán","Eda","Doménový nástroj k integraci.",False),
 ("work.cross_app","Přímá výměna úloh mezi aplikacemi","plán","Všechny aplikace","Fresh Key identita/vazby; cílová aplikace ověří práva.",False),
)
ADVISOR=(
 ("advisor.dialogue","Konverzace poradce","hotovo","Fresh Advisor","Provozní klíč webu, limity a historie na webu.",False),
 ("advisor.local_sources","Články, produkty a veřejný katalog","hotovo","Fresh Advisor","WP dodává zdroje, Chat je zpracovává.",False),
 ("advisor.cards","Karty a ověřené odkazy","hotovo","Fresh Advisor","Karty vlastních a externích výsledků.",False),
 ("advisor.web_search","Veřejné webové vyhledávání","pilot","Fresh Advisor","Závisí také na konfiguraci webu a dostupnosti Engine.",True),
 ("advisor.registration","Nabídka registrace","hotovo","Fresh Advisor","Pouze pokud web poskytne registrační URL.",False),
 ("advisor.scenarios","Obchodní scénáře a persona","pilot","Fresh Advisor","Konfigurace webu; konkrétní scénáře vyžadují provozní test.",False),
 ("advisor.private_work","Soukromá data a pracovní zápisy","mimo rozsah","Fresh Advisor","Veřejný poradce nesmí provádět interní pracovní operace.",False),
)
def scope_for(row):
    return "advisor" if row in ADVISOR else "app:ema"
def controllable(scope,code):
    return any(r[0]==code and r[5] and scope_for(r)==scope for r in APPLICATIONS+ADVISOR)
def disabled(scope=None):
    if scope is None:
        rows=store.fetchall("SELECT scope_code,tool_code FROM chat_tool_settings WHERE enabled=0")
    else:
        rows=store.fetchall("SELECT scope_code,tool_code FROM chat_tool_settings WHERE enabled=0 AND scope_code=%s",(scope,))
    return {(r["scope_code"],r["tool_code"]) for r in rows}
def enabled(scope,code):
    return (scope,code) not in disabled(scope)
def catalog_rows():
    off=disabled()
    def row(r):
        code,label,state,owner,note,toggle=r
        scope=scope_for(r)
        return dict(code=code,label=label,state=state,owner=owner,note=note,toggle=toggle,scope=scope,enabled=(scope,code) not in off)
    return dict(application_tools=[row(r) for r in APPLICATIONS],advisor_tools=[row(r) for r in ADVISOR])
def change(scope,code,on):
    if not controllable(scope,code):raise ValueError("Unsupported tool control")
    with store.transaction() as cur:
        cur.execute("""INSERT INTO chat_tool_settings(scope_code,tool_code,enabled)
            VALUES(%s,%s,%s) ON DUPLICATE KEY UPDATE enabled=VALUES(enabled)""",(scope,code,int(on)))
def apply_policy(context):
    """Only hosted Ema pilot. Remove disabled snapshot data before AI call."""
    if context.get("app_code")!="ema":return context
    off=disabled("app:ema")
    allowed=[r[0] for r in APPLICATIONS if r[5] and ("app:ema",r[0]) not in off]
    ctx=dict(context,enabled_tools=allowed)
    data=dict(ctx.get("scope_snapshot") or {})
    if "ema.tasks.list" not in allowed:
        for key in ("open_tasks","open_tasks_count","tasks_truncated"):data.pop(key,None)
    if "ema.projects.list" not in allowed:
        for key in ("projects","projects_truncated"):data.pop(key,None)
    ctx["scope_snapshot"]=data
    return ctx
