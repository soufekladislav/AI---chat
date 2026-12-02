# Project 17: skutečné pole Status
GitHub connector v ChatGPT nepodporuje Projects v2 mutation. Skript scripts/sync-project-17.py používá GitHub CLI autorizované uživatelem, ne token aplikace ani GITHUB_TOKEN. Vyžaduje Python 3 a aktuální gh CLI. V lokální kopii repozitáře:
```sh
gh auth login
gh auth refresh -h github.com -s project
python scripts/sync-project-17.py
python scripts/sync-project-17.py --apply
```
První běh je dry-run; druhý mění jen Status existujících položek s jednoznačným status štítkem v AI---chat. Kontroluje projekt Fresh Chat, existenci všech položek, možnosti Status, konflikt labelů a stav issue; po zápisu čte board znovu. Nic nezavírá ani nepřidává. Změny jsou postupné, v případě chyby lze opravit a spustit znovu. Není zatím spuštěný na živé nástěnce. Dokud uživatel neposkytne autorizovaný přístup, stav boardu se nezmění.
Mapování: status: done -> Done; status: in progress -> In progress; status: testing -> In review; status: ready -> Ready; status: todo -> Backlog. CLI dokumentace: https://cli.github.com/manual/gh_project_item-edit
