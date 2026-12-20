from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import DATABASE_URL, MIGRATIONS_DIR

engine = create_engine(DATABASE_URL, pool_pre_ping=True, connect_args={"connect_timeout": 5})
SessionLocal = sessionmaker(bind=engine, autoflush=False)


class Base(DeclarativeBase):
    pass


def get_db():
    """FastAPI dependency: one session per request."""
    with SessionLocal() as session:
        yield session


def init_db() -> None:
    """Apply migrations/001_init.sql. Every statement is idempotent."""
    sql = (MIGRATIONS_DIR / "001_init.sql").read_text(encoding="utf-8")
    with engine.begin() as conn:
        for statement in sql.split(";"):
            if statement.strip():
                conn.execute(text(statement))
        try:
            from app.core.config import EMBED_DIM
            # Savepoint : sans lui, un échec (ex. index HNSW déjà présent)
            # annule toute la transaction, y compris les colonnes ajoutées.
            with conn.begin_nested():
                conn.execute(text(f"ALTER TABLE doc_chunks ALTER COLUMN embedding TYPE vector({EMBED_DIM});"))
        except Exception:
            pass
        for alter_stmt in (
            "ALTER TABLE doc_chunks ADD COLUMN IF NOT EXISTS origin TEXT NOT NULL DEFAULT 'system';",
            "ALTER TABLE doc_chunks ADD COLUMN IF NOT EXISTS owner_role TEXT NOT NULL DEFAULT 'system';",
            "ALTER TABLE doc_chunks ADD COLUMN IF NOT EXISTS measure_number TEXT;",
            "ALTER TABLE doc_chunks ADD COLUMN IF NOT EXISTS uploaded_by TEXT;",
            "ALTER TABLE doc_chunks ADD COLUMN IF NOT EXISTS uploaded_by_role TEXT;",
            "ALTER TABLE doc_chunks ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT now();",
            "ALTER TABLE doc_chunks ADD COLUMN IF NOT EXISTS content_norm TEXT;",
            "ALTER TABLE doc_chunks ADD COLUMN IF NOT EXISTS chunk_type TEXT NOT NULL DEFAULT 'text';",
            "ALTER TABLE doc_chunks ADD COLUMN IF NOT EXISTS file_hash TEXT;",
            "ALTER TABLE doc_chunks DROP CONSTRAINT IF EXISTS doc_chunks_source_chunk_index_key;",
        ):
            conn.execute(text(alter_stmt))

        # Anciens chunks indexés avant la normalisation : on remplit content_norm
        # avec le texte brut (une ré-ingestion appliquera norm_ar).
        conn.execute(
            text("UPDATE doc_chunks SET content_norm = content WHERE content_norm IS NULL;")
        )
        try:
            with conn.begin_nested():
                conn.execute(
                    text(
                        "ALTER TABLE doc_chunks ADD COLUMN IF NOT EXISTS search_vector tsvector "
                        "GENERATED ALWAYS AS (to_tsvector('simple'::regconfig, "
                        "coalesce(content_norm, ''))) STORED;"
                    )
                )
        except Exception:
            pass

        for index_stmt in (
            "CREATE INDEX IF NOT EXISTS doc_chunks_search_vector_idx "
            "ON doc_chunks USING gin (search_vector);",
            "CREATE INDEX IF NOT EXISTS doc_chunks_content_norm_trgm_idx "
            "ON doc_chunks USING gin (content_norm gin_trgm_ops);",
        ):
            try:
                with conn.begin_nested():
                    conn.execute(text(index_stmt))
            except Exception:
                pass

        for alter_stmt in (
            "ALTER TABLE documents ADD COLUMN IF NOT EXISTS file_hash TEXT;",
            "ALTER TABLE documents ADD COLUMN IF NOT EXISTS chunks_count INTEGER NOT NULL DEFAULT 0;",
            "ALTER TABLE documents ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now();",
        ):
            try:
                with conn.begin_nested():
                    conn.execute(text(alter_stmt))
            except Exception:
                pass

        try:
            with conn.begin_nested():
                conn.execute(
                    text(
                        "ALTER TABLE doc_chunks ADD CONSTRAINT doc_chunks_source_owner_chunk_key "
                        "UNIQUE (source, owner_role, chunk_index);"
                    )
                )
        except Exception:
            pass

