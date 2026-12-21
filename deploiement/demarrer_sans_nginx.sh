#!/usr/bin/env bash
# Suite 10, tâche 82 : lancer CADM sur le serveur partagé de la faculté SANS nginx ni sudo (démonstration).
# - API (uvicorn) sur 127.0.0.1:${API_PORT}, jamais ouverte sur le réseau ;
# - écran (site compilé servi par « vite preview ») sur ${FRONT_HOST}:${FRONT_PORT} (127.0.0.1 par défaut : seul Caddy le sert
#   en HTTPS vers l'extérieur ; FRONT_HOST=0.0.0.0 pour l'ouvrir sur le réseau sans HTTPS), qui transmet /api à l'API.
# Ports par défaut choisis pour ne pas gêner l'équipe 01 (5173, 8080, 8000) : 8090 et 8091.
# Prérequis : backend/.venv installé, backend/.env rempli (voir DEPLOIEMENT.md), base créée et données chargées.
# Usage : deploiement/demarrer_sans_nginx.sh            (lance les deux en arrière-plan, journaux dans ~/cadm-logs)
#         deploiement/demarrer_sans_nginx.sh arreter    (arrête ce que ce script a lancé, rien d'autre)
set -euo pipefail

FRONT_PORT="${FRONT_PORT:-8090}"
API_PORT="${API_PORT:-8091}"
DEPOT="$(cd "$(dirname "$0")/.." && pwd)"
JOURNAUX="${HOME}/cadm-logs"
mkdir -p "$JOURNAUX"

if [ "${1:-}" = "arreter" ]; then
  for f in "$JOURNAUX/api.pid" "$JOURNAUX/ecran.pid"; do
    if [ -f "$f" ]; then kill "$(cat "$f")" 2>/dev/null || true; rm -f "$f"; fi
  done
  echo "CADM arrêté."
  exit 0
fi

port_pris() {
  if command -v ss >/dev/null 2>&1; then ss -tln | awk '{print $4}' | grep -Eq "[:.]$1\$"; else
    (echo > "/dev/tcp/127.0.0.1/$1") >/dev/null 2>&1; fi
}
for p in "$FRONT_PORT" "$API_PORT"; do
  if port_pris "$p"; then echo "Le port $p est déjà pris (ss -tlnp). Choisissez-en un autre : FRONT_PORT=… API_PORT=…"; exit 1; fi
done

# setsid : API et site détachés de la connexion ssh (npx arrêtait le site à la fermeture d'un « ssh -t »).
cd "$DEPOT/backend"
setsid nohup .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port "$API_PORT" --workers 2 \
  --proxy-headers --forwarded-allow-ips 127.0.0.1 > "$JOURNAUX/api.log" 2>&1 < /dev/null &
echo $! > "$JOURNAUX/api.pid"

cd "$DEPOT/frontend"
npm run build > "$JOURNAUX/build.log" 2>&1
API_PROXY_TARGET="http://127.0.0.1:${API_PORT}" setsid nohup npx vite preview --host "${FRONT_HOST:-127.0.0.1}" --port "$FRONT_PORT" --strictPort \
  > "$JOURNAUX/ecran.log" 2>&1 < /dev/null &
echo $! > "$JOURNAUX/ecran.pid"

sleep 4
if curl -fsS "http://127.0.0.1:${FRONT_PORT}/api/health" >/dev/null; then
  echo "CADM tourne : http://ADRESSE_SERVEUR:${FRONT_PORT} (API locale sur ${API_PORT}). Journaux : $JOURNAUX"
else
  echo "Problème au démarrage : voir $JOURNAUX/api.log et $JOURNAUX/ecran.log"; exit 1
fi
