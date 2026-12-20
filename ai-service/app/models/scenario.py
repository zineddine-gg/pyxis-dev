from datetime import datetime

try:
    from pgvector.sqlalchemy import Vector
except ImportError:
    from sqlalchemy.types import JSON as Vector
from sqlalchemy import CheckConstraint, DateTime, Index, Integer, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.core.config import EMBED_DIM
from app.core.db import Base


class Scenario(Base):
    __tablename__ = "scenarios"
    __table_args__ = (
        CheckConstraint("statut IN ('brouillon', 'valide')", name="scenarios_statut_check"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    titre: Mapped[str] = mapped_column(Text)
    document_source: Mapped[str | None] = mapped_column(Text)
    contenu: Mapped[dict] = mapped_column(JSONB)  # the full ScenarioJeu
    statut: Mapped[str] = mapped_column(Text, server_default="brouillon")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class DocChunk(Base):
    __tablename__ = "doc_chunks"
    __table_args__ = (
        UniqueConstraint("source", "owner_role", "chunk_index", name="doc_chunks_source_owner_chunk_key"),
        Index("doc_chunks_source_idx", "source"),
        Index(
            "doc_chunks_embedding_idx",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        Index("doc_chunks_search_vector_idx", "search_vector", postgresql_using="gin"),
        Index(
            "doc_chunks_content_norm_trgm_idx",
            "content_norm",
            postgresql_using="gin",
            postgresql_ops={"content_norm": "gin_trgm_ops"},
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(Text)
    chunk_index: Mapped[int] = mapped_column(Integer)
    section: Mapped[str | None] = mapped_column(Text)
    measure_number: Mapped[str | None] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    # Texte normalisé (tatweel, diacritiques, alif/ya) utilisé par la recherche
    # plein texte et les trigrammes. Le texte original reste dans `content`.
    content_norm: Mapped[str | None] = mapped_column(Text)
    # Colonne générée à partir de content_norm (migration) : tsvector + GIN.
    search_vector: Mapped[str | None] = mapped_column(TSVECTOR)
    # Type de bloc source : « row » (ligne de tableau) ou « text » (texte libre).
    chunk_type: Mapped[str] = mapped_column(Text, server_default="text")
    file_hash: Mapped[str | None] = mapped_column(Text)
    origin: Mapped[str] = mapped_column(Text, server_default="system")
    owner_role: Mapped[str] = mapped_column(Text, server_default="system")
    uploaded_by: Mapped[str | None] = mapped_column(Text)
    uploaded_by_role: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    embedding = mapped_column(Vector(EMBED_DIM))


class Document(Base):
    """Document déposé, avec son statut d'ingestion interrogeable."""

    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint("source", "owner_role", name="documents_source_owner_key"),
        CheckConstraint(
            "status IN ('en_cours', 'pret', 'erreur')",
            name="documents_status_check",
        ),
        Index("documents_status_idx", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(Text)
    owner_role: Mapped[str] = mapped_column(Text, server_default="system")
    origin: Mapped[str] = mapped_column(Text, server_default="upload")
    status: Mapped[str] = mapped_column(Text, server_default="en_cours")
    error: Mapped[str | None] = mapped_column(Text)
    file_hash: Mapped[str | None] = mapped_column(Text)
    chunks_count: Mapped[int] = mapped_column(Integer, server_default="0")
    uploaded_by: Mapped[str | None] = mapped_column(Text)
    uploaded_by_role: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
