# Fresh News – první integrační větev

Cíl: akvizice registrací přes bezplatný osobní feed; české zprávy odkazují na vydavatele. Bez redakčního generování článků a bez archivu. Fresh News je mezi instalací a novým chatem; nastavení v profilu; superadmin eviduje zdroje a žádosti z iframe.

## Data a provoz
- DB: pouze konfigurace zdrojů, kontaktní údaje, preference, oblíbené domény a uložené URL. Žádné titulky, články, fotky ani historie čtení v DB.
- RSS/Atom: HTTPS, omezená velikost, defusedxml, kontrola DNS a připnutí veřejné IP, kontrola každého přesměrování. Pending zdroje se nenačítají.
- Cache: RAM konkrétního Passenger procesu, TTL 10 minut (neúspěch 1 minuta), max. 128 feedů, max. 3 síťové workery. Nejde o sdílenou cache mezi procesy. Načítá se při požadavku, bez cron špiček. Obsah po expiraci není poskytován a při další operaci se čistí. Při větším provozu vyžaduje koordinovanou centrální volatilní cache a globální limit.
- Zatím maximálně šest zdrojů na jednu dávku a třicet položek ze zdroje. Přehled se načítá postupně.
- Veřejný formulář: bez účtu, podepsaný časově omezený token, omezení iframe na Fresh Crackers, pending schválení, jednoduchá ochrana před spamem. Správce ověřuje vydavatele a podmínky feedu před aktivací.
- Uložený článek = URL a název vydavatele, žádný obsah. Oblíbené médium = doména vydavatele.

## Záměrně nedokončeno / blokery veřejného spuštění
- Překlad zahraničních titulků a úplných článků: AI Engine `app/engine.py` podle konfigurace `store_payloads` ukládá prompt, context a response; před implementací je nutné ověřit nebo doplnit režim bez ukládání payloadů, preview i logů v celé trase a podmínky poskytovatelů. Pro úplný překlad ověřit oprávnění vydavatele. Do té doby původní zahraniční titulky a odkaz na originál.
- Nastavení feedu konverzací: napojit na existující nástrojový mechanismus s potvrzením uživatele; nepoužívat prompt s celým článkem v běžném uloženém chatu.
- Kreditový systém: stávající Engine billing není tímto PR aktivován; ověřit účtování a náklady bezplatných titulků před spuštěním. Žádné placené AI volání z tohoto modulu.
- Doplnit a ověřit konkrétní RSS feedy, rozšiřit správu kategorií, statistiky souhrnných prokliků a zdrojové zdraví. Veřejný formulář má zatím per-process rate limit, doplnit globální ochranu před plošným nasazením.
- PWA/widgety, reklamy, notifikace mimo rozsah.
- Nasazovat až po CI, migraci, ověření mobilního UI a přijetí žádosti v reálném iframe. Nejde o hotové produkční vydání.

Adresa zahraničního článku se předává v URL fragmentu, který není posílán serveru; detail před schválením překladů pouze otevře originál. Odkazy a titulky z feedu jsou zpracovány jako nedůvěryhodná data.

