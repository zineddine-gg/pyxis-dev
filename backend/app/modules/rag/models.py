"""Modèle de données RAG / Base de connaissances ORSEC pour l'assistant IA local (D12)."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, VectorType


def _now() -> datetime:
    return datetime.now(UTC)


class BaseConnaissanceRag(Base):
    """Table de base de connaissances pour la recherche sémantique vectorielle (RAG)."""

    __tablename__ = "base_connaissance_rag"

    id: Mapped[int] = mapped_column(primary_key=True)
    reference_document: Mapped[str] = mapped_column(String(100))
    article_ou_fiche: Mapped[str] = mapped_column(String(50))
    contenu_texte: Mapped[str] = mapped_column(Text)
    vecteur_embedding: Mapped[Any | None] = mapped_column(VectorType(384), nullable=True)
    date_indexation: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
