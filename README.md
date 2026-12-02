# Fresh Chat

Samostatný AI chat Fresh Crackers a plánovaný společný chatovací frontend pro Fresh aplikace. AI odpovědi a routing zajišťuje Fresh AI Engine. Stávající kód je **0.3.2** (Flask, MariaDB, Jinja/JS), nový Assistant UI frontend zatím není implementován.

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

## Assistant UI preview 0.4
Nové rozhraní je volitelný test. Po úspěšném CI sestavení hlavní větve a publikaci statických souborů stačí nasadit změny z `main` včetně `static/fresh-chat-ui/` na stávající EXON. Zachovat lokální produkční konfiguraci, databázi a staré UI. Od 0.4.1 jediný frontend na `/`; rollback celého předchozího vydání. [Návod](docs/assistant-ui-preview.md).

## Centrální Fresh Chat
Aktuální architektura: [Connectivity Standard v1](docs/fresh-chat-connectivity-v1.md) a [realizační backlog](docs/fresh-chat-backlog.md). Starší návrh distribuované knihovny nahrazen centrálně načítaným embedem.

## 0.4.1 – společný základ podle Emy
Před nasazením aplikovat `upgrade-0.4.1.sql` na existující databázi, potom nasadit ověřené main včetně statických souborů a restartovat Passenger. Pouze Assistant UI; rollback je celé předchozí vydání, ne URL parametr. Nové požadavky mají serverovou idempotenci a persist před voláním Engine. Žádné automatické opakování nejasného výsledku. Viz [konektivita](docs/fresh-chat-connectivity-v1.md).

Host adapter: [v1 read-only integrační návod](docs/fresh-chat-host-adapter.md). Default žádný host není povolen. Host musí implementovat autorizaci a vlastní kontextový endpoint; Fresh Key cross-app resolver a tool execution zůstávají další etapy.

## 0.4.2 – první reuse blok (vývoj)
Před nasazením aplikovat `upgrade-0.4.2.sql` po 0.4.1 a instalovat nové requirements (pypdf, Pillow). Soukromé soubory v DB: 2 MB/soubor, 6 MB/zpráva, 100 MB/uživatel; PDF text/TXT/CSV/JSON/MD; obrázky pouze upload bez vision. PDF parser oddělený proces s limity Linux. Archivace/přejmenování a serverové hledání názvu. Aktuálně pouze vývojový PR do úspěšného CI. DOCX/XLSX, OCR/vision, opětovné načítání starých příloh a browser akceptace další práce.
