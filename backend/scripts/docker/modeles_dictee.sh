#!/bin/sh
# Suite 12, tâche 94 (Docker) : télécharge une fois les modèles de dictée listés dans DICTEE_MODELES (ex. « small » ou
# « small turbo ») dans le volume /app/modeles. Modèle déjà là : rien. Échec (pas d'Internet, image sans dictée) :
# message et sortie normale, car la dictée est simplement éteinte sans modèle et le reste de CADM doit démarrer.
set -u
cd /app
if [ -z "${DICTEE_MODELES:-}" ]; then
  echo "DICTEE_MODELES vide : aucun modèle de dictée à télécharger."
  exit 0
fi
if ! python -c "import faster_whisper" 2>/dev/null; then
  echo "Image construite sans la dictée (CADM_DICTEE=false) : dictée éteinte."
  exit 0
fi
for t in $DICTEE_MODELES; do
  nom="$t"
  [ "$t" = "turbo" ] && nom="large-v3-turbo"
  if [ -f "modeles/whisper-$nom/model.bin" ]; then
    echo "Modèle de dictée $nom déjà présent."
    continue
  fi
  python scripts/telecharger_modele_dictee.py "$t" || echo "Modèle de dictée $t non téléchargé : dictée éteinte pour lui."
done
exit 0
