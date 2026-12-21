#!/usr/bin/env bash
# Suite 12, tâche 94 : CADM entier par Docker, en une commande (fiche : INSTALLATION_DOCKER.md).
#
#   ./cadm-docker.sh              prépare .env si besoin, construit et démarre tout, attend que le site réponde
#   ./cadm-docker.sh etat         ce qui tourne, et où en sont les modèles d'IA
#   ./cadm-docker.sh journaux     derniers messages de tous les services (Ctrl+C pour sortir)
#   ./cadm-docker.sh arreter      arrête tout (les données restent dans les volumes Docker)
#
# Au premier lancement : crée .env à partir de .env.example, y met une clé des jetons et un mot de passe de base tirés
# au hasard, et demande le mot de passe de l'administrateur et celui des comptes fictifs. Carte NVIDIA vue par Docker :
# Ollama tourne dessus (docker-compose.gpu.yml), sinon sur le processeur.
set -euo pipefail
cd "$(dirname "$0")"

FICHIERS=(-f docker-compose.yml)

dire() { printf '%s\n' "$*"; }
arret() { dire "Arrêt : $*" >&2; exit 1; }

valeur() {  # valeur d'une ligne CLE=… de .env (dernière occurrence)
  grep -E "^$1=" .env | tail -n 1 | cut -d= -f2- || true
}

remplacer() {  # remplace (ou ajoute) la ligne CLE=… de .env, sans passer la valeur à sed
  local cle="$1" val="$2" tmp
  tmp="$(mktemp)"
  awk -v cle="$cle" -v val="$val" 'BEGIN{fait=0} index($0, cle "=")==1 {print cle "=" val; fait=1; next} {print}
    END{if(!fait) print cle "=" val}' .env > "$tmp"
  cat "$tmp" > .env && rm -f "$tmp"
}

hasard() {  # n octets au hasard, en hexadécimal
  if command -v openssl >/dev/null 2>&1; then openssl rand -hex "$1"
  else head -c "$1" /dev/urandom | od -An -tx1 | tr -d ' \n'; fi
}

