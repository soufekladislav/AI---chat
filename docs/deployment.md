# Fresh Chat 0.4.3 – jednotné nasazení na EXON
Balíček download/fresh-chat.zip (stejný pro instalaci i aktualizaci), SHA256 download/fresh-chat.sha256. Obsahuje kompletní runtime, schema a migrace, frontend, návody; neobsahuje produkční .env, .htaccess, zálohy ani přístupové klíče. Na EXON není nutný Node.js.

## Z existujícího 0.4.2 / 0.4.1
1. Použij ověřený ZIP z main. Nahraj do neveřejné složky mimo kořen aplikace, ověř SHA256 a rozbal. V cPanelu naplánuj krátké servisní okno, ukonči aktivní běhy a zastav aplikaci nebo jinak zabraň novým požadavkům. Skript neovládá cPanel API.
2. V terminálu použij **přesný Python z konfigurace Passenger**:
```bash
PY=/home2/lauhannq/virtualenv/chat.freshcrackers.cz/3.11/bin/python
APP=/home2/lauhannq/chat.freshcrackers.cz
BACKUP=/home2/lauhannq/fresh-chat-backups
# v rozbalené složce release
"$PY" deploy.py --target "$APP" --backup-dir "$BACKUP"
"$PY" deploy.py --target "$APP" --backup-dir "$BACKUP" --apply --maintenance-confirmed
```
Dry-run ověřuje obsah balíčku a cestu, nikoli DB. Apply vyžaduje funkční python-dotenv a PyMySQL v existujícím venv a mariadb-dump/mysqldump. Záloha souborů, pip freeze a databáze mimo webroot, poté pip install a pip check, import Passenger, verzované aditivní migrace (GET_LOCK, checksum, evidence chat_schema_migrations), kontrola schématu a lokální smoke, publikace souborů, lokální smoke v cíli, touch tmp/restart.txt. Při chybě během publikace se vrátí soubory, DB se automaticky NEobnovuje (DDL nelze spolehlivě vrátit), pip změny se automaticky nevracejí. Při chybě před publikací se soubory nemění. Migrace již manuálně provedené se bezpečně znovu ověří/zaevidují. Zálohy jsou citlivé, pravidelně promazávat ručně dle retence. Neobnovuj DB bez rozmyslu – přepsalo by to nová data. Pro rollback použij files a previous-files.json, předchozí requirements/pip freeze; pouze po servisním okně. 
3. Pokud aplikace byla zastavena, spusť ji v cPanelu. Ověř přes HTTPS:
```bash
curl -fsS https://chat.freshcrackers.cz/health
curl -fsS https://chat.freshcrackers.cz/ready
```
Očekáváno ok:true, version:0.4.3. /ready ověřuje skutečné schéma a frontend, ne Engine kredity ani placenou odpověď. Přihlášení, historie a textový dotaz ověř ručně. Pokud selže, zkontroluj log Passenger; nepublikuj logy obsahující tajné údaje.

## Nová instalace
V cPanelu nejprve založ Python 3.11 app, samostatnou prázdnou MariaDB a uživatele s oprávněními pro schema a migrace, vytvoř .env dle .env.example a zachovej cPanel .htaccess. Do venv nainstaluj bootstrap knihovny python-dotenv a PyMySQL, pak stejný postup. Prázdná DB se vytvoří ze schema.sql; neúplná/cizí DB se odmítne. Balíček nemění Fresh AI Engine. 
## Zásady
Před spuštěním migrací vždy záloha. Nikdy automatické pip/DDL při webovém requestu. Před nasazením ověř CI; živé EXON prostředí není součástí GitHub CI. Rollback celého předchozího vydání, ne staré UI. Změny schema.sql + nová neměnná migrační položka v chat_migrations.py; staré migrace neměnit.

Cílový Python musí odpovídat PassengerPython v .htaccess. Apply vyžaduje potvrzené servisní okno. DB obsahující cizí tabulky se odmítne.

## Pilot 044
0.4.4 používá stejný updater a existující migrace. Ověřit `/health` a `/ready` s verzí aktuálního balíčku. Po přihlášení otevřít Osobnost, Profil, Paměť; v pravém dolním rohu Fresh Chat. Zeptat se na aktuální stránku a uložený styl, jméno nebo počet poznámek; změnit a uložit nastavení, znovu otevřít a ověřit čerstvá data. Rozpracované neuložené formuláře se nečtou. Ověřit pokračování stejného vlákna v hlavním chatu a panelu, zavření a otevření panelu, mobil 360px, přílohy a odhlášení. V administraci jen obecný kontext, žádná data cizích účtů. Nepřihlášený panel je zakázán; před prvním uložením osobnosti informuje uživatele. Panel je read-only vůči nastavení (výslovný příkaz k uložení poznámky nadále funguje jako běžná funkce chatu). Externí adapter Emy zatím nezměněn.

