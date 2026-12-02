# Fresh Chat – realizační backlog
Stav 2.12.2026: 0.4.1 (PR #30) nasazena na EXON po ruční migraci dle potvrzení uživatele. [CI main](https://github.com/soufekladislav/AI---chat/actions/runs/46787874886) úspěšná, 15 testů včetně MariaDB. Funkční přejímka jednotlivých scénářů pokračuje. Aktuální standard [Connectivity v1](fresh-chat-connectivity-v1.md) a [Host Adapter v1](fresh-chat-host-adapter.md).

## Stav 27 Issues – podklad pro GitHub Project 17
Stavové štítky jsou nastaveny v repozitáři; status přímo na projektové nástěnce nebylo možné upravit dostupným konektorem. Pokud nástěnka nemá Testing, použít In progress. Čísla jsou odkazy na repozitářové Issues.

| Stav | Issues | Počet |
|---|---|---:|
| Done | [#3](https://github.com/soufekladislav/AI---chat/issues/3) | 1 |
| In progress | [#1](https://github.com/soufekladislav/AI---chat/issues/1), [#2](https://github.com/soufekladislav/AI---chat/issues/2), [#4](https://github.com/soufekladislav/AI---chat/issues/4), [#10](https://github.com/soufekladislav/AI---chat/issues/10), [#13](https://github.com/soufekladislav/AI---chat/issues/13), [#23](https://github.com/soufekladislav/AI---chat/issues/23) | 6 |
| Testing | [#5](https://github.com/soufekladislav/AI---chat/issues/5) | 1 |
| Todo | [#6](https://github.com/soufekladislav/AI---chat/issues/6), [#7](https://github.com/soufekladislav/AI---chat/issues/7), [#8](https://github.com/soufekladislav/AI---chat/issues/8), [#9](https://github.com/soufekladislav/AI---chat/issues/9), [#11](https://github.com/soufekladislav/AI---chat/issues/11), [#12](https://github.com/soufekladislav/AI---chat/issues/12), [#16](https://github.com/soufekladislav/AI---chat/issues/16), [#17](https://github.com/soufekladislav/AI---chat/issues/17), [#18](https://github.com/soufekladislav/AI---chat/issues/18), [#19](https://github.com/soufekladislav/AI---chat/issues/19), [#20](https://github.com/soufekladislav/AI---chat/issues/20), [#21](https://github.com/soufekladislav/AI---chat/issues/21), [#22](https://github.com/soufekladislav/AI---chat/issues/22), [#24](https://github.com/soufekladislav/AI---chat/issues/24), [#25](https://github.com/soufekladislav/AI---chat/issues/25), [#26](https://github.com/soufekladislav/AI---chat/issues/26), [#27](https://github.com/soufekladislav/AI---chat/issues/27), [#28](https://github.com/soufekladislav/AI---chat/issues/28), [#29](https://github.com/soufekladislav/AI---chat/issues/29) | 19 |

#3 uzavřen jako technický základ UI (nový vzhled na produkci); zbývající provozní akceptace explicitně v #5, matematika #18. #2/#4/#5/#10/#13/#23 mají dílčí checklisty. #25 a #27 jsou Todo s doplněnými závislostmi a kritérii. Žádné jiné issue neuzavřeno.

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
