# Fresh Chat – realizační backlog
Stav 2.12.2026: 0.4.1 na produkci EXON dle potvrzení uživatele. 0.4.2 [PR #31](https://github.com/soufekladislav/AI---chat/pull/31) sloučený; [CI main](https://github.com/soufekladislav/AI---chat/actions/runs/46795997132) úspěšná (22 testů a publikace assets). Produkční nasazení 0.4.2 zatím nepotvrzeno. Před nasazením aplikovat upgrade-0.4.2.sql, instalovat requirements. [Connectivity v1](fresh-chat-connectivity-v1.md), [Host Adapter v1](fresh-chat-host-adapter.md), [kompletní matice](fresh-chat-feature-matrix.md), [reuse audit](fresh-chat-reuse-audit.md).

## Stav 27 Issues – podklad pro GitHub Project 17
Stavové štítky ověřeny v repozitáři. Skutečné pole Status na projektové nástěnce zůstává nezměněné dostupným konektorem; [synchronizace autorizovaným GitHub CLI](github-project-17-sync.md) mění skutečné pole Status a ověřuje výsledek. Ready znamená připravené technické podklady, In progress znamená již rozpracovanou implementaci; neuzavírat pouze po merge. In review odpovídá štítku status: testing.

| Stav | Issues | Počet |
|---|---|---:|
| Done | [#3](https://github.com/soufekladislav/AI---chat/issues/3) | 1 |
| In progress | [#1](https://github.com/soufekladislav/AI---chat/issues/1), [#2](https://github.com/soufekladislav/AI---chat/issues/2), [#4](https://github.com/soufekladislav/AI---chat/issues/4), [#9](https://github.com/soufekladislav/AI---chat/issues/9), [#10](https://github.com/soufekladislav/AI---chat/issues/10), [#11](https://github.com/soufekladislav/AI---chat/issues/11), [#13](https://github.com/soufekladislav/AI---chat/issues/13), [#16](https://github.com/soufekladislav/AI---chat/issues/16), [#23](https://github.com/soufekladislav/AI---chat/issues/23) | 9 |
| In review | [#5](https://github.com/soufekladislav/AI---chat/issues/5) | 1 |
| Ready | [#7](https://github.com/soufekladislav/AI---chat/issues/7), [#17](https://github.com/soufekladislav/AI---chat/issues/17), [#18](https://github.com/soufekladislav/AI---chat/issues/18), [#19](https://github.com/soufekladislav/AI---chat/issues/19), [#21](https://github.com/soufekladislav/AI---chat/issues/21), [#22](https://github.com/soufekladislav/AI---chat/issues/22) | 6 |
| Backlog | [#6](https://github.com/soufekladislav/AI---chat/issues/6), [#8](https://github.com/soufekladislav/AI---chat/issues/8), [#12](https://github.com/soufekladislav/AI---chat/issues/12), [#20](https://github.com/soufekladislav/AI---chat/issues/20), [#24](https://github.com/soufekladislav/AI---chat/issues/24), [#25](https://github.com/soufekladislav/AI---chat/issues/25), [#26](https://github.com/soufekladislav/AI---chat/issues/26), [#27](https://github.com/soufekladislav/AI---chat/issues/27), [#28](https://github.com/soufekladislav/AI---chat/issues/28), [#29](https://github.com/soufekladislav/AI---chat/issues/29) | 10 |

#3 technický základ UI dokončen; #5 provozní akceptace. PR #31 řeší dílčí části #4/#5/#9/#11/#16: upload, Ctrl+V, drag/drop, privátní přílohy, PDF/TXT/CSV/JSON/MD extrakce, historie/archiv/rename/hledání názvu, časy a bezpečné odkazy. Limity a zbývající části v matici. #17 vision není hotová: Engine stále vrací 501 pro customer connector image.understand. Žádné jiné issue neuzavřeno.

## Převzetí schopností Emy
| Oblast | Hotovo v centrálním Chatu | Zbývá |
|---|---|---|
| Uložení zprávy a ochrana duplicit | DB claim, request ID, pending/completed/unknown, testy | #4 obnovení stavu UI; #25 Engine end-to-end idempotence |
| Koncept a společná historie | sessionStorage podle scope/vlákna, centralizované API | #5/#13 skutečný přechod full page/drawer, reload, kontext; #27 migrace historie |
| Kontext a osobnost | host context envelope, snapshot, konfigurace role | #13/#27 Ema adapter: skutečné projekty/úkoly, aktuální modul, organizace/projekt, ACL |
| Plovoucí chat | mountDrawer, mount, autorizace a scoped relace | #13/#27 pilot v hostech, automatická obnova relace a browser test |
| Engine a kredity | health/ověření klíče, bez generování | #25 stav kreditů a účtu, rozlišení 401/402/timeout, limit ceny, app/tenant billing |
| Meziaplikace a akce | příprava izolace identity a revize | #23 Fresh Key, #24 registry, #25 approval/write; nové schopnosti, ne existující AI chat Emy |
| Databáze | aditivní migrace 0.4.1 provedena na produkci | #2 automatizované verzované migrace |
Stávající Ema chat se nemění, dokud není ověřen pilot; aktuální centrální registr hostů je výchozí prázdný. Přílohy/vision, grafy a dokumenty nebyly součástí původního AI chatu Emy a jsou samostatná roadmapa.

| Fáze | Issues | Výstup |
|---|---|---|
| 0.4 | #2 #3 #4 #5 | základ, nasazení, historie a UX |
| 0.5 | #9 #16 #17 #7 #6 #8 | přílohy a analýza, kontext, streaming a ovládání |
| 0.6 | #11 #18 #19 #20 #10 | typované výstupy, grafy, obrázky, dokumenty, paměť |
| 0.7 | #21 #22 | hlas a web, podle capability |
| 0.8 | #13 #23 #24 #25 | centrální embed, Fresh Key, registry a akce |
| 0.9 | #26 #27 | Karel a Ema, pilot napříč app |
| 1.0 | #28 #29 #12 | rollout, interaktivita, další capability |

Pořadí práce: #9 -> #16/#17; #11 -> #18/#19/#20. #4/#5 ověřit souběžně, #7/#6 závisí na Engine. #13 -> #23/#24 -> #25 -> #26 -> #27 -> #28. Hlas/web nejsou blokátory pilotu, pokud nejsou dostupné, skrýt. Nezavírat issues pouze na základě sloučení PR. Žádné termíny stanoveny bez odhadu a potvrzení.