## 0.5.2 – účet a Superadmin
Bez nové migrace (stávající schema 0.5.0 musí být nasazené). /admin je nástěnka; dřívější seznam účtů je na /admin/users, jednotlivé účty i Fresh Advisor /admin/advisors a jejich POST endpointy zůstávají. Stávající role admin je zobrazena jako Superadmin, žádná změna oprávnění. Připojené weby pouze uvnitř administrace. Nástěnka používá lokální agregované počty, nikoli výpis citlivých dat nebo živé dotazy na Engine. Na mobilu zkontrolovat menu, stránku profilu, osobnost, paměť, řádkové účty, limity Advisoru, párovací kód, plovoucí panel a PWA. Ikony mají kulatý badge; aktualizace systémové ikony závisí na OS, identita manifestu zůstává stejná. WordPress plugin zdrojově neměněn.

## 0.5.4 – lokální registrace testerů
Standardní updater provede novou migraci upgrade-0.5.4.sql: povolí NULL Fresh ID a vytvoří samostatné tabulky pro scrypt hashe a přihlašovací limity. Existující účty, ID, role a historie se nemění. Před nasazením záloha; starší aplikace není plně kompatibilní s novými lokálními účty (návrat na starou verzi pouze s vyhodnocením dopadu). Nastav CHAT_TESTER_INVITE_CODE jako neveřejný kód pro uzavřené testování; bez něj je registrace otevřená do výchozí kapacity 25 (CHAT_TESTER_MAX_ACCOUNTS, 0 vypne novou registraci). Dočasně bez ověření e-mailu a samoobslužného resetu. Zkontroluj registraci, odhlášení, opětovné přihlášení, stávající admin login, deaktivaci v Superadminu, /ready a skutečný AI dotaz. Lokální účty využívají stávající Chat Engine klíč bez předstírání Fresh identity, náklady zůstávají na provozovateli. Limit 30 zpráv/den a existující persona/rate limity nejsou finanční strop.

## Jednotný účet a Fresh Key (P0)
Nejdříve nasadit kompatibilní Engine s /v1/internal/chat/account/bootstrap.
Použít dedikovaný klíč Fresh Chat, který odpovídá FRESH_CHAT_ENGINE_KEY v Engine.
Zapnout FRESH_CHAT_UNIFIED_ACCOUNTS=true a FRESH_CHAT_BILLING_UI=true až po ověření služby.
Před migrací záloha. V aktivním Chat venv a jeho aplikační složce:
```bash
python -m flask --app app account migrate-engine-accounts
python -m flask --app app account migrate-engine-accounts --apply
```
První příkaz nic nemění, druhý ověřuje centrální ID přes Engine, zřídí či propojí existující kreditový účet a vypíše souhrn bez osobních údajů. Lokální účty bez ověření musí prokázat původní přihlášení a centrální SSO v Můj účet. Zachovává se Chat ID a historie; hesla se nekopírují. Konflikty nelze spojovat pouze podle shodného e-mailu. Nové registrace vyžadují centrální ověření a aktivaci Chatu; retry je v profilu. Před zapnutím FRESH_CHAT_CUSTOMER_BILLING v Engine ověřit, že všechny platící účty mají vazbu a testovací účty mají plán přechodu. Fresh Advisor používá dosavadní účtování webu. Bez nového DDL.

## Připojené aplikace (0.6.11)
Aktualizace obsahuje aditivní upgrade-0.6.11.sql; standardní deploy jej aplikuje, ručně po záloze `python chat_migrations.py --apply`. Nově Superadmin → Připojené aplikace. Vytvořit kód ema, origin skutečné HTTPS adresy Emy, název Ema. Párovací kód předat serveru Emy (CLI v její aktualizaci). Po spárování ověřit GET /embed?app=ema (200, správný frame-ancestors), poté ověřené lokální ID Emy propojit s existujícím Chat účtem ve stejném Superadminu. V1 ruční ověření správce, nikoli automatická Fresh Key synchronizace. Registry DB má přednost před původní konfigurací; existující env hosty dál fungují, deaktivace DB záznamu blokuje fallback. Tajemství je šifrováno pomocí CHAT_HOST_ENCRYPTION_SECRET (volitelný stabilní klíč alespoň 32 znaků; jinak CHAT_SESSION_SECRET). Při změně klíče znovu spárovat. Fresh Advisor beze změny. Paušály a pracovní orchestrace zatím nejsou součástí tohoto release.

