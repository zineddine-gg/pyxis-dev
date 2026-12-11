"""Programme annuel des exercices d'un territoire (L6, EQ02-455 ; décret 19-59, art. 47).

Une ligne par exercice programmé : date, type de risque (C1 à C10), territoire, et, une fois lancé, le plan déclenché en
exercice (`plans.exercice`). Le rappel avant la date, son délai, les motifs d'annulation et le fait que le titulaire de
l'autorité programme sont des choix de l'application (L6, à valider). Les scénarios et l'entraînement par l'IA sont au
pôle IA (IA1, IA2, IA4) : rien ici.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.organismes.models import TypeCatastrophe
from app.modules.plans.models import Plan
from app.modules.territoires.models import Territoire

STATUTS_EXERCICE = {"prevu": "Programmé", "lance": "Lancé", "annule": "Annulé"}
# Choix de l'application (L6) : motifs prédéfinis d'annulation ; « autre » exige une précision.
MOTIFS_ANNULATION: dict[str, str] = {
    "crise_reelle": "Crise réelle en cours",
    "meteo": "Conditions météorologiques",
    "moyens": "Moyens indisponibles",
    "report": "Report à une autre date",
    "autre": "Autre motif",
}
PRECISION_MAX = 300
# Correction L6 (11/12) : art. 47, programme « en concertation avec la protection civile ». Le PCF du module 1 du
# territoire donne un avis avant que l'autorité arrête l'exercice (choix de l'application : deux avis possibles).
AVIS_PC: dict[str, str] = {
    "favorable": "Avis favorable",
    "reserves": "Avis favorable avec réserves",
}
# Choix de l'application (L6) : rappel envoyé une fois, 7 jours avant la date (ou dès la programmation si elle est plus
# proche).
RAPPEL_JOURS = 7


def _now() -> datetime:
    return datetime.now(UTC)


class ExerciceProgramme(Base):
    """Un exercice du programme annuel. Jamais supprimé : l'annulation le garde avec son motif."""

    __tablename__ = "exercices_programmes"

    id: Mapped[int] = mapped_column(primary_key=True)
    territoire_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"), index=True)
    annee: Mapped[int] = mapped_column(Integer, index=True)
    date_prevue: Mapped[date] = mapped_column(Date)
    type_code: Mapped[str] = mapped_column(ForeignKey("types_catastrophe.code"))
    statut: Mapped[str] = mapped_column(String(10), default="prevu", index=True)
    cree_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # Plan déclenché en exercice au lancement (lien vers la console du plan).
    plan_id: Mapped[int | None] = mapped_column(ForeignKey("plans.id"), nullable=True)
    lance_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    annule_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    annule_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    motif_annulation: Mapped[str | None] = mapped_column(String(20), nullable=True)
    precision_annulation: Mapped[str] = mapped_column(String(PRECISION_MAX), default="")
    rappel_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Correction L6 (11/12, art. 47) : avis de la Protection civile (PCF du module 1), puis arrêt par l'autorité.
    avis_pc: Mapped[str | None] = mapped_column(String(12), nullable=True)
    avis_precision: Mapped[str] = mapped_column(String(PRECISION_MAX), default="")
    avis_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    avis_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    arrete_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    arrete_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)

    territoire: Mapped[Territoire] = relationship(lazy="joined")
    type_ref: Mapped[TypeCatastrophe] = relationship(lazy="joined")
    cree_par: Mapped[User] = relationship(foreign_keys=[cree_par_id], lazy="joined")
    annule_par: Mapped[User | None] = relationship(foreign_keys=[annule_par_id], lazy="joined")
    avis_par: Mapped[User | None] = relationship(foreign_keys=[avis_par_id], lazy="joined")
    arrete_par: Mapped[User | None] = relationship(foreign_keys=[arrete_par_id], lazy="joined")
    plan: Mapped[Plan | None] = relationship(lazy="joined")
