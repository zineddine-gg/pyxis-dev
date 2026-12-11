"""Échanges entre l'autorité d'un territoire et le PCF du module 4 « Communication et information » (D16).

Le président de l'APC (commune) ou le wali (wilaya) dit au PCF du module 4 de son territoire quelles informations donner
à la population ; le PCF lui répond. Une seule conversation par territoire : chaque message garde son côté (« apc »,
« wali » ou « pcf ») pour savoir à qui il s'adresse, même si plusieurs comptes tiennent le même rôle. Avant le sprint 6,
c'était le secrétaire général (côté « sg ») : ses messages restent dans le fil, lisibles, avec son rôle. Les messages
ne sont jamais modifiés ni supprimés ; seule la date de lecture par l'autre côté est posée.
"""

from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.plans.models import Plan
from app.modules.territoires.models import Territoire

# Côté → rôle affiché. « sg » : anciens messages du secrétaire général (historique, il n'écrit plus).
COTES = {"apc": "Président de l'APC", "wali": "Wali", "pcf": "PCF du module 4", "sg": "Secrétaire général"}
# Côté de l'autorité selon le niveau du territoire de la conversation.
COTE_AUTORITE = {"commune": "apc", "wilaya": "wali"}
# Côtés qui écrivent au PCF du module 4 (le secrétaire général pour l'historique seulement).
COTES_AUTORITE = {"apc", "wali"}


def _now() -> datetime:
    return datetime.now(UTC)


class MessageInformation(Base):
    __tablename__ = "messages_information"

    id: Mapped[int] = mapped_column(primary_key=True)
    territoire_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"), index=True)
    auteur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    # Côté de l'auteur : « apc » (président de l'APC), « wali », « pcf » (PCF du module 4) ou, pour les messages
    # d'avant le sprint 6, « sg » (secrétaire général). Quatre lettres au plus.
    cote: Mapped[str] = mapped_column(String(4))
    texte: Mapped[str] = mapped_column(Text)
    # Plan actif du même territoire auquel le message se rapporte (facultatif).
    plan_id: Mapped[int | None] = mapped_column(ForeignKey("plans.id"), nullable=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    # Lu par l'autre côté (le premier compte qui ouvre la conversation).
    lu_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lu_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)

    territoire: Mapped[Territoire] = relationship(lazy="joined")
    auteur: Mapped[User] = relationship(foreign_keys=[auteur_id], lazy="joined")
    plan: Mapped[Plan | None] = relationship(lazy="joined")