## Ema pracovní dialog (0.6.12)
Až po spárování a ověřené vazbě Emy v Engine, nastav Engine work API podle Ema pilot dokumentace. Vložený chat předává ověřený kontext; Engine zvolí čtení/navigaci nebo typovaný návrh úkolu. Potvrzení tlačítkem je serverový požadavek mimo model. Skutečné potvrzení Emy se uloží do historie s ID a odkazem; nejistý zápis se neopakuje automaticky. Paušální účtování a nástroje pošty zatím neaktivovány. Standalone a Advisor beze změny.

## 0.6.14 – oprava Připojených aplikací
Prázdný výsledek DB registru může být n-tice; před přidáním původních FRESH_CHAT_HOSTS_JSON vazeb se převede na seznam. Pokud schéma chybí, Superadmin zobrazí kontrolovanou chybu 503 a návod k migraci místo HTTP 500. Deploy smoke nově ověří skutečnou čtecí cestu registru. CI testuje přihlášeného správce, legacy registr, prázdnou DB, párovací kód, opakování, ruční vazbu účtu a odpojení. Není nová migrace, zachovány 0.6.11/0.6.12; standardní deploy. Produkční příčina bez tracebacku není jistá. Ověřit /health, /ready a přihlášený /admin/apps.

## 0.6.15 – centrální chyby
Engine /internal/engine/diagnostics?section=errors vrací provozní chyby Chatu a neúspěšné Advisor runs; bez obsahu zákaznických zpráv. Zápis chyb je best effort; nepřerušuje odpověď. Volitelně FRESH_DIAGNOSTIC_LOG_FILE (absolutní lokální soubor) a FRESH_DIAGNOSTIC_LOG_TZ umožní omezený výpis typů chyb z existujícího logu. Nepředává raw logy. Pro chyby před startem Passengeru musí soubor existovat a čtecí proces být funkční; použij samostatný hostitelský sběrač v Engine repo. Žádné nové DDL, žádný update WP pluginu.

## Hostované aplikace (0.6.16)
Po nasazení kompatibilního Engine 0.8.16+ a aditivní migraci 0.6.16 znovu jednou spáruj Emu přes Superadmin → Připojené aplikace. Ema předá existující ověřený provozní API klíč server-to-server při párování. Chat jej ověří v Engine a uloží šifrovaně stávajícím host key mechanismem. Žádné ruční mapování jednotlivých uživatelů; až po ověření relace hostem vznikne interní technické ID (role embedded, bez přihlašovacích údajů). Původní mapování zachovat pro historii; při změně klíče znovu spárovat. Modelové požadavky a potvrzení operací použijí skutečný konektor aplikace, nikoli osobní Chat kredit. Dedikovaný Chat servisní klíč navíc ověřuje důvěryhodný původ v Engine. Starý host bez provozního klíče musí být znovu spárován; žádný fallback na osobní peněženku. Samostatný Chat a Advisor zachovány. Technický privacy_ack_at je interní čas založení záznamu, nikoli samostatná registrace nebo souhlas zákazníka.

## Fresh Tools 0.6.17
Nasadit nejprve Engine 0.8.17 (vynucuje seznam povolených nástrojů současného Ema pilotu i při potvrzení), potom Chat 0.6.17 s aditivní migrací. Superadmin → Připojené aplikace → Fresh Tools · aplikace / Advisor. Stav je revize kódu, nikoli živá certifikace. Ema pilot má přepínače navigace/projektů/úkolů; data vypnutého výpisu se neposílají v novém snapshotu, historie se nemaže. Advisor má globální bránu web search, lokální konfigurace zůstává další podmínkou. Plánované nástroje nejsou spustitelné. Odpojit zruší relace, zachová šifrované párovací údaje; Znovu připojit ověří API klíč a obnoví existující konektor. Nové párování je potřebné při změně klíče, originu či prvním připojení. Přímý pracovní kontrakt mezi aplikacemi zůstává další etapou.

## 0.6.18
Superadmin má dvě oddělené stránky: Připojené weby = konektory a funkce Fresh Advisoru; Aplikace = konektory a funkce pracovních aplikací. Staré odkazy ?tab=tools/advisor jsou přesměrovány. Beze změn databáze nebo párování.

