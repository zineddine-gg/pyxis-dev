"""Sites d'hébergement provisoire et leur occupation pendant un plan (L6 ; module 7, décret 19-59, art. 16 ; loi 24-04,
art. 68). Partie soumise à un ordre de changement (OC) avant fusion.

Structure seulement : aucun site n'est créé par l'application. Les sites sont saisis par le PCF du module 7 à partir
des documents de la Protection civile (référence obligatoire) ; tant qu'ils ne sont pas fournis, la liste reste vide.
La capacité, l'ouverture et l'occupation sont tenues par le PCO (ou le PCF) du module 7 pendant un plan. Des chiffres
seulement, aucun nom de personne hébergée (choix de l'application ; loi 18-07, art. 9).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.plans.models import Plan
from app.modules.territoires.models import Territoire

NUMERO_MODULE_HEBERGEMENT = 7
NOM_MAX = 160
SOURCE_MAX = 300
CAPACITE_MAX = 100_000
MOTIFS_RETRAIT: dict[str, str] = {
    "ferme": "Site fermé définitivement",
    "inadapte": "Site jugé inadapté par la Protection civile",
    "doublon": "Saisi en double",
    "autre": "Autre motif",
}


def _now() -> datetime:
    return datetime.now(UTC)


class SiteHebergement(Base):
    """Site recensé d'après un document de la Protection civile. Jamais supprimé : retiré avec un motif."""

    __tablename__ = "sites_hebergement"

    id: Mapped[int] = mapped_column(primary_key=True)
    territoire_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"), index=True)
    nom: Mapped[str] = mapped_column(String(NOM_MAX))
    capacite: Mapped[int] = mapped_column(Integer)
    # Référence du document de la Protection civile d'où vient le site (obligatoire : aucune donnée inventée).
    source_document: Mapped[str] = mapped_column(String(SOURCE_MAX))
    cree_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    actif: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    retire_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retire_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    motif_retrait: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # Suite 9, tâche 67a : position sur la carte, placée par le PCF du module 7 (vide tant qu'il ne l'a pas placée).
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)

    territoire: Mapped[Territoire] = relationship(lazy="joined")
    cree_par: Mapped[User] = relationship(foreign_keys=[cree_par_id], lazy="joined")


class OccupationSite(Base):
    """Ouverture d'un site pendant un plan et son occupation (nombre de personnes hébergées)."""

    __tablename__ = "occupations_sites_hebergement"
    __table_args__ = (UniqueConstraint("plan_id", "site_id", name="uq_occupation_plan_site"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites_hebergement.id"), index=True)
    ouvert_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    ouvert_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    occupation: Mapped[int] = mapped_column(Integer, default=0)
    maj_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    maj_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    ferme_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ferme_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)

    plan: Mapped[Plan] = relationship(lazy="joined")
    site: Mapped[SiteHebergement] = relationship(lazy="joined")

    @property
    def ouvert(self) -> bool:
        return self.ferme_le is None
