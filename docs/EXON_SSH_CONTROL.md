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

- EXON_SSH_KEY: dedikovaný privátní klíč (celý obsah).
- EXON_SSH_TARGET: uživatel@veřejná-ssh-adresa
- EXON_SSH_PORT: skutečný port (výchozí 22).
- EXON_SSH_KNOWN_HOSTS: ověřený řádek known_hosts, pro nestandardní port `[host]:port ssh-ed25519 ...`.

Workflow EXON – kontrola a restart spouštějte ručně na main nebo požadavkem na větvi ops/exon-control: pouze změna .github/exon-request.txt a přesný commit message probe / restart-chat / restart-engine. Větev vychází z ověřeného main; provozní požadavky se neslučují. Přístup k zápisu větve a workflow mají mít pouze důvěryhodní správci. Žádné automatické provedení po aktualizaci main; žádný checkout ani třetí action.

Nejdřív `probe` včetně dostupnosti obou health endpointů a Chat readiness. Až po potvrzení skončené instalace samostatně vyžádat restart jednotlivé aplikace. Úspěšný health po restart signálu není automaticky důkazem změny workerů; workflow to rozlišuje. Podporovaný mechanismus LiteSpeed je touch tmp/restart.txt v kořeni právě jedné aplikace. Neprovádět killall / restart celého LiteSpeed.

Stav pilotu: funkční SSH a restart musí potvrdit skutečné GitHub workflow na EXONu. Plnohodnotné nasazení s konkrétním SHA, zálohou, ověřeným balíčkem a servisním oknem je další krok, nikoliv součást tohoto pilotu.
