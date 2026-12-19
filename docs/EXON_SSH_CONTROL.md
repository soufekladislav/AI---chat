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

# Verze kontroléru 2 – opakovatelný bezpečný provozní kanál (code-only pilot)

Původní individuální příkazy `deploy-chat-062615` a `deploy-engine-0828` byly jednorázový pilot. Tento návrh nahrazuje pevně číslem omezené instalace úzce vymezeným, opakovatelným SSH protokolem; žádný všeobecný shell ani vzdálený self-update kontroléru. Zdroj kontroléru je v `scripts/exon-release-control.py` a `scripts/exon-release-control.sh`; je nezávislý na běhu Chatu, Engine i Karla. Nasazení po merge se **nespouští**. Stále rozhoduje provozovatel konkrétním pokynem.

## Jednorázová instalace a přejímka

Použít pouze schválený přesný GitHub commit a SHA-256 obou skriptů, které byly prověřeny CI. V cPanel terminálu ponechat stávající dedikovaný klíč, `authorized_keys`, host key i GitHub Secrets beze změny. Uložit Python kontrolér do `$HOME/.fresh-ops/exon-release-control.py` (0600), zazálohovat dosavadní `$HOME/.fresh-ops/exon-ssh-control.sh` mimo webové kořeny a teprve poté atomicky nahradit jeho obsah novým shell wrapperem (0700). `.fresh-ops` musí mít 0700. Ověřit `bash -n` a `python3 -m py_compile` před výměnou. Serverový skript přijímá přesně níže uvedený protokol; bez nového příkazu nic nepřepíše. Před instalací si provozovatel samostatně odsouhlasí trvalou kompetenci kontroléru pro ověřené vydání dvou konkrétních projektů. **Nezvyšovat oprávnění SSH klíče mimo tento protokol.**

GitHub Actions → **EXON – bezpečné nasazení a návrat**, main: `probe`, případně `check-chat` nebo `check-engine` s verzí, plným SHA publikačního commitu z main a SHA-256 ZIPu. Po úspěchu `check` a schválení skutečného nasazení lze spustit `deploy-chat` / `deploy-engine` se stejnou identitou. `check` i deploy si ověřují dostupnost stávající verze, GitHub ancestry, publikační commit od Actions, úspěšný publikační CI zdrojového commitu, vnější manifest, archive SHA, bezpečné cesty a staging, syntax cílovým venv, porovnání chráněných souborů a volné místo. GitHub API i raw GitHub musí být ze serveru dosažitelné; při nedostupnosti instalace fail-closed. Nedůvěřovat URL z uživatelského vstupu, kontrolér zná jen dva pevné repozitáře.

Pro agentní příkaz na starší větvi `ops/exon-control` nejprve **samostatně** zaktualizovat jen `.github/workflows/exon-control.yml` z prověřeného main bez změny `.github/exon-request.txt`. Pak lze triggerovat požadavek změnou pouze `.github/exon-request.txt`, přesný commit message:

```
probe
check-chat VERSION PUBLICATION_SHA ARCHIVE_SHA
deploy-chat VERSION PUBLICATION_SHA ARCHIVE_SHA
rollback-chat
```

Analogické `*-engine`, a stávající `restart-chat` / `restart-engine`. Znaky mimo gramatiku se odmítnou na obou stranách. Žádné automatické provedení po merge. Repo/ops větev a pracovního GitHub Actions klíče smí používat pouze důvěryhodní správci. Nové schema nebo dependency změny nadále vyžadují zvláštní schválený servisní postup se zálohou DB a kompatibilitou.

## Záloha, ověření, návrat, hranice pilotu

- V2 v code-only režimu nepouští instalační skripty z ZIPu, pip ani databázové migrace; chráněné schéma, historické SQL, requirements a kritické modelové soubory musejí zůstat byte-for-byte identické. Toto není obecný důkaz, že libovolný nový kód je kompatibilní. Zdrojový review a souhlas s code-only releasem jsou stále povinné. Nepoužívat při souběžné ruční instalaci.
- Zálohuje každý měněný soubor (včetně původních práv/hash), před změnou vytvoří nezávislý neveřejný žurnál `pending`. Po restartu ověří HTTPS verzi, Chat ready, CSS/JS/hash skutečných veřejných souborů a přihlašovací HTML. Žurnál `verified_public` není potvrzení placeného AI dotazu. Při chybě automaticky obnoví soubory, restartuje a znovu ověří starý stav. Pokud obnovení selže nebo byl proces násilně ukončen, žurnál `pending` vyžaduje `rollback-*` (nezávisle na dostupnosti aplikace). Zálohy drží mimo webroot. Konflikt dalších ručních změn nebo poškození zálohy zastaví obnovu před zápisem, ne přepíše cizí verzi. V2 neobnovuje zákaznickou DB ani závislosti a **nevytváří DB dump** – jde výhradně o režim bez změn schématu a dependencies. Nepřidává trvalý proces ani cron na EXON.
- Po instalaci nejprve `probe`, `check-chat` pro 0.6.26.16, teprve pak potvrzený `deploy-chat` a kontrola přihlášeného dotazu. Skutečný rollback nejdřív provést na neprodukčním prostředí či v odsouhlaseném krátkém servisním okně. Pokud vše zelené, lze stejné schéma použít pro další code-only Engine release. Nepovažovat za hotovo, dokud není ověřen prod. Při výpadku celého EXON/SSH zůstává cPanel či poskytovatel jediným nezávislým kanálem; GitHub sám nedokáže běžet na nedostupném serveru. Další etapa: oddělený syntetický testovací účet s nastaveným rozpočtem, periodický externí monitoring, zálohová retence a schema/dependency lane.
