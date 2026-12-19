"""Suite 6, tâche 38 : état du dialogue et requêtes rejouables, gardés côté serveur avec la conversation.

- `AssistantDialogue` : le sujet en cours et la question de précision en attente (jamais confié au navigateur) ;
- `AssistantRequeteBase` : pour chaque réponse tirée de la base, le nom du lecteur et le sujet (codes et
  identifiants seulement, aucun numéro de téléphone), pour « Afficher à nouveau », qui relit la base avec les droits
  du moment. L'historique ne garde aucun numéro (loi 25-11).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def _now() -> datetime:
    return datetime.now(UTC)


class AssistantDialogue(Base):
    __tablename__ = "assistant_dialogues"

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("assistant_conversations.id", ondelete="CASCADE"), unique=True, index=True
    )
    utilisateur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id", ondelete="CASCADE"), index=True)
    etat: Mapped[dict] = mapped_column(JSON, default=dict)
    modifie_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class AssistantRequeteBase(Base):
    __tablename__ = "assistant_requetes_base"

    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[int] = mapped_column(
        ForeignKey("assistant_messages.id", ondelete="CASCADE"), unique=True, index=True
    )
    utilisateur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id", ondelete="CASCADE"), index=True)
    requete: Mapped[dict] = mapped_column(JSON, default=dict)
    langue: Mapped[str] = mapped_column(String(2), default="fr")
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
