#!/bin/bash
# Install outside web root, owned by the account, mode 0700.
# Use only as a forced command for the dedicated GitHub public key.
set -euo pipefail
umask 077
export PATH=/usr/local/bin:/usr/bin:/bin
unset BASH_ENV ENV CDPATH PYTHONPATH PYTHONHOME
case "${SSH_ORIGINAL_COMMAND:-}" in
  probe|restart-chat|restart-engine) operation="$SSH_ORIGINAL_COMMAND" ;;
  *) printf 'Nepovolený příkaz.\n' >&2; exit 64 ;;
esac
chat="$HOME/chat.freshcrackers.cz"
engine="$HOME/aiengine.freshcrackers.cz"
ops="$HOME/.fresh-ops"
[[ -d "$ops" ]] || { echo "Chybí provozní adresář."; exit 1; }
exec 9>"$ops/control.lock"
flock -n 9 || { echo "Jiná provozní akce právě běží."; exit 1; }

health() {
  local url="$1" service="$2"
  curl --proto '=https' --max-time 10 -fsS "$url" |
    python3 -c 'import json,re,sys
d=json.load(sys.stdin)
v=d.get("version")
if d.get("ok") is not True or d.get("service") != sys.argv[1] or not isinstance(v,str) or not re.fullmatch(r"[a-zA-Z0-9._-]{1,80}",v):
    sys.exit("Health: neplatná odpověď")
print(sys.argv[1]+": "+v+" – dostupný")' "$service"
}
ready_chat() {
  curl --proto '=https' --max-time 10 -fsS https://chat.freshcrackers.cz/ready |
    python3 -c 'import json,sys; d=json.load(sys.stdin); sys.exit(0 if d.get("ok") is True else 1)'
}
workers() {
  local root="$1" pid cwd
  root="$(realpath -e -- "$root")"
  while IFS= read -r pid; do
    cwd="$(readlink -f "/proc/$pid/cwd" 2>/dev/null || true)"
    if [[ "$cwd" == "$root" ]]; then printf '%s\n' "$pid"; fi
  done < <(pgrep -u "$(id -u)" -x lswsgi || true)
}
restart_one() {
  local root="$1" url="$2" service="$3" before after i
  [[ -d "$root" && -f "$root/.htaccess" ]] || { echo "Neplatný kořen aplikace."; return 1; }
  before="$(workers "$root")"
  mkdir -p -- "$root/tmp"
  touch -- "$root/tmp/restart.txt"
  echo "Signál restartu předán: $service"
  # LiteSpeed/Passenger reload is not necessarily immediate. Do not kill processes.
  for i in 1 2 3 4 5 6; do
    sleep 3
    if health "$url" "$service" && { [[ "$service" != fresh-ai-chat ]] || ready_chat; }; then
      after="$(workers "$root")"
      if [[ -n "$before" && -n "$after" && "$before" != "$after" ]]; then
        echo "Změna sady Python workerů pozorována; aplikace dostupná."
      else
        echo "Aplikace dostupná; výměnu Python workerů se nepodařilo nezávisle potvrdit."
      fi
      return 0
    fi
  done
  echo "Po signálu restartu nebyla ověřena dostupnost." >&2
  return 1
}
case "$operation" in
  probe)
    [[ -d "$chat" && -d "$engine" && -f "$chat/.htaccess" && -f "$engine/.htaccess" ]]
    echo "Omezené SSH spojení ověřeno."
    health https://aiengine.freshcrackers.cz/v1/health fresh-ai-engine
    health https://chat.freshcrackers.cz/health fresh-ai-chat
    ready_chat
    ;;
  restart-chat)
    restart_one "$chat" https://chat.freshcrackers.cz/health fresh-ai-chat
    ;;
  restart-engine)
    restart_one "$engine" https://aiengine.freshcrackers.cz/v1/health fresh-ai-engine
    ;;
esac
