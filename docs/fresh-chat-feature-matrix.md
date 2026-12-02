# Fresh Chat – centrální matice funkcionalit
Revize 2.12.2026. Stav zdrojového kódu, nikoli provozní přejímka. Fresh Chat main 0.4.1 nasazena dle uživatele; 0.4.2 PR #31 sloučen do main, 22/22 automatických testů a publikace assets úspěšné; produkční přejímka dosud neprovedena. Detailní zdroje a omezení: [reuse audit](fresh-chat-reuse-audit.md), [connectivity](fresh-chat-connectivity-v1.md). Ano = nalezená implementace, Č = částečná/omezená, M = v jiném modulu nikoli nutně chatu, — = nenalezeno při auditu. PR #31 = implementováno v main 0.4.2, CI prošla, čeká na produkční přejímku. Neznamená automaticky hotovo. Původní porovnání rozšířeno o všechny backlog oblasti a schopnosti pracovníků.

| Funkcionalita | Fresh Chat 0.4.1 | Ema | Karel | Linda | Boban | Eda | Cílový stav / převzetí | Issue |
|---|---|---|---|---|---|---|---|---|
| Nové jednotné Assistant UI, Poppins/brand | Ano | — | — | — | — | — | zachovat centrální UI | #3 |
| Historie konverzací | Ano | Ano | Ano | Ano | Ano | Ano | centrální se scope | #4 |
| Stabilní ID zprávy | Ano | Ano | Ano | Č | Ano | Ano | zachovat | #4 |
| Přejmenování | — | — | Č | — | Ano | — | PR #31 | #4 |
| Archivace a obnova | — | — | — | — | Ano | Č | PR #31 | #4 |
| Mazání vlákna | Ano | Č | Č | — | Ano | — | zachovat a ACL | #4 |
| Serverové hledání názvu | — | — | Č | — | — | — | PR #31 | #4 |
| Stránkování historie | Č | Č | Č | Č | Č | Č | skutečný cursor, ne pevné limity | #4 |
| Vyhledávání ve starších zprávách pro AI | Č | — | Ano | Č | Č | — | Karel relevant retrieval | #7/#10 |
| Dlouhý kontext, tokenový rozpočet | Č | Č | Č | Č | Č | Č | Karel retrieval + Engine | #7 |
| Uložení zprávy před Engine | Ano | Ano | Č | Ano | Ano | Ano | zachovat | #4 |
| Request ID / ochrana duplicit | Ano | Ano | Č | Č | Č | — | ověřit Engine end-to-end | #4/#25 |
| Stav pending/completed/unknown | Ano | Č | Č | Č | Č | Č | obnovit po reloadu | #4/#5 |
| Koncept zprávy | Ano | Ano | Č | — | Ano | — | test ve všech režimech | #5 |
| Datum a čas zpráv | — | Č | Č | Ano | Ano | Č | PR #31 | #5 |
| Rolování a dlouhé odpovědi | Č | Č | Č | Č | Ano | Č | test Assistant UI | #5 |
| Desktop/mobil/PWA | Č | Č | Č | Č | Č | Č | provozní akceptace | #5 |
| Streaming skutečných tokenů | — | — | — | — | — | — | Engine závislost | #6 |
| Stop/cancel a reconnect | — | — | — | — | — | — | Engine závislost | #6 |
| Editace/regenerace/větvení/feedback | — | — | — | — | — | — | nový standard | #8 |
| Markdown/GFM | Ano | Č | Č | Ano | Ano | — | zachovat, žádný raw HTML | #11 |
| Tabulky | Ano | — | — | — | Ano | — | zachovat | #11 |
| Kód a copy | Ano | — | Č | — | Ano (kód) | — | zachovat | #11 |
| Klikatelné externí Markdown odkazy | Ano | — | Č | Ano | Ano | Č | PR #31 explicitní http(s) URL | #11 |
| Holé URL | Č | — | Č | Ano | Č | — | GFM a bezpečné link testy | #11 |
| Interní navigační odkazy | — | — | Ano | Ano | Ano | M | typed resource_ref a registrovaný origin | #11/#24 |
| Akční tlačítka / proaktivní nabídky | — | — | Ano | Ano | Ano | M | typed UI, žádný modelový write URL | #11/#25 |
| Zdrojové citace / provenance | — | — | Č | Č | Ano | Č | Karel/Boban, explicitní čas a čerstvost | #11/#22 |
| Načtení obsahu URL | — | — | Ano | Č | Č | — | Karel source resolver + bezpečnost | #22 |
| Obecné webové vyhledávání | — | — | — | — | — | — | nové ověřené search API | #22 |
| Upload více souborů | — | — | — | M | — | Ano | PR #31 | #9 |
| Ctrl+V screenshot | — | — | — | — | — | — | PR #31 | #9 |
| Drag & Drop příloh | — | — | — | M | — | — | PR #31 | #9 |
| Přílohy – preview/chip/odebrání | — | — | — | M | — | Č | PR #31 chip/odebrání, preview/progress zbývá | #9 |
| Privátní soubory, hash, download | — | — | M | M | — | Ano | PR #31 DB, scope ACL/kvóta, retence zbývá | #9 |
| PDF textová extrakce | — | — | — | — | — | Ano | PR #31 pypdf, limity, page marker | #16 |
| TXT/CSV/JSON/MD | — | — | — | — | — | Ano | PR #31, UTF-8 | #16 |
| DOCX/XLSX | — | — | — | — | — | — | nový parser + testy | #16 |
| Sken/OCR | — | — | — | — | — | Č | rozpoznání needs_vision, skutečná OCR chybí | #16/#17 |
| Předání obrázku Enginu | — | — | — | M | — | Ano | ověřit image.understand a účtování | #17 |
| Validace obrázku, rozměry | — | — | — | M | — | Č | PR #31 validace, optimalizace zbývá | #9/#17 |
| Generování obrázků | — | — | — | M | — | — | Linda image worker, bezpečné assets | #19 |
| Grafy | — | — | — | — | M | — | Boban statistiky; typovaný renderer | #18 |
| Diagramy a matematika | — | — | — | — | — | — | Mermaid/KaTeX bezpečný renderer | #18 |
| Generování PDF/DOCX/XLSX/CSV/MD | — | — | M | M | M | M | společný deterministický export, ne účetní PDF kopie | #20 |
| Diktování cs-CZ | — | — | — | M | — | — | Linda Web Speech API; souhlas/policy | #21 |
| TTS / live voice | — | — | — | — | — | — | ověřená capability Engine | #21 |
| Pracovní kontext | Č | Ano | Ano | Ano | Ano | Ano | host adapter, ACL | #13/#24 |
| Výběr firmy/projektu | Č | Č | Ano | Ano | Ano | Ano | host, společná historie se scope | #10/#13 |
| Kontext obrazovky a záznamu | Č | Ano | Ano | Č | Č | Č | Karel focus target, Ema modul | #13 |
| Plovoucí chat | Č | Ano | Ano | — | Ano | — | Connector mountDrawer, pilot | #13 |
| Odborná osobnost a projektové instrukce | Č | Ano | Ano | Ano | Ano | Ano | konfigurace a registry | #10/#24 |
| Explicitní dlouhodobá paměť | Ano | — | Ano | Č | Ano | — | scope, provenance, retence | #10 |
| Ověření Engine klíče | Ano | Ano | Č | Č | Č | Č | zachovat | #25 |
| Kreditní stav a max cost | Č | Ano | Č | Č | Ano | Ano | společný účet a budget, idempotence | #25 |
| Fresh Key projektové propojení | Č | Č | Ano | Ano | Ano | Ano | resolver + scope grants; ne automatický cross-app read | #23 |
| Registr nástrojů a skutečné read | — | Č | Ano | Ano | Ano | Č | Karel tool layer a host API | #24 |
| Schvalování a potvrzený write | — | — | Ano | Č | M | — | Karel actions a receipt, host execute | #25 |
| Fronta práce / stavy jobů | — | — | Ano | Ano | Ano | M | jednotný job status | #25 |
| Audit a evidence zdrojů/nákladů | Č | Č | Ano | Ano | Ano | Ano | common receipt a provenance | #25 |
| Formuláře/interaktivní/editovatelné artefakty | — | — | — | — | — | — | nový typovaný renderer | #29 |
| Rozšířené režimy kvality/capability | Č | Č | Č | Č | Č | Č | Engine discovery | #12 |
| Pilot Karel / Ema / ostatní | — | — | — | — | — | — | skutečné adaptery, migrace historie a ACL | #26/#27/#28 |

Pozn.: sloupce pracovníků jsou inventář funkcí ve zdrojovém kódu, nikoli potvrzení produkčního stavu. Eda přijímá binární data, to nedokládá skutečnou vision odpověď. Linda generuje a analyzuje média mimo chat. Boban grafy mimo chat. Přejmenování/archivace jsou v Bobanovi projektově sdílené, Fresh Chat zachovává individuální scope. Karel omezené URL/GitHub retrieval není obecný web search. Není dovoleno interpretovat stav needs_vision jako přečtení obrázku. #2 bezpečné migrace/CI/deploy jsou podpůrná infrastruktura, ne chatová funkce; #1 epic.

### 0.4.4 – first-party pilot #13/#5
Plovoucí chat na stránkách účtu Fresh Chatu: společný runtime a historie; serverový read-only kontext aktuální stránky (uložená osobnost, profil, počet poznámek, obecná administrace), žádné DOM scraping, žádný cross-app nebo přístup k cizím účtům. Před publikací ověřit CI a následně EXON browser test. Ema adapter zatím nezměněn.