## 0.6.26.2 – relace a oznámení
Standardní plný deploy s DB zálohou, pip install a aditivní migrací upgrade-0.6.26.2.sql. Python 3.11. Relace 30 dní s prodloužením nejvýše denně v DB; odhlášení zneplatní serverový token a navázané push odběry. Existující permanentní cookie v původní platnosti 12 h se převede při použití. Zachovat CHAT_SESSION_SECRET a HTTPS. Interní oznámení fungují bez další konfigurace. Pro push vytvořit jednou stálý privátní klíč mimo aplikační složku, např.:

```bash
cd /home2/lauhannq/chat.freshcrackers.cz
PY=/home2/lauhannq/virtualenv/chat.freshcrackers.cz/3.11/bin/python
"$PY" -m flask --app app notices generate-key /home2/lauhannq/fresh-chat-vapid.pem
```
V existující .env doplnit CHAT_PUSH_VAPID_KEY_FILE=/home2/lauhannq/fresh-chat-vapid.pem a CHAT_PUSH_VAPID_SUBJECT=mailto:skutecny-kontakt@vase-domena.cz (použij reálnou provozní adresu). Klíč nepřepisovat, nezveřejňovat; 0600. Restart Passenger. Cron (stávající mechanismus EXON, bez trvalého procesu): každých 5 min `cd /home2/lauhannq/chat.freshcrackers.cz && /home2/lauhannq/virtualenv/chat.freshcrackers.cz/3.11/bin/python -m flask --app app notices deliver --limit 20`, denní upozornění např. 07:17 a 11:17 `... -m flask --app app notices news-digest --limit 50` (čas v zóně cronu ověřit). News jen opt-in, aktuální český kalendářní den, max 60 různých feedů za běh, max jedno oznámení na uživatele/den. V aplikaci povolit odběr na každém zařízení. Push payload je obecný bez soukromého textu; klik otevře centrum oznámení. Doručení závisí na prohlížeči/OS, iOS vyžaduje instalaci na plochu. Selhání push se neztrácí z interní schránky; nejasný pokus se automaticky neopakuje. Kontrola: 30denní cookie, zneplatnění po logout, admin broadcast, dvě zařízení, povolení/zakázání, skutečný push při zavřené PWA, denní News, mobilní menu. CI používá testovací databázi, reálné doručení nutno ověřit produkčně.

## 0.6.26.4 – standalone frontend
Hlavní Chat používá fyzické soubory entry-<verze>.js a style-<verze>.css, aby CDN nebo prohlížeč nemohl zaměnit aktualizaci za dřívější URL. Stabilní entry.js/style.css zůstávají pro Advisor a vložené aplikace. Build vytváří obě identické varianty; release a deploy kontrolují shodu a přítomnost zvonku. Browser test nad skutečným rozbaleným ZIP ověřuje horní lištu, nepřečtený počet, nepřítomnost velkého tlačítka a mobilní režim. Bez nové migrace nebo konfigurace.

## 0.6.26.16: veřejná data a skutečná produkční přejímka
Instalátor rozbaluje balíček v soukromém režimu (umask 077); pro manifestem
deklarované veřejné soubory v static/ a dva veřejné instalační soubory Advisoru
nastaví explicitně 0644 a jejich adresáře 0755. Konfigurace, Python kód, šablony,
ostatní soubory ani zálohy se tím nestávají veřejnými. Kontrola oprávnění je
součástí publikace. Při nasazení na EXON používejte také
`--public-origin https://chat.freshcrackers.cz`; přejímka po restartu ověřuje
health, ready, HTTP 200, MIME typ a SHA-256 veřejného CSS, JS, loga a PWA JS.
Případně samostatně z nasazeného kořene spusťte
`python deploy_check.py --public-files --public-origin https://chat.freshcrackers.cz`.
Lokální Flask test není důkazem dostupnosti LiteSpeed assetů. Při neúspěšné HTTPS
přejímce nevydávejte verzi za produkčně ověřenou; zkontrolujte stav a zálohu.
SQL migrace mají pevný LF formát v .gitattributes, aby se neměnily jejich
historické byte-for-byte součty. Žádné historické SQL se nemění.

## 0.6.26.17 – výslovné dohledání vlastního předchozího chatu (P0)

