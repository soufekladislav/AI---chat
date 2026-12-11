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