demander_mot_de_passe() {  # $1 : clé dans .env, $2 : à quoi il sert
  local cle="$1" sert="$2" mdp mdp2 actuel
  actuel="$(valeur "$cle")"
  if [ -n "$actuel" ] && [[ "$actuel" != *changer-moi* ]]; then return 0; fi
  [ -t 0 ] || arret "$cle est encore la valeur d'exemple dans .env : mettez un mot de passe d'au moins 10 caractères."
  while true; do
    read -r -s -p "Mot de passe $sert (10 caractères au moins) : " mdp; echo
    read -r -s -p "Encore une fois : " mdp2; echo
    if [ "${#mdp}" -lt 10 ]; then dire "Trop court."; continue; fi
    if [ "$mdp" != "$mdp2" ]; then dire "Les deux ne sont pas pareils."; continue; fi
    if [[ "$mdp" == *[[:space:]]* || "$mdp" == *\"* || "$mdp" == *\'* || "$mdp" == *\$* || "$mdp" == *\\* ]]; then
      dire "Sans espace, guillemet, \$ ni \\, s'il vous plaît."; continue
    fi
    break
  done
  remplacer "$cle" "$mdp"
}

preparer_env() {
  if [ ! -f .env ]; then
    cp .env.example .env
    chmod 600 .env
    dire "Fichier .env créé à partir de .env.example."
  fi
  if [[ "$(valeur SECRET_KEY)" == remplacer* || -z "$(valeur SECRET_KEY)" ]]; then
    remplacer SECRET_KEY "$(hasard 32)"
  fi
  if [[ "$(valeur POSTGRES_PASSWORD)" == *changer-moi* || -z "$(valeur POSTGRES_PASSWORD)" ]]; then
    remplacer POSTGRES_PASSWORD "$(hasard 16)"
  fi
  demander_mot_de_passe SEED_ADMIN_PASSWORD "de l'administrateur ($(valeur SEED_ADMIN_EMAIL))"
  demander_mot_de_passe DONNEES_MOT_DE_PASSE "commun des comptes fictifs (wali, P/APC, directeurs…)"
}

verifier_docker() {
  command -v docker >/dev/null 2>&1 || arret "Docker n'est pas installé (voir INSTALLATION_DOCKER.md, étape 1)."
  docker info >/dev/null 2>&1 || arret "Docker ne répond pas : démarrez Docker (ou ajoutez-vous au groupe docker)."
  docker compose version >/dev/null 2>&1 || arret "Il manque « docker compose » (Docker Compose v2)."
}

choisir_carte() {
  if [[ "$(valeur COMPOSE_PROFILES)" != *ia* ]]; then return 0; fi
  local choix; choix="$(valeur COMPOSE_FILE)"
  if [ -n "$choix" ]; then   # choix fait à la main dans .env : on le garde tel quel
    FICHIERS=()
    IFS=':;' read -r -a morceaux <<< "$choix"
    for f in "${morceaux[@]}"; do FICHIERS+=(-f "$f"); done
    return 0
  fi
  # Essai réel : un petit conteneur qui demande la carte (échoue si Docker ne sait pas la donner).
  if docker run --rm --gpus all redis:7-alpine true >/dev/null 2>&1; then
    FICHIERS+=(-f docker-compose.gpu.yml)
    dire "Carte NVIDIA vue par Docker : l'IA tournera dessus."
  elif command -v nvidia-smi >/dev/null 2>&1; then
    dire "Carte NVIDIA présente, mais Docker ne la voit pas : installez le « NVIDIA Container Toolkit » (fiche, étape 1)."
    dire "En attendant, l'IA tourne sur le processeur (lent avec les gros modèles)."
  else
    dire "Pas de carte NVIDIA : l'IA tourne sur le processeur (prévoir des modèles légers, voir .env)."
  fi
}

attendre_site() {
  local port; port="$(valeur CADM_PORT)"; port="${port:-8090}"
  for _ in $(seq 1 60); do
    if curl -fsS "http://127.0.0.1:${port}/api/health" >/dev/null 2>&1; then
      dire ""
      dire "CADM tourne : http://localhost:${port}  (depuis un autre poste : http://ADRESSE-DE-CETTE-MACHINE:${port})"
      dire "Administrateur : $(valeur SEED_ADMIN_EMAIL). Comptes fictifs : comptes/comptes_serveur.csv."
      [ -f comptes/etat_donnees.txt ] && dire "Données : $(cat comptes/etat_donnees.txt)"
      return 0
    fi
    sleep 5
  done
  dire "Le site ne répond pas encore. Regardez : ./cadm-docker.sh journaux"
  return 1
}

etat_ia() {
  [[ "$(valeur COMPOSE_PROFILES)" == *ia* ]] || { dire "IA éteinte (COMPOSE_PROFILES vide dans .env)."; return 0; }
  local echecs depuis=(--tail 3)   # « etat » : derniers messages ; « demarrer » : ceux de ce lancement seulement
  [ -n "${DEBUT:-}" ] && depuis=(--since "$DEBUT")
  echecs="$(docker compose "${FICHIERS[@]}" logs --no-log-prefix "${depuis[@]}" modele-textes modeles ia-textes \
    dictee-modeles 2>/dev/null | grep -E "ÉCHEC|non téléchargé" | sort -u || true)"
  if [ -n "$echecs" ]; then
    dire ""
    dire "À reprendre (relancer ./cadm-docker.sh quand Internet marche) :"
    dire "$echecs"
  fi
  dire ""
  dire "IA : les modèles se téléchargent en arrière-plan au premier démarrage (long : ~15 Go avec ceux du serveur)."
  dire "Suivre : docker compose logs -f modeles     Modèles déjà là : docker compose exec ollama ollama list"
}

case "${1:-demarrer}" in
  demarrer)
    verifier_docker
    preparer_env
    choisir_carte
    mkdir -p comptes sauvegardes
    DEBUT="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    # --wait attendrait aussi la fin des téléchargements de modèles : on lance, puis on attend le site seulement.
    if ! docker compose "${FICHIERS[@]}" up -d --build; then
      dire ""
      dire "Un service n'a pas fini (souvent : téléchargement d'un modèle sans Internet). Le site peut marcher quand même."
      dire "Relancer ./cadm-docker.sh une fois le réseau revenu reprend les téléchargements."
    fi
    attendre_site
    etat_ia
    ;;
  etat)
    choisir_carte >/dev/null
    docker compose "${FICHIERS[@]}" ps -a
    [[ "$(valeur COMPOSE_PROFILES)" == *ia* ]] && docker compose "${FICHIERS[@]}" exec -T ollama ollama list || true
    etat_ia
    ;;
  journaux)
    docker compose logs -f --tail 50
    ;;
  arreter)
    docker compose "${FICHIERS[@]}" --profile '*' stop
    ;;
  *)
    sed -n '2,10p' "$0"; exit 2
    ;;
esac
