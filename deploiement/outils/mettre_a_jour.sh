#!/usr/bin/env bash
# CADM : met le code à jour depuis GitHub (branche déjà installée), puis relance tout.
# Ne fait rien s'il n'y a pas de nouveau commit (silencieux : prévu pour tourner toutes les 10 minutes).
# Usage : bash ~/cadm-outils/mettre_a_jour.sh            (seulement s'il y a du nouveau)
#         bash ~/cadm-outils/mettre_a_jour.sh --forcer   (relance même sans nouveau commit)
set -euo pipefail
export PATH="$HOME/pg/bin:$HOME/bin:$PATH"
cd "$HOME/cadm"
BRANCHE="$(git rev-parse --abbrev-ref HEAD)"
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  echo "$(date '+%F %T') Des fichiers du code ont été modifiés sur la station : mise à jour annulée (voir git status)."
  exit 1
fi
git fetch -q origin "$BRANCHE"
# Dernier commit dont les bibliothèques sont installées : si pip ou npm échoue, le passage suivant recommence.
MARQUE="$HOME/cadm-logs/version_installee"
mkdir -p "$HOME/cadm-logs"
[ -s "$MARQUE" ] || git rev-parse HEAD > "$MARQUE"
AVANT="$(cat "$MARQUE")"
APRES="$(git rev-parse "origin/$BRANCHE")"
if [ "$AVANT" = "$APRES" ] && [ "${1:-}" != "--forcer" ]; then exit 0; fi
echo "$(date '+%F %T') Mise à jour de $BRANCHE : ${AVANT:0:7} -> ${APRES:0:7}"
git merge -q --ff-only "origin/$BRANCHE"
a_change() { ! git diff --quiet "$AVANT" "$APRES" -- "$@"; }

if a_change backend/requirements.txt backend/requirements-dictee.txt backend/requirements-dictee-gpu.txt; then
  backend/.venv/bin/pip install -q -r backend/requirements.txt
  if backend/.venv/bin/python -c "import faster_whisper" 2>/dev/null; then
    backend/.venv/bin/pip install -q -r backend/requirements-dictee.txt -r backend/requirements-dictee-gpu.txt
  fi
fi
if a_change ai-service/requirements.txt ai-service/requirements-vision.txt; then
  ai-service/.venv/bin/pip install -q -r ai-service/requirements.txt -r ai-service/requirements-vision.txt
fi
if a_change frontend/package.json frontend/package-lock.json; then
  (cd frontend && npm ci --silent)
fi
if a_change ai-service/corpus; then
  (cd ai-service && set -a && . ./.env && set +a && .venv/bin/python -m scripts.ingest)
fi
echo "$APRES" > "$MARQUE"
if ! bash "$HOME/cadm-outils/relancer_tout.sh"; then
  echo "$(date '+%F %T') Code à jour, mais CADM n'a PAS redémarré : voir ~/cadm-logs (build.log, api.log, ecran.log)."
  exit 1
fi
echo "$(date '+%F %T') Mise à jour terminée."
