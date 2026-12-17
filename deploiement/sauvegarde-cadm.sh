#!/bin/sh
# Suite 8, tâche 58 : sauvegarde quotidienne du serveur de la faculté (base et fichiers déposés).
# Lancée par cron sous l'utilisateur cadm (docs-projet/INSTALLATION_SERVEUR_FAC.md, § 8) :
#   30 2 * * * /opt/cadm/deploiement/sauvegarde-cadm.sh >> /var/log/cadm/sauvegarde.log 2>&1
# L'adresse de la base est lue dans backend/.env et passe par l'environnement, jamais par la ligne de commande.
set -eu
cd /opt/cadm/backend
DATABASE_URL="$(grep '^DATABASE_URL=' .env | cut -d= -f2-)"
export DATABASE_URL
.venv/bin/python scripts/sauvegarde.py sauvegarder --fichiers /var/lib/cadm/uploads --dossier /var/backups/cadm
# Sauvegardes de plus de 30 jours supprimées (dossiers cadm-AAAAMMJJ-HHMMSS seulement).
find /var/backups/cadm -maxdepth 1 -type d -name 'cadm-*' -mtime +30 -exec rm -rf {} +
