# EXON – omezené provozní SSH spojení (pilot)
 
Tento krok **nenasazuje aplikační kód**. Nejprve ověřuje SSH z GitHub Actions do EXONu, a pouze na výslovný pokyn signalizuje restart jedné aplikace. Existující ruční instalace, zálohy i schéma databáze zůstávají beze změny. Neprovádět restart během ruční instalace ani migrace.

## Instalace na EXONu

V cPanel Terminálu ověřte přesné aplikační kořeny, veřejnou SSH adresu a port u poskytovatele, systémové příkazy a důvěryhodný hostitelský SSH klíč (nikoli neověřený ssh-keyscan). V neveřejném adresáři `$HOME/.fresh-ops` (0700) uložte celý `scripts/exon-ssh-control.sh` pod názvem `exon-ssh-control.sh` a s oprávněním 0700. Skript pevně povoluje pouze `probe`, `restart-chat` a `restart-engine`. Vygenerujte samostatný Ed25519 klíč pro GitHub Actions, nikdy nepoužívejte současné SSH klíče účtu ani jeho heslo. Veřejný klíč přidejte do `~/.ssh/authorized_keys` s omezením (nahraďte ABSOLUTNI_CESTA skutečnou cestou):

```
restrict,command="ABSOLUTNI_CESTA/.fresh-ops/exon-ssh-control.sh" ssh-ed25519 VEREJNY_KLIC
```

Zachovejte všechny dosavadní řádky authorized_keys. Soukromý klíč vložte pouze do GitHub Actions Secret, nikdy do commitu, Issue, komentáře, chatu nebo logu. Po ověření lze dočasný soubor klíče odstranit. Pro revokaci odeberte pouze odpovídající řádek a secret.

## GitHub Actions

V repo AI---chat → Settings → Secrets and variables → Actions přidejte repository secrets:

- EXON_SSH_KEY: dedikovaný privátní klíč (celý obsah), doporučeně jednorádkový výstup příkazu `base64 -w0 "$HOME/.fresh-ops/github-exon-pilot"`; stále jde o soukromý klíč, nezveřejňovat. Workflow jej dekóduje a ověří načtení bez výpisu.
- EXON_SSH_TARGET: uživatel@veřejná-ssh-adresa
- EXON_SSH_PORT: skutečný port (výchozí 22).
- EXON_SSH_KNOWN_HOSTS: ověřený řádek known_hosts, pro nestandardní port `[host]:port ssh-ed25519 ...`.

Workflow EXON – kontrola a restart spouštějte ručně na main nebo požadavkem na větvi ops/exon-control: pouze změna .github/exon-request.txt a přesný commit message probe / restart-chat / restart-engine. Větev vychází z ověřeného main; provozní požadavky se neslučují. Přístup k zápisu větve a workflow mají mít pouze důvěryhodní správci. Žádné automatické provedení po aktualizaci main; žádný checkout ani třetí action.

Nejdřív `probe` včetně dostupnosti obou health endpointů a Chat readiness. Až po potvrzení skončené instalace samostatně vyžádat restart jednotlivé aplikace. Úspěšný health po restart signálu není automaticky důkazem změny workerů; workflow to rozlišuje. Podporovaný mechanismus LiteSpeed je touch tmp/restart.txt v kořeni právě jedné aplikace. Neprovádět killall / restart celého LiteSpeed.

Stav pilotu: funkční SSH a restart musí potvrdit skutečné GitHub workflow na EXONu. Plnohodnotné nasazení s konkrétním SHA, zálohou, ověřeným balíčkem a servisním oknem je další krok, nikoliv součást tohoto pilotu.

Provozní přejímka 18. 12. 2026: GitHub runner přes ověřené SSH spojení získal health AI Engine 0.8.27-cpanel-wsgi a Fresh Chat 0.6.26.14. Chat /ready vrátil HTTP 503; proto se celý probe označil za neúspěšný. SSH samo je funkční, připravenost Chatu a skutečný restart zůstávají k ověření. První pokus po opravě klíče vypršel, druhý se připojil. [Záznam workflow](https://github.com/soufekladislav/AI---chat/actions/runs/50390349244).

Při prvním vzdáleném restartu Chatu CageFS zablokoval process substitution (/dev/fd/62), takže se touch restart.txt neprovedl. Skript nyní používá pipe, detekce workerů je nezávazná a přístupnost health a připravenost ready vyhodnocuje odděleně. Nahradit pouze serverový forced-command skript ověřenou verzí, cestu/klíče neměnit. Testy: izolovaný probe, oba restarty, nepovolený příkaz, /ready 503 po odeslání signálu restartu.
