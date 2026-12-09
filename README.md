# Fresh Chat

> **Společná architektura Fresh Crackers (9. 12. 2026):** [FRESH-ARCHITECTURE.md](FRESH-ARCHITECTURE.md) – cílový standard a role tohoto projektu; má přednost před historickými návrhy architektury. Starší dokumentace zůstává evidencí dosavadního stavu.


Centrální AI chat Fresh Crackers s Assistant UI (React/TypeScript/Vite, Flask, MariaDB). AI odpovědi a routing zajišťuje Fresh AI Engine. Aktuální vydání **0.5.3** (přílohy DOCX/XLSX a plovoucí chat). Produkční přejímka Fresh Advisoru 0.2.0 a funkční aktualizace potvrzeny uživatelem; provozní náklady a druhý web se ověřují následně.

## Vývoj
- [Architektura, audit a roadmapa](docs/fresh-chat-architecture.md)
- [Zastřešující issue #1](https://github.com/soufekladislav/AI---chat/issues/1)
- [Backlog](https://github.com/soufekladislav/AI---chat/issues)
- [Závislost v AI Engine](https://github.com/soufekladislav/AI-engine/issues/1)

## Stávající nasazení 0.3.2
Aktualizace z 0.3.1 předává serverově ověřenou identitu uživatele pro interní statistiky Enginu 0.5.3 a poskytuje zabezpečený interní adresář aktivních účtů. Soukromé zprávy a paměť se neposkytují. Nemění se osobnosti, vzhled, PWA ani platební chování.

- [Nasazení 0.3.2](nasazeni-0.3.2.md)
- [Nasazení 0.3.1](nasazeni-0.3.1.md)
- [Nasazení 0.3.0](nasazeni-0.3.0.md)

Při nasazení zachovat produkční `.env`, `.htaccess`, Passenger konfiguraci a databázi. Tyto lokální soubory nesmí být součástí nového distribučního balíčku. Historické návody nemazat. Nová verze bude vydána až po ověření stagingu a rollbacku.

## Assistant UI – historické preview 0.4
Od 0.4.1 je nové rozhraní jediné aktivní. Po úspěšném CI sestavení hlavní větve a publikaci statických souborů stačí nasadit změny z `main` včetně `static/fresh-chat-ui/` na stávající EXON. Zachovat lokální produkční konfiguraci, databázi a staré UI. Od 0.4.1 jediný frontend na `/`; rollback celého předchozího vydání. [Návod](docs/assistant-ui-preview.md).

## Centrální Fresh Chat
Aktuální architektura: [Connectivity Standard v1](docs/fresh-chat-connectivity-v1.md) a [realizační backlog](docs/fresh-chat-backlog.md). Starší návrh distribuované knihovny nahrazen centrálně načítaným embedem.

## 0.4.1 – společný základ podle Emy
Před nasazením aplikovat `upgrade-0.4.1.sql` na existující databázi, potom nasadit ověřené main včetně statických souborů a restartovat Passenger. Pouze Assistant UI; rollback je celé předchozí vydání, ne URL parametr. Nové požadavky mají serverovou idempotenci a persist před voláním Engine. Žádné automatické opakování nejasného výsledku. Viz [konektivita](docs/fresh-chat-connectivity-v1.md).

Host adapter: [v1 read-only integrační návod](docs/fresh-chat-host-adapter.md). Default žádný host není povolen. Host musí implementovat autorizaci a vlastní kontextový endpoint; Fresh Key cross-app resolver a tool execution zůstávají další etapy.

## 0.4.2 – první reuse blok (main, CI ověřeno)
Před nasazením aplikovat `upgrade-0.4.2.sql` po 0.4.1 a instalovat nové requirements (pypdf, Pillow). Soukromé soubory v DB: 2 MB/soubor, 6 MB/zpráva, 100 MB/uživatel; PDF text/TXT/CSV/JSON/MD; obrázky pouze upload bez vision. PDF parser oddělený proces s limity Linux. Archivace/přejmenování a serverové hledání názvu. PR #31 sloučen, CI main a publikace assets úspěšné; živá EXON akceptace zatím neověřena. DOCX/XLSX, OCR/vision, opětovné načítání starých příloh a browser akceptace další práce.

## Řízení a inventář
- [Kompletní matice funkcionalit](docs/fresh-chat-feature-matrix.md)
- [Přehled převzetí řešení](docs/fresh-chat-reuse-audit.md)
- [Synchronizace GitHub Project 17](docs/github-project-17-sync.md)

## 0.4.3 – bezpečné nasazení
Použij jednotný balíček v `download/` a [návod nasazení](docs/deployment.md). Závislosti, záloha, migrace, lokální readiness a restart v jednom explicitním aktualizačním příkazu. Produkční konfigurace zůstává zachována.

## 0.4.4 – pilot plovoucího Chatu
Na přihlášených stránkách Osobnost, Profil, Paměť a Administrace je stejný Assistant UI v plovoucím panelu. Kontext je načítán ze serveru při dotazu; vlastní uložená nastavení, nikoli DOM, neuložené formuláře nebo cizí údaje. Historie zůstává stejná jako v hlavním Chatu. Administrace předává jen obecný kontext, nikoli data jiných uživatelů. Bez nové DB migrace a bez změn v Emě. [Testovací scénáře](docs/deployment.md#pilot-044).

## 0.4.5 – jednotné logo a PWA
[Dokumentace PWA](docs/pwa.md). Výrazné instalační tlačítko, pevná ikona a verze service workeru; PWA je součástí automatického release ZIPu. Bez databázové migrace.

## 0.5.2
Sjednocený účet s designem Chatu, kompaktní mobilní navigace, kruhové logo a PWA ikony. Superadmin: `/admin` nástěnka, `/admin/users` účty, `/admin/advisors` weby/Fresh Advisor, plugin a manifest, provozní odkazy. Bez změny oprávnění nebo nové DB migrace; WordPress plugin zdrojově beze změny.

## 0.5.3 – přílohy a plovoucí chat
Stejný composer a privátní úložiště v hlavním a interním plovoucím chatu. Výběr, Ctrl+V v aktivním chatu, přetažení, náhled před odesláním, zpracování DOCX/XLSX a stažení po obnově historie. Po odeslání se nejvýše osm nedávných čitelných příloh stejného vlákna předává pro návazné otázky v dosavadním společném limitu 12 000 znaků; nové soubory mají přednost. 2 MB/soubor, 6 MB/zpráva, 100 MB/uživatel. Neodeslané soubory nejsou trvale uloženy. Obrazová analýza blokována AI Engine #2. Word: tělo a tabulky; Excel: nejvýše 20 listů, 200 řádků a 50 sloupců/list, vzorce jako text. Bez nové DB migrace, nové závislosti instaluje standardní updater. Fresh Advisor 0.2.0 na veřejných webech zůstává textový. Ověřit browser Ctrl+V, drag/drop, mobilní panel a stažení z hlavního chatu po nasazení.

## 0.5.4 – registrace testerů
Přihlášení a registrace přímo v Chatu. Nové lokální účty mají vlastní scrypt hash, žádný Fresh Key ani Fresh ID; stávající centrální účty používají stejný formulář a původní backend. Nové účty se nepřipojují podle e-mailu. Dočasný režim bez ověření e-mailu a samoobslužné obnovy hesla, max. 25 účtů výchozí (CHAT_TESTER_MAX_ACCOUNTS, 0 zakáže nové), volitelný CHAT_TESTER_INVITE_CODE, 30 zpráv/den/účet + existující limity. Engine náklady jdou na stávající Chat klíč, lokální testovací účty se nehlásí jako Fresh identita; žádné nové centrální účty ani změny Advisoru. Migrace upgrade-0.5.4.sql je nutná, použít standardní updater.

## 0.5.5 / Advisor 0.2.1
Zpětná vazba v hlavním a interním plovoucím Chatu (chyba/nápad/ostatní, nové/vyřešeno v Superadminu), bez automatického přenosu historie. Nutná migrace upgrade-0.5.5.sql. Superadmin načítá odhad nákladů dokončených AI úloh přes dedikovaný klíč a nový Engine endpoint /v1/internal/chat/usage; při nedostupnosti nezobrazuje falešnou nulu. Lokální účty posílají explicitní typ identity; vyžaduje současnou aktualizaci Engine. Historické nepřiřazené úlohy nelze spolehlivě zpětně přiřadit. Interní HTTP(S) odkazy v aktuálním okně, Advisor top-level web, externí nové okno; PWA capture může řídit OS/prohlížeč. Advisor vrstva nad běžnými WP prvky (manual popover, fallback max z-index). Community uspořádání neměněno. Ověřit ve skutečném prohlížeči a publikovat oba Advisor soubory na oficiální WP aktualizační adresu.

## 0.5.6 / Fresh Advisor 0.2.2
WordPress nastavení Režim vzhledu chatu (světlý výchozí / tmavý) se předává v existujícím brand config do centrálního iframe, bez změny identity, historie a účtování. Tmavá paleta pokrývá sidebar, konverzaci, composer, odkazy a stavové prvky; explicitní barvy vlastního HTML zůstávají. Launcher na mobilu (do 767px) měří viditelnou spodní navigaci Fresh Community a zůstává 12px nad ní; mimo menu standardní odstup, desktop beze změny. Vyžaduje současný Chat 0.5.6 a plugin 0.2.2, bez nové DB migrace. Ověřit po nasazení na konkrétní šabloně.

0.5.7 / Advisor 0.2.3: shared drawer inner padding 20px (16px for <=360px), responsive visualViewport sizing, mobile link closes the Advisor before host navigation and after native external-tab opening; desktop preserves existing behavior. Same-origin and nonce checks on navigation messages. No custom HTML or DB changes.

## 0.5.8 / Advisor 0.2.4
Single authorized init includes active conversation list + latest detail; preload module in iframe, avoid redundant initial status/list and welcome flash. Authenticated iframe is retained on ordinary close within the current page; reopen checks current host actor and authorization before revealing it. Navigation discards it. Public-mode search queries whole WP catalogue by content per type, Woo SKU/category and last user context, selected pages as site guide; bounded top 8 results, no full semantic index or guaranteed recall. Verified same-origin linked source cards in shared message renderer, persisted with WP history. No arbitrary model HTML/images. Product price/stock are snapshots, no purchase operations. Visitor type and registration capability supplied; business behavior remains per-site settings. No DB migration. Real WooCommerce and live speed acceptance pending.
