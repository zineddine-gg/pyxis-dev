#!/bin/sh
# Suite 12, tâche 94 : exécuté une seule fois par l'image PostgreSQL, au tout premier démarrage (volume vide).
# Crée la base du service d'IA (AI_DB_NAME, « cadm_ai » par défaut) et ses extensions, qui demandent
# l'administrateur PostgreSQL (ici POSTGRES_USER). La base de l'application (POSTGRES_DB) est créée par l'image.
set -eu
BASE_IA="${AI_DB_NAME:-cadm_ai}"
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<SQL
SELECT 'CREATE DATABASE "$BASE_IA" OWNER "$POSTGRES_USER"'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = '$BASE_IA')\gexec
SQL
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$BASE_IA" <<SQL
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
SQL
echo "Base de l'IA prête : $BASE_IA"
