> **Aktualizace 1.12.2026:** Cílový distribuovaný UI balíček byl nahrazen centrálním Fresh Chatem s embed Connector. Normativní standard: [Fresh Chat Connectivity v1](fresh-chat-connectivity-v1.md). Aktuální [backlog](fresh-chat-backlog.md). Tento dokument zachovává původní audit a návrh základního UI; protichůdné části o distribuci již neplatí.

# Fresh Chat — architektura a realizační plán (návrh, 2026-12-01)

## Produktové zadání
Fresh Chat je samostatný univerzální asistent na chat.freshcrackers.cz a současně jediný zdroj chatovacího UI pro Fresh aplikace. Nejde o kopii proprietárního kódu ChatGPT ani o náhradu AI Engine. Cílem je srovnatelná ergonomie a postupně dostupné schopnosti; funkce bez backendové podpory se nezobrazují. Nejprve dokončit a ověřit samostatný Chat. Potom Karel, Ema, Eda, Linda a další; zatím jejich kód ani backlog neměnit.

## Výchozí stav (audit main 60a4ea3)
- Aplikace 0.3.2: Flask, MariaDB/PyMySQL, httpx, Jinja a vanilla JS/CSS. Zachovat přihlášení/registraci, centrální identitu/SSO, účet, osobnosti, historické snapshoty, explicitní paměť, PWA, reporting pro Engine a stávající kredity/platby.
- app.py: /api/chat synchronně volá /v1/engine/run; serverová identita; CSRF; 12000 znaků vstupu. /fresh-manifest.json uvádí streaming=false a cancel_generation=false.
- chat_store.py: 80 konverzací, posledních 300 zpráv bez kurzoru, API detail nevrací message ID; historie pro model posledních 14 zpráv; uložení obou zpráv až po dokončení. Při chybě není uživatelská zpráva spolehlivě zachována.
- static/chat.js: ruční HTML, jednoduchý regex Markdown, rolování u každé zprávy; bez editace, stop, větví, příloh a skutečného streamu. Globální busy blokuje přepínání.
- Git: 2 commity, main, žádné původní Issues/Releases/open PR. Trackovaná .htaccess obsahuje hostingové cesty; do release archivu nesmí. Historické instalační návody existují, README má chybnou velikost písmen odkazu na nasazeni-0.3.2.md. Kód není živě otestován.
- AI-engine (readme uvádí 0.8.0): developer_api.md, flask_app.py, app/schemas.py, app/providers/messages.py, openai_compat.py, anthropic.py. Veřejné run/jobs synchronní výsledek nebo polling stavu; není doložený veřejný textový stream/cancel. Provider history ořezává na 10 zpráv × 3500 znaků. Skutečná produkční verze a konfigurace neověřeny.

## Architektura a zásady
- Assistant UI (MIT): https://github.com/assistant-ui/assistant-ui ; https://www.assistant-ui.com/docs/runtimes/custom/overview ; https://www.assistant-ui.com/docs/runtimes/custom/local-runtime ; https://www.assistant-ui.com/docs/runtimes/custom/external-store . React/TypeScript/Vite, uzamknout verze a zachovat licence. Nepoužít Assistant Cloud ani cizí backend, nevolat poskytovatele z browseru.
- Navržené adresáře frontend/src/{components,adapters,theme}, frontend/src/embed, tests, docs. Sestavit statické JS/CSS s hashovanými názvy do Flask static, bez Node serveru na EXON. Staré UI zachovat za feature flagem do akceptace.
- Runtime rozhodnutí po prototypu: LocalRuntime + vlastní remote thread/history adapter nebo ExternalStoreRuntime při serverem řízeném stavu; jeden server jako source of truth; neduplikovat zprávy mezi adaptéry.
- Fresh Chat UI je nezávislé na DB, přihlášení a konkrétním agentovi. Hostitelská aplikace poskytuje transport, serverové oprávnění, kontext projektu, capabilities, téma a jméno agenta. Full page a side panel, mount/unmount pro hosty bez Reactu, izolované CSS. Historie a nástroje vlastní jednotlivé backendy, Fresh Key propojuje projekty jen s oprávněním; žádný automatický přenos soukromých dat mezi agenty.
- Poppins, #9EC415, #E40058, světlý výchozí režim, česká lokalizace, ovládání ikonami s přístupnými popisky; responzivní, PWA a klávesnice. Markdown/GFM, kód, tabulky, bezpečné odkazy, žádný raw HTML.
- AI Engine je jediný směrovač modelů, účtování a nákladů. Klíče výhradně serverově; ověřená identita, ne hodnoty z browseru. Zachovat vyhrazený Chat reporting a neexportovat zprávy/paměť. Nepřidávat endpoint pro každého agenta.