## 0.6.22 – integrační druhá etapa
Přidaný klient odděleného Engine endpointu /v1/internal/news/run (Engine PR #39), titulky v RAM (max 10 nových na dávku, originál jako fallback), návrh preferencí v profilu s ručním potvrzením, dočasná otázka k titulku či schválenému textu a překlad veřejného článku na vyžádání. Žádné ukládání obsahu do běžné historie. Schválení práv po jednotlivých zdrojích, 18 kandidátních feedů přes tlačítko superadmina, agregované denní prokliky bez identity/URL. Statistiky nejsou unikátní návštěvy. Výchozí feedy nejsou automaticky aktivní; jejich adresy a licence ověřit na serveru. Zahraniční obsah se překládá až po aktivaci FRESH_NEWS_AI_ENABLED=true a schválení zdroje. Překlad článku je konzervativní extrakce veřejných odstavců v HTML article, nepodporuje všechny weby ani JS/paywall; neobchází omezení. Nastavení kreditů viz docs/fresh-news-rollout.md. Předchozí seznam blokérů výše je historický: implementace existuje, ale vyžaduje CI a produkční akceptaci. Asistent pro zprávy je oddělené dočasné rozhraní, nikoli ukládané hlavní vlákno. Automatické překlady titulků jsou postupné při načítání, nikoliv denní cron.

Hlavní Fresh Chat navíc podporuje explicitní pokyn „Nastav mi Fresh News …“: pouze z aktuálního zadání navrhne strukturované preference, předvyplní profil na 10 minut a čeká na potvrzení. Nevytváří zpravodajské články ani automaticky nezapisuje změny. Kontext článků je záměrně v odděleném dočasném rozhraní.

## 0.6.24 – sjednocení UI
Jednotná navigace 265 px, pevné spodní ovládání účtu a pouze čtení existujícího kreditového API, logo odkazuje na Fresh Crackers, wordmark na aplikaci. Sdílený feedback Jinja/JS i pro hlavní chat, existující drawer rozšířený o News a ostatní přihlášené stránky. Hostované veřejné formuláře zůstávají bez draweru; nepřihlášený má odkaz na přihlášení. RSS obrázky pouze URL v RAM a lazy browser loading, placeholder při absenci/chybě. Detail zprávy v interní stránce se sandbox iframe a trvale viditelným originálem: X-Frame-Options/CSP vydavatele nelze obejít, bez proxy a kopírování obsahu. Uložené odkazy mají detail bez dočasného AI tokenu. AI dotazy k článku zůstávají oddělené od ukládané historie. Účty, tarif, promo a billing se nemění. Provozní ověření desktop/mobil/PWA a konkrétních vydavatelů nutné.

Proklik je pokus o otevření stránky vydavatele v detailu, nikoli ověřená návštěva. Zpět používá původní URL rubriky, nikoli vnořenou historii iframe. Na externí stránce může být blokován vložený prohlížeč, cookies, skripty nebo interakce; originál zůstává k dispozici. Ve veřejném formuláři pro vydavatele zůstává integrace bez chat launcheru, aby nepřekrývala hostující web.

## 0.6.25 – oprava otevírání článků
Titulek i obrázek českého i zahraničního článku vedou přímo na originální web vydavatele v novém kontextu prohlížeče (`target=_blank`, `noopener noreferrer`), stejně jako uložené odkazy. Feed zůstává otevřený. PWA může předat odkaz externímu prohlížeči podle platformy. Nepoužíváme iframe ani proxy: omezení vydavatele nelze spolehlivě obejít. Interní detail slouží pouze explicitní akci Zeptat se a zachovává odkaz Originál i návrat do původní rubriky. Prokliky počítáme při skutečné akci na odkaz, ne při otevření AI detailu; nejde o potvrzené návštěvy. Překlady, AI Engine, účty a účtování beze změny. Regresní test navigace je součástí CI.

## 0.6.26 – sjednocení navigace
Sdílený CSS standard app-navigation.css pro samostatný React Chat a HTML stránky News/profil. Společný wordmark, tlačítka a spodní účet, verze ze serverového APP_VERSION uprostřed horní lišty. News rubriky v levém menu (mobil v menu), podle uživatelských preferencí; horní lišta jen název, verze, oblíbené, uložené, nastavení. Veřejný feed má také navigaci. Profil bez technického tlačítka Engine retry; endpoint i bootstrap po přihlášení zachovány pro pozdější řešení účtů. Překlady, účty, databáze, paměť a navigace na originály se nemění. Advisor a drawer mimo sjednocení.

## 0.6.26.1 – mobilní hotfix (nezávislý na překladech)
Jedno skutečné levé menu pro desktop i mobil/PWA, bez duplicitního popup menu. Na mobilu se otevře hamburgerem v horní liště a zavře křížkem, mimo menu nebo Escape. Kategorie mají vlastní scroll a účet zůstává dole. News má jedinou kompaktní horní lištu, verze v samostatném sloupci; nastavení pouze nutnou mobilní navigaci, desktop bez další lišty. Překlady a Engine beze změny. Verze hotfixu 0.6.26.1 před samostatným PR 0.6.27; bez nové migrace. Ověřit 320/390/767/1024 px a skutečnou PWA.

## 0.6.26.2 – vyvážený feed a WP obrázky
Pro mě: deterministické střídání skupin vydavatelů podle domény a témat, nejvýše 6 načtených feedů na požadavek; jedno místo na vydavatele v kole. Další kolo až po průchodu všemi vydavateli. Více RSS stejné domény rotuje. Oblíbený zdroj se upřednostní v rámci tématu. Přeskočení známých vyčerpaných stránek využívá stávající dočasnou RAM cache; příchozí novinky mohou změnit průběh stránkování, klient odstraňuje duplicitní URL. Nejde o ideologické hodnocení ani seskupení podle skutečného vlastníka médií. Ostatní pohledy zůstávají chronologické. RSS obrázky: přednost má explicitní media/enclosure, fallback HTML img v content:encoded, content, description nebo summary. Bez scraping, proxy či uložení obrázku; chybí-li v RSS, zůstane placeholder. Překlady nezměněny.

## 0.6.26.3
Zvonek v horní liště Chat a News s nepřečteným počtem; běžný odkaz pod profilem a v nastavení. Jeden přepínač pro oznámení a denní News. Vypnutí ruší push odběry celého účtu a denní souhrn, schránka zůstává dostupná. Prohlížeč musí povolit systémový push; pokud chybí souhlas, zobrazí se pouze potřebná akce. Stávající odběry a nastavení zachovány při aktualizaci. Bez změny DB schématu, RSS, AI nebo překladů. Doručení již odeslaného push nelze vzít zpět.
