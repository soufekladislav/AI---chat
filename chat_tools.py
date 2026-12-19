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
# Product-level capabilities; use the existing persistent tool-setting table.
# No entry for a future feature is allowed to create an enabled runtime tool.
CHAT=(
 ("chat.attachments","Přílohy a čtení dokumentů","pilot","Chat a vložené aplikace","PDF s textem, TXT, CSV, JSON, MD, DOCX, XLSX. Vypnutí zastaví nové nahrávání a předávání dřívějších příloh modelu; stahování z historie zachová.",True),
 ("chat.memory","Paměť napříč konverzacemi","pilot","Samostatný Chat","Explicitní poznámky a výslovné dohledání vlastního dřívějšího chatu. Vypnutí zastaví ukládání a dohledání paměti, nemaže historii.",True),
 ("chat.share","Sdílení konverzace","pilot","Samostatný Chat","Veřejné odkazy na potvrzený snímek; vypnutí zastaví nové odkazy a znepřístupní existující do opětovného zapnutí, revokace zůstává.",True),
 ("chat.dialogue","Konverzace a návazné dotazy","hotovo","Chat a Advisor","Základ produktu; bez samostatného vypínače.",False),
 ("chat.routing","Automatická volba AI modelu a fallback","pilot","AI Engine","Konfigurace modelů, schopností a cen patří do Engine.",False),
 ("chat.citations","Citace, odkazy a karty zdrojů","pilot","Chat a Advisor","Zpracování skutečných zdrojů; vyžaduje funkční vyhledávání a přejímku.",False),
 ("chat.history","Historie, přejmenování a archiv","hotovo","Chat a aplikace","Oddělená serverová historie; bez samostatného vypínače.",False),
 ("chat.identity","Přihlášení, registrace a Fresh Key","pilot","Samostatný Chat","Základ služby a identita; nastavení účtů a Engine.",False),
 ("chat.billing","Kredity, čerpání a účtování","pilot","AI Engine","Centrální účtování; ověřuje se samostatně.",False),
 ("chat.personality","Osobnost asistenta","hotovo","Samostatný Chat","Uživatelské nastavení.",False),
 ("chat.pwa","Instalace PWA a mobilní režim","pilot","Chat a Advisor","Vyžaduje přejímku na reálných zařízeních.",False),
 ("chat.speech","Diktování a předčítání","rozpracováno","Klient a AI Engine","Fresh Voice v3 – pilot přes AI Engine. Aktivace vyžaduje ověřený účet, povolení hlasu v Chat/Engine a nastavené tarify.",False),
 ("chat.news","Fresh News","pilot","Samostatný Chat","Zdroje a nastavení v samostatné sekci Fresh News.",False),
 ("chat.notifications","Oznámení","pilot","Samostatný Chat","Správa v sekci Oznámení.",False),
 ("chat.vision","Analýza screenshotů a obrázků","rozpracováno","Chat","Obrázky lze uložit, model je nyní neanalyzuje.",False),
 ("chat.ocr","OCR skenovaných dokumentů","plán","Chat","Sken bez textové vrstvy se nyní nepřečte.",False),
 ("chat.image_generate","Generování obrázků","rozpracováno","Chat","Engine má adaptér; zákaznické workflow Chatu chybí.",False),
 ("chat.file_export","Vytváření PDF, Word, Excel ke stažení","plán","Chat","Není uživatelské generování souborů.",False),
 ("chat.charts","Interaktivní grafy a diagramy","plán","Chat","Typovaný renderer není dokončen.",False),
 ("chat.stream","Skutečný streaming a zrušení běhu","rozpracováno","Chat a Engine","Zrušení UI není potvrzené zrušení poskytovatele.",False),
 ("chat.reminders","Osobní připomínky a kalendář","plán","Chat","Není dostupné jako univerzální nástroj.",False),
 ("chat.video","Analýza a generování videa","plán","Chat","Engine nemá připojený video adaptér.",False),
)

def chat_flags():
    """Fail closed for optional features if policy storage cannot be read."""
    try:
        off=disabled("chat")
        return {r[0]:("chat",r[0]) not in off for r in CHAT if r[5]}
    except Exception:
        return {r[0]:False for r in CHAT if r[5]}

def product_rows():
    off=disabled("chat")
    return [dict(code=r[0],label=r[1],state=r[2],owner=r[3],note=r[4],toggle=r[5],
                 enabled=(("chat",r[0]) not in off) if r[5] else None) for r in CHAT]

def scope_for(row):
    return "chat" if row in CHAT else "advisor" if row in ADVISOR else "app:ema"
def controllable(scope,code):
    return any(r[0]==code and r[5] and scope_for(r)==scope for r in APPLICATIONS+ADVISOR+CHAT)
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