## API kontrakt — návrh, zatím neimplementováno
Stávající /api/chat a /api/conversations zachovat jako kompatibilní transport pro 0.4. Nové verzované Chat API (konkrétní URI upřesnit v implementaci):
- threads: list cursor, create, detail, rename, archive/delete; messages: cursor před ID, stabilní ID, role, content parts, parent/branch, timestamp, stav a metadata.
- runs: vytvoření s client_request_id, user_message_id, conversation_id, kontext referencí a capability. Uživatelův vstup uložit před inference. Serverová deduplikace a audit; nepovažovat timeout za neprovedený placený běh.
- události: run.started, run.status, text.delta, tool.status, tool.approval, artifact, usage, run.completed/failed/cancelled; monotónní event_id a run_id; obnovitelnost od poslední události; bezpečný fallback pro neznámou část. Přenášet jen autorizovaná data, ne interní privátní reasoning.
- cancel: skutečný stav backendu; abort přenosu není zrušený provider job. Částečný text uchovat, vykázat skutečné náklady. Neopakovat side effect při regeneraci.
- Auth/CSRF, per-user/per-project ownership, role, limity, sanitizace, retenční pravidla; žádné tokeny v JS nebo logu. Aditivní SQL migrace, zachování existujících ID a persony. Serverový kontext z relevantních starších zpráv, shrnutí s odkazy a posledních tahů, podle tokenového rozpočtu; žádné tiché ořezávání ani míchání vláken.
- Existující Engine API: GET /v1/health, POST /v1/engine/run, POST /v1/engine/jobs, GET /v1/engine/jobs/{job_id}, POST /v1/engine/route. Media capability pouze dle skutečné konfigurace. Návrh univerzálního stream/cancel a kontextu viz https://github.com/soufekladislav/AI-engine/issues/1. Nepředstírat streaming: u synchronního režimu pouze pravdivá stavová indikace. Ověřit Passenger/LiteSpeed buffering/timeouts a test na stagingu.

## Rozdělení práce
EPIC #1. Priority v názvu, pořadí podle závislostí.
| Verze | Úkoly | Výstup / gate |
|---|---|---|
| 0.4 | #2, #3, #4, #5 | Reprodukovatelný build, Assistant UI nad existujícím API, historie, spolehlivé ukládání, mobil/PWA, ověření účtů a rollback. |
| 0.5 | #6, #7, #8, #9 | Skutečný stream/cancel (Engine #1), dlouhý kontext, větvení, regenerace, přílohy. |
| 0.6 | #10, #11, #12 | Projekty/paměť, typované nástroje/zdroje/schvalování, multimédia/research/hlas/artefakty podle dostupných capabilities. |
| 1.0 | #13 | Znovupoužitelný versionovaný balíček, standalone a testovací host, dokumentované API, schválené akceptační testy. |

P0 #2–#5 mohou začít bez nového Engine; #6/#7 vyžadují souběžný univerzální kontrakt. #8 závisí na #4, #9 na bezpečných uploads, #11 na typovaném transportu; #13 až po akceptaci. Verze jsou návrhy, ne vydané release.

## Definice dokončení a testy
- 1000 zpráv/150 konverzací: žádné skákání, stránkování, stabilní scroll, search, historie po reloadu.
- Mobil 360px, desktop, klávesnice, PWA, SSO, registrace, persona historických zpráv, reporting, přístupnost.
- Selhání 429/502, ztráta sítě, dva panely, duplicitní request, stop/reconnect, částečný výsledek a žádné dvojí účtování.
- Skutečný stream: první textová delta před finálním výsledkem na stagingu. Test dlouhého kontextu s referencí 50+ zpráv zpět, dlouhý kód a izolace dvou účtů a projektů.
- Přílohy: MIME/limit, kontrola obsahu, privátní download; tool writes pouze po schválení, reálný výsledek a audit.
- CI: lint, typecheck, unit/integration, frontend build, pytest, E2E smoke a kontrola release ZIP. Žádné tvrzení o průchodu, dokud testy skutečně neproběhnou.
- Staging EXON: záloha DB a app, aditivní migrace, zachování produkční .env/.htaccess/Passenger; zdokumentovaný rollback, restart a /health + manifest se skutečnou verzí.
- Distribuční balíček 1.0: stejný UI kód v standalone i mock hostu bez Reactu, verze a changelog. Teprve poté samostatné integrační úkoly pro ostatní aplikace.

## Úklid repozitáře
Zachovat main 0.3.2 a existující provozní dokumentaci. Nové dokumenty a změny přes PR; neprovádět force push, nemazat historii ani soubory produkce. .htaccess a tmp/restart.txt jsou deployment artefakty: v #2 připravit odstranění ze sledování až po ověření způsobu distribuce a ochrany lokálních kopií; nikdy nepoužívat neověřený git pull s mazáním produkční konfigurace. .env, DB, uploads, node_modules, build výstupy a ZIP vyloučit z Git podle zvoleného build procesu; release artefakty generovat CI. Staré návody zůstanou dostupné, nová jednotná dokumentace bude v docs. Zatím žádná nová verze ani release.
