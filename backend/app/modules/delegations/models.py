"""Délégation datée de l'autorité d'un territoire (wali, président de l'APC) à un compte de son territoire.

Décret 19-59, art. 29 (wilaya) et 36 (commune) : le poste de commandement fixe (PCF) est dirigé par le wali ou le
président de l'APC « ou son représentant ». Le texte ne dit pas comment le représentant est choisi : la délégation
datée, son motif, sa durée maximale et son effet limité à la conduite de la crise sont des choix de l'application.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.territoires.models import Territoire

# Motifs prédéfinis (puces à l'écran) ; « autre » exige une précision.
MOTIFS_DELEGATION: dict[str, str] = {
    "absence": "Absence",
    "deplacement": "Déplacement hors du territoire",
    "empechement": "Empêchement (maladie, indisponibilité)",
    "autre": "Autre motif",
}
PRECISION_DELEGATION_MAX = 300
# Durée maximale d'une délégation : au-delà, l'autorité en crée une nouvelle (renouvellement explicite).
DUREE_MAX_JOURS = 30


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


class DelegationAutorite(Base):
    """Une délégation : l'autorité, son représentant, le territoire, la période, le motif. Jamais supprimée (historique) ;
    la révocation la termine avant sa fin."""

    __tablename__ = "delegations_autorite"

    id: Mapped[int] = mapped_column(primary_key=True)
    autorite_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"), index=True)
    delegue_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"), index=True)
    territoire_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"), index=True)
    debut: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fin: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    motif: Mapped[str] = mapped_column(String(20))
    precision: Mapped[str] = mapped_column(String(PRECISION_DELEGATION_MAX), default="")
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    revoquee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoquee_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)

    autorite: Mapped[User] = relationship(foreign_keys=[autorite_id], lazy="joined")
    delegue: Mapped[User] = relationship(foreign_keys=[delegue_id], lazy="joined")
    territoire: Mapped[Territoire] = relationship(lazy="joined")
    revoquee_par: Mapped[User | None] = relationship(foreign_keys=[revoquee_par_id], lazy="joined")

    @property
    def motif_libelle(self) -> str:
        return MOTIFS_DELEGATION.get(self.motif, self.motif)

    def en_cours(self, now: datetime | None = None) -> bool:
        """Ni révoquée ni expirée, et déjà commencée."""
        now = now or _now()
        return self.revoquee_le is None and _aware(self.debut) <= now < _aware(self.fin)

    def etat(self, now: datetime | None = None) -> str:
        """« revoquee », « expiree », « a_venir » ou « en_cours »."""
        now = now or _now()
        if self.revoquee_le is not None:
            return "revoquee"
        if _aware(self.fin) <= now:
            return "expiree"
        if _aware(self.debut) > now:
            return "a_venir"
        return "en_cours"
