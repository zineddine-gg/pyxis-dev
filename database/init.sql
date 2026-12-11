-- Initialisation de la base CADM (PostgreSQL + PostGIS)
-- Les tables sont créées par les migrations Alembic ; ce script prépare seulement les extensions.
-- L'extension pgvector est fournie par le container ai-db (image pgvector/pgvector:pg16)
CREATE EXTENSION IF NOT EXISTS postgis;

