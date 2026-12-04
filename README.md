# Fresh Chat

Centrální AI chat Fresh Crackers s Assistant UI (React/TypeScript/Vite, Flask, MariaDB). AI odpovědi a routing zajišťuje Fresh AI Engine. Aktuální main je **0.4.2**; produkce 0.4.1 byla potvrzena uživatelem. 0.4.2 má ověřené CI, ještě čeká na produkční přejímku.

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
