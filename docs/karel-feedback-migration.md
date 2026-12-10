# Migrace zpětné vazby do Karla (Fresh Feedback v1)
1. Ověřit a nasadit Karel PR Fresh Feedback, provést explicitní aditivní migraci DB s ověřenou zálohou dle scripts/schema_migration.py. Zálohovat i Chat DB. Nepublikovat tajné hodnoty.
2. V soukromé .env Karla nastavit KAREL_FEEDBACK_KEY_FRESH_CHAT na unikátní náhodný tajný klíč alespoň 32 znaků; ve Fresh Chat .env stejnou hodnotu pod KAREL_FEEDBACK_KEY, a skutečnou HTTPS adresu Karla pod KAREL_FEEDBACK_URL. Restartovat Karla; ověřit autorizované GET a že jiný klíč nefunguje. Nepoužívat Engine klíč. Staging má jinou DB a klíč.
3. Nasadit celou sestavenou a otestovanou verzi Fresh Chatu včetně nového JS. Zpočátku FRESH_FEEDBACK_MODE=legacy. Ověřit časovou zónu historických chat_feedback.created_at; import předpokládá UTC. Poté nastavit freeze a restartovat všechny Chat procesy. Během freeze neodesílat ani neměnit stav v Karla, aby migrační ověření mělo stabilní snímek.
4. Ve správném Passenger virtualenv a pracovním adresáři Fresh Chat spustit:
   - flask --app app account migrate-karel-feedback (pouze počet)
   - flask --app app account migrate-karel-feedback --apply
   Příkaz přenáší všechny řádky v dávkách po 100; každý původní ID, uživatelský ID, současné jméno, přesný text, kategorii, datum, stav a počet ověřuje proti potvrzenému výsledku Karla. Staré e-maily se neposílají; zůstávají v původní DB. Opakování před přepnutím je idempotentní. Chyba zastaví proces; žádná data se nemažou.
5. Ověřit seznam v Karlovi a skutečný počet, teprve poté FRESH_FEEDBACK_MODE=central a restart Chatu. Lokální tabulka je jen historická záloha; nové podněty se potvrzují pouze po potvrzení Karlem. Chat admin zobrazuje stránkovaný seznam pouze svého zdroje, bez editace. Ověřit nový podnět, vyřešení v Karlovi a zobrazení stavu v Chatu.
6. Po přepnutí se nikdy nevracet k legacy zápisům bez předchozího vyrovnání nových záznamů z Karla. Při výpadku použít freeze, obnovit spojení, neztratit text. Zálohy a staré záznamy nemaž automaticky.
