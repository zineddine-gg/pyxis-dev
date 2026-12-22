#!/usr/bin/env bash
# CADM : relance tout, dans l'ordre : base PostgreSQL (5433), service d'IA (8004), API (8091) et site (8090).
# Sert après un redémarrage de la station et après une mise à jour. Ne touche à aucun autre port.
# Usage : bash ~/cadm-outils/relancer_tout.sh
set -uo pipefail
export PATH="$HOME/pg/bin:$HOME/bin:$PATH"
LOGS="$HOME/cadm-logs"
mkdir -p "$LOGS"
date '+%F %T relance de CADM'

# 1. Base de données (seulement si elle est arrêtée)
if ! pg_ctl -D "$HOME/pgdata" status >/dev/null 2>&1; then
  pg_ctl -D "$HOME/pgdata" -o "-p 5433 -k /tmp -c listen_addresses=127.0.0.1" -l "$HOME/pgdata/log.txt" start
  sleep 3
fi

# 2. Service d'IA (8004)
pkill -u "$(id -u)" -f "uvicorn app.main:app --host 127.0.0.1 --port 8004" 2>/dev/null
sleep 2
(
  cd "$HOME/cadm/ai-service" || exit 1
  set -a; . ./.env; set +a
  nohup .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8004 > "$LOGS/ia.log" 2>&1 &
  echo $! > "$LOGS/ia.pid"
)

# 3. API (8091) et site (8090)
cd "$HOME/cadm" || exit 1
bash deploiement/demarrer_sans_nginx.sh arreter
for i in $(seq 1 20); do
  if ! ss -tln | awk '{print $4}' | grep -Eq '[:.](8090|8091)$'; then break; fi
  [ "$i" = 10 ] && fuser -k 8090/tcp 8091/tcp >/dev/null 2>&1
  sleep 1
done
ECHEC=0
bash deploiement/demarrer_sans_nginx.sh || ECHEC=1

# 4. HTTPS (Caddy) et réseau privé des SMS (Headscale) : seulement une fois installés (§ 3 de la fiche).
if [ -x "$HOME/bin/caddy" ] && [ -f "$HOME/caddy/Caddyfile" ] && ! pgrep -u "$(id -u)" -f "bin/caddy run" >/dev/null; then
  "$HOME/bin/caddy" start --config "$HOME/caddy/Caddyfile" >> "$LOGS/caddy.log" 2>&1
fi
if [ -x "$HOME/bin/headscale" ] && [ -f "$HOME/headscale/config.yaml" ] && ! pgrep -u "$(id -u)" -f "bin/headscale serve" >/dev/null; then
  nohup "$HOME/bin/headscale" serve -c "$HOME/headscale/config.yaml" >> "$LOGS/headscale.log" 2>&1 &
fi
exit "$ECHEC"