Při výslovném požadavku na návaznost v samostatném Chatu se využívá stávající DB, identita a nastavení `chat.memory`. Vyhledává se nejvýše v 80 posledních aktivních jiných konverzacích uživatele (první 4 a posledních 14 uživatelských zpráv); omezené úryvky, normalizace diakritiky a jednoduchá tolerance překlepů/koncovek. Při shodném skóre nabídne volbu, při chybějících důkazech se nedoplňuje z internetu. Vybraná konverzace se znovu autorizuje a omezené výňatky jsou předány jako DATA `private_history` v jednom běžném Engine požadavku bez opt-in web operace; bez doplňkových placených požadavků. Zdrojem je odkaz a datum skutečného původního vlákna, jehož detail dále ověřuje vlastnictví. Archivované/smazané konverzace, cizí účty a Advisor/host scope se automaticky nezahrnují. Nejde o úplné sémantické prohledávání veškeré historie. Při vypnuté paměti není přístup k jiným vláknům; ruční historie funguje. Bez DB migrace, změny dependencies, Engine release či změn hlasového runtime.

Přejímka: ze samostatného nového chatu požádat o návaznost na dřívější konkrétní projekt; ověřit správný obsah, odkaz a neprovedení web hledání; dva podobné projekty, vypnutá paměť, izolovaný druhý účet, návrat do původního vlákna. Superadmin zobrazuje hlas jako rozpracovaný, ne jako funkční: diktování a dialog dosud nejsou zapojené; předčítání Fresh Voice zůstává vypnuté.



## 0.6.26.18: Fresh Search a Fresh Voice v3 (pilot)
Vyhledávání historie čte názvy i celé texty zpráv obou rolí ze stejného zdroje, vždy v oprávněném scope a s paginací výsledků. Automatické navázání vybírá relevantní omezené výňatky, nikoli celý archiv. Odkaz na veřejný snímek Fresh Chatu se ověřuje v databázi, bez HTTP fetch a bez předání tokenu modelu či veřejnému hledání. Neplatný/odvolaný odkaz selže lokálně. Externí sdílené odkazy (např. ChatGPT) nejsou interní resolver.

Hlas je výchozím nastavením vypnutý. Nejprve nasaď Engine Voice v3, nastav rozpočty, ověřené ceny, podmínky zpracování u poskytovatelů a Google service účet. Poté zapni FRESH_CHAT_VOICE_ENABLED=true pouze pro pilot; hlas dostupný výhradně v samostatném přihlášeném Chatu s propojenou identitou a připravenou capability. Diktační tlačítko vloží editovatelný koncept; vlna při prázdném vstupu spouští explicitní tah dialogu, po ručním ukončení odešle přepis a přehraje odpověď. Každý další tah spustí uživatel. Limit 60 sekund, placené přehrávání po úsecích max 1000 znaků. Zastavení klienta nemusí zrušit již přijatý placený požadavek. Starý offline pilot v2 zůstává deaktivovaný, model se v klientu nenačítá.

Přejímka: CI MariaDB + UI, EXON /ready, reálné Android/iOS PWA, Safari/Chrome a desktop: mikrofon, zamítnutí oprávnění, stop/navigace, dialog, přerušení přehrávání, blokované autoplay, kredit a opakovaný požadavek. Bez přejímky nepovolovat produkční hlas. Advisor a hostované aplikace použijí společnou komponentu až po ověření platební identity/iframe oprávnění.

## 0.6.26.19: čitelné vlastní zprávy a vymezený hlasový pilot
Vlastní Markdown zprávy používají kompaktní seznamy, odstupy a zachovávají zalomení textu; styl odpovědí asistenta se nemění. Nepotvrzený výsledek má jednu výzvu ke kontrole historie bez automatického opakování. Voice v3 je nadále volitelný: `FRESH_CHAT_VOICE_ENABLED=true` má účinek pouze pro explicitní kladná Fresh account ID v `FRESH_CHAT_VOICE_PILOT_FRESH_IDS` (odděleno od billing rollout). Prázdný/neplatný seznam skryje ovládání, mikrofon a odmítne přímé hlasové požadavky. Dostupnost poskytovatele se stále ověřuje přes Engine.


## 0.6.26.20: plošné zpřístupnění Fresh Voice
Po konfiguraci poskytovatelů a ověření Engine nastav současně `FRESH_CHAT_VOICE_ENABLED=true` a `FRESH_CHAT_VOICE_ALL_FRESH_ACCOUNTS=true`. Platí pro všechny přihlášené uživatele s kladným Fresh account ID, bez povinného seznamu pilotních účtů. Engine nadále odmítá neověřený/nezpůsobilý kreditový účet a uplatňuje limity i zaúčtování. Lokální účty bez propojení, hostované kontexty a Advisor nejsou touto změnou přepojeny na osobní účet. Advisor vyžaduje samostatnou integraci s kreditovým konektorem webu (včetně hostů) a oprávnění iframe. Výchozí stav obou přepínačů je vypnutý. Pokud se hlas nedaří, vypni globální přepínač a zachovej textový chat.
