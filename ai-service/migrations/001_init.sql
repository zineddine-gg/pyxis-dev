-- Schema of the local AI service (PostgreSQL + pgvector).

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE IF NOT EXISTS doc_chunks (
    id SERIAL PRIMARY KEY,
    source TEXT NOT NULL,
    chunk_index INTEGER NOT NULL,
    section TEXT,
    measure_number TEXT,
    content TEXT NOT NULL,
    -- Texte normalisé pour la recherche plein texte / trigrammes.
    content_norm TEXT,
    -- Colonne générée : tsvector + index GIN (voir app/core/db.py).
    search_vector tsvector GENERATED ALWAYS AS (
        to_tsvector('simple'::regconfig, coalesce(content_norm, ''))
    ) STORED,
    chunk_type TEXT NOT NULL DEFAULT 'text',
    file_hash TEXT,
    origin TEXT NOT NULL DEFAULT 'system',
    owner_role TEXT NOT NULL DEFAULT 'system',
    uploaded_by TEXT,
    uploaded_by_role TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    embedding vector(1024) NOT NULL,
    CONSTRAINT doc_chunks_source_owner_chunk_key UNIQUE (source, owner_role, chunk_index)
);

CREATE INDEX IF NOT EXISTS doc_chunks_source_idx ON doc_chunks (source);

CREATE INDEX IF NOT EXISTS doc_chunks_embedding_idx
    ON doc_chunks USING hnsw (embedding vector_cosine_ops);

-- Hybrid retrieval: exact terms (FR/EN) and Arabic trigrams.
CREATE INDEX IF NOT EXISTS doc_chunks_content_trgm_idx
    ON doc_chunks USING gin (content gin_trgm_ops);

CREATE INDEX IF NOT EXISTS doc_chunks_content_fts_idx
    ON doc_chunks USING gin (to_tsvector('french', content));

CREATE INDEX IF NOT EXISTS doc_chunks_content_fts_simple_idx
    ON doc_chunks USING gin (to_tsvector('simple', content));

-- Recherche hybride sur le texte normalisé (content_norm) :
-- tsvector généré pour le plein texte, trigrammes pour l'arabe.
CREATE INDEX IF NOT EXISTS doc_chunks_search_vector_idx
    ON doc_chunks USING gin (search_vector);

CREATE INDEX IF NOT EXISTS doc_chunks_content_norm_trgm_idx
    ON doc_chunks USING gin (content_norm gin_trgm_ops);

CREATE TABLE IF NOT EXISTS documents (
    id SERIAL PRIMARY KEY,
    source TEXT NOT NULL,
    owner_role TEXT NOT NULL DEFAULT 'system',
    origin TEXT NOT NULL DEFAULT 'upload',
    status TEXT NOT NULL DEFAULT 'en_cours',
    error TEXT,
    file_hash TEXT,
    chunks_count INTEGER NOT NULL DEFAULT 0,
    uploaded_by TEXT,
    uploaded_by_role TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT documents_source_owner_key UNIQUE (source, owner_role),
    CONSTRAINT documents_status_check CHECK (status IN ('en_cours', 'pret', 'erreur'))
);

CREATE INDEX IF NOT EXISTS documents_status_idx ON documents (status);

CREATE TABLE IF NOT EXISTS scenarios (
    id SERIAL PRIMARY KEY,
    titre TEXT NOT NULL,
    document_source TEXT,
    contenu JSONB NOT NULL,
    statut TEXT NOT NULL DEFAULT 'brouillon',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT scenarios_statut_check CHECK (statut IN ('brouillon', 'valide'))
);
