# Společný proces Fresh Chat / Fresh Advisor – P0
Rozhodnutí 6. 12. 2026: Jeden proces naplnění potřeby zákazníka. Advisor se liší autorizovanými daty webu a konfigurací, nikoli inteligencí. Osobnost je styl, scénáře jsou obchodní nebo odborný přístup, zdrojový adaptér řeší fakta a oprávnění. Žádné scénáře podle každého SKU či sportu.
## Společné fáze
1. Pochop aktuální cíl a platný kontext; změna zadání má přednost.
2. Rozhodni, zda položit jednu potřebnou otázku, přímo poradit nebo vyhledat.
3. Připrav plán dotazu: záměr, příjemci, preference, rozpočet, parametry, odmítnuté návrhy a dostupné zdroje. Neodhaduj neznámé údaje.
4. Vyhledej a vyhodnoť relevanci. Advisor: web/katalog první, poté povolené externí zdroje. Chat: autorizovaná data, potom preferované a veřejné zdroje. Oprávnění a izolace se nikdy nemění.
5. Sestav konkrétní výsledek z ověřených dat, odkazy/karty, případně přiznej nedostupnost. U nákupu nepřesměrovávej uživatele na obecnou vyhledávací frázi, pokud můžeš vyhledat sám.
6. Reakce uživatele aktualizuje pracovní kontext; nepřidávat do dlouhodobé paměti automaticky.
## Akceptační případy (anonymizované)
A: „Vyrazil bych na hory.“ → nejprve rozlišit cíl, ne náhodně doporučit dva barevné varianty vaku na lyže. „Pro dvě děti, dva dospělé a rodiče kolem 70 let.“ → zachovat skupiny příjemců; žádné nepodložené zdravotní doporučení. „Spíše dárky než radu na cesty.“ → nákupní záměr má přednost, neopakovat plánování trasy. Nabídnout relevantní skutečné produkty s fotografií, cenou a odkazem; pokud chybí zásadní údaj, zeptat se na rozpočet/věk. Neplnit poměr 50:50 nerelevantními články.
B: „Dárky na hory“ → „pro rodiče kolem 70 let, zdraví a motivace k pohybu“ → „konkrétně, nemám čas běhat po obchodech“. Zachovat příjemce a cíl. Pokud je povolené vyhledávání, dodat konkrétní ověřené možnosti s odkazy a cenami. Pokud ne, výslovně přiznat omezení; nevydávat orientační cenu a vyhledávací frázi za ověřenou nabídku.
C: Stejný požadavek ve dvou klientech → stejný postup, odlišná dostupná data. Nerelevantní, chybějící či nepovolený zdroj se nesmí vydávat za ověřený.
## Implementace a hranice
0.5.11: společný modul chat_dialogue.py, pravidla používaná oběma backendovými cestami, stejný selektor formátu scénářů (aktuální zpráva před staršími zprávami uživatele); centrální volitelné FRESH_CHAT_SCENARIOS. Žádná další AI volání, migrace, změny WordPress nastavení nebo oprávnění. Toto je sjednocení instrukcí, nikoli hotový automatický plánovač ani důkaz správnosti modelových odpovědí.
Další P0: strukturovaný pracovní kontext a plán vyhledávání jako jednotný kontrakt; návrh autorizovaného WP retrieval handoff a obecného web konektoru (#22); evidence-backed výstupy (#11, #49); měření latence, kreditů, relevance a akceptace výše na skutečných datech. Volitelný plánovací krok pouze pokud nutný, žádné skryté další placené pokusy, žádná automatická změna údajů nebo objednávka. Fresh Search (katalog preferovaných českých zdrojů a obchodní produkt) až po ověření společného procesu.

## Vstup do poradce v obsahu webu (Advisor 0.2.7)
`[fresh_advisor_button]` nebo `[fresh_advisor_button label="Najít cestu"]` otevírá stejný autorizovaný panel a historii jako plovoucí launcher. V adminu samostatné pole HTML tlačítko v obsahu (shortcode); lze vložit stylovaný span a obrázek z vlastního webu, ne vlastní button, formulář, skript nebo odkaz. Více umístění funguje bez dalších iframe. Kliknutí samo neposílá dotaz ani nespotřebovává AI kredity. Neaktivní/nepřipojený poradce shortcode nevykreslí. Stávající launcher beze změny. Testy: WordPress rendering/sanitizace, JS otevření více spouštěčů, focus a ARIA, živý Elementor čeká na ověření.
