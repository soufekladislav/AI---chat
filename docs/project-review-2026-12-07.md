# Fresh Chat – revize 7.12.2026 (0.6.5)

## Ověřený stav repozitáře
- main: 0.6.5, PR #56 merged, sestavený frontend commit cd063893c504991561fbb1b5450bd214e3fdcef3; CI https://github.com/soufekladislav/AI---chat/actions/runs/47809656423 success.
- Všech 26 PR sloučeno, žádný otevřený. 30 issues, 1 uzavřený. Release manifest/ZIP/SHA256 v download/, Advisor 0.2.10 v download/fresh-advisor/. Engine 0.8.4 PR #7 merged. Nasazení posledních verzí a živé výsledky nejsou nezávisle potvrzené.
- Nový UI (#3) hotovo; historie/archiv/rename/search, PWA, samostatná registrace, Word/Excel/PDF/TXT/CSV/JSON/MD, přílohy/Ctrl+V, drawer, feedback, odhady nákladů a Advisor pilot implementovány v různém rozsahu. Zbývá provozní přejímka a dopracování podmínek jednotlivých issues.
- Změny při revizi: #2 a #42 -> testing; #7 a #8 -> in progress. #4/#9/#16/#22 aktualizované popisy. #3 zůstává uzavřený; ostatní celé issues mají nesplněné podmínky, nezavírat jen podle merge.

## Stav po revizi (skutečné štítky issues)
| Status | Issues | Počet |
|---|---|---:|
| Done | #3 | 1 |
| In review / testing | #2 #5 #9 #16 #37 #42 | 6 |
| In progress | #1 #4 #7 #8 #10 #11 #13 #22 #23 #49 | 10 |
| Ready | #17 #18 #19 #21 | 4 |
| Backlog | #6 #12 #20 #24 #25 #26 #27 #28 #29 | 9 |

Project 17: GitHub konektor nepodporuje mutation Projects v2. Štítky byly ověřeny, skutečné pole Status nebylo změněno. Použít existující [CLI sync](github-project-17-sync.md) s autorizovaným účtem, nejprve dry-run. Bez neověřeného uzavírání nebo přesouvání.

## Nejbližší kroky (doporučené pořadí)
1. P0 stabilizace 0.6.5 + Engine 0.8.4: #22/#49/#37. Ověřit produkční verze, /ready, dotazy Co je Fresh Crackers?, Popiš mi projekt Adrenaline Race, explicitní doménu, následný dotaz, bez azbuky a záměny subjektu, české a doložené zdroje, internet dle konfigurace, latence a náklady. Produkty/články relevantní, skutečný obrázek/cena/link, příklady karbonové MTB a vandr. Engine je jediný externí search; viz AI-engine #4. UI pouze zadání/příloha/odeslat; žádný ruční search přepínač pro uživatele.
2. P0 obrazová analýza #17 + AI-engine #2: interní image.understand není napojen na Chat asset, zákaznický billing stále 501. Ověřit smlouvu capability, autorizovaný dispatch, formát, skutečnou odpověď, návaznost, receipt/účtování, ochranu dat. Pouhé uložení JPG není analýza. Navazuje OCR #16.
3. P0 pracovní kontext #7 + historie #4: společné extraktivní minimum je v PR #51; přidat pracovní stav záměru/rozhodnutí, relevantní starší zprávy a souhrn, sjednotit rozpočet s Engine, ověřit 50+ zpráv, změnu cíle/projektu a reload; cursor, deep link a recovery.
4. Uzavírací akceptace #2/#5/#9/#16/#37/#42 souběžně: updater a rollback, desktop/mobil/PWA a dlouhý chat, přílohy/Word/Excel/PDF, nový tester registrace -> dotaz -> logout/login -> Superadmin, Advisor druhý web a izolace/účtování. Po splnění rozsahu uzavřít jednotlivě. Ověření e-mailu a obnova hesla před veřejným rolloutem.
5. Dokončit #8/#11, #10; editace/regenerace, typované výstupy a projekty/paměť. Streaming #6 závisí na Engine. Grafy #18, soubory #20, generování obrázků #19, hlas #21 až po stabilním jádru/capabilities.
6. Konektivita #13/#23/#24/#25, poté Karel #26, Ema #27 a ostatní #28; nenasazovat kopie Chat backendu. Fresh Key není ACL. Vlastní zdroje a lokální odpovědi v Chatu/hostech, externí modely/nástroje pouze Engine. #12/#29 následně.

## Podmínka hotovo
Implementace + testy + ověřená akceptace rozsahu. Zelená CI je doklad technické kontroly, ne doklad skutečné produkční odpovědi, ceny, přístupu, izolace nebo nákladů. Žádné zásahy do aplikačního kódu ani produkčních konfigurací při této revizi.
