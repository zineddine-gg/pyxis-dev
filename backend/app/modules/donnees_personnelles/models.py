"""Suite 4, tâche 27 : demandes des citoyens sur leurs données (loi 18-07, art. 34 et 35) et registre des violations
de données tenu par l'administrateur de la wilaya (art. 38 et 43)."""

from datetime import UTC, date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.territoires.models import Territoire


def _now() -> datetime:
    return datetime.now(UTC)


class DemandeDroits(Base):
    """Demande de rectification ou d'effacement, à traiter dans les dix jours (art. 35)."""

    __tablename__ = "demandes_droits"

    id: Mapped[int] = mapped_column(primary_key=True)
    demandeur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"), index=True)
    # Wilaya du demandeur (celle de sa commune) : l'administrateur de cette wilaya traite la demande ; vide si le
    # citoyen n'a pas indiqué de commune (tout administrateur la voit).
    wilaya_id: Mapped[int | None] = mapped_column(ForeignKey("territoires.id"), nullable=True, index=True)
    type: Mapped[str] = mapped_column(String(16))  # rectification | effacement
    motif: Mapped[str] = mapped_column(String(40))
    precision: Mapped[str | None] = mapped_column(Text, nullable=True)
    etat: Mapped[str] = mapped_column(String(12), default="ouverte", index=True)  # ouverte | faite | refusee
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    echeance: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    rappel_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retard_signale_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    traitee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    traitee_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    motif_refus: Mapped[str | None] = mapped_column(String(40), nullable=True)
    reponse_precision: Mapped[str | None] = mapped_column(Text, nullable=True)

    demandeur: Mapped[User] = relationship(foreign_keys=[demandeur_id], lazy="joined")
    wilaya: Mapped[Territoire | None] = relationship(lazy="joined")


class ViolationDonnees(Base):
    """Une ligne du registre des violations de données de la wilaya."""

    __tablename__ = "violations_donnees"

    id: Mapped[int] = mapped_column(primary_key=True)
    wilaya_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"), index=True)
    declaree_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    date_violation: Mapped[date] = mapped_column(Date)
    nature: Mapped[str] = mapped_column(String(40))
    nature_precision: Mapped[str | None] = mapped_column(Text, nullable=True)
    personnes_touchees: Mapped[int] = mapped_column(Integer, default=0)
    mesures: Mapped[list[str]] = mapped_column(JSON, default=list)
    mesures_precision: Mapped[str | None] = mapped_column(Text, nullable=True)
    autorite_prevenue: Mapped[bool] = mapped_column(Boolean, default=False)
    autorite_prevenue_le: Mapped[date | None] = mapped_column(Date, nullable=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    modifie_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)
