"""Moyens matériels d'un module dans une commune : véhicules, engins, matériels, équipes."""

from datetime import UTC, date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.organismes.models import Organisme
from app.modules.territoires.models import Territoire


def _now() -> datetime:
    return datetime.now(UTC)


class Moyen(Base):
    __tablename__ = "moyens"

    id: Mapped[int] = mapped_column(primary_key=True)
    designation: Mapped[str] = mapped_column(String(120))
    # vehicule | engin | materiel | equipe | medical | reserve (L4 : réserve de la wilaya, loi 24-04, art. 77 à 79)
    type: Mapped[str] = mapped_column(String(16))
    # L'organisme porte le module (ex. Direction de la protection civile → module 1).
    organisme_id: Mapped[int] = mapped_column(ForeignKey("organismes.id"), index=True)
    territoire_id: Mapped[int | None] = mapped_column(ForeignKey("territoires.id"), nullable=True, index=True)
    commune: Mapped[str] = mapped_column(String(80), default="")
    etat: Mapped[str] = mapped_column(String(16), default="disponible")  # disponible | engage | indisponible
    # Nombre d'unités identiques (ex. 50 tentes) ; 1 pour un véhicule recensé individuellement.
    quantite: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    modifie_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)
    # L4 (tâche C) : date du dernier contrôle (décret 19-59, art. 46 al. 3), saisie par le PCO ou le directeur du
    # module ; dernier rappel envoyé au directeur quand le contrôle est trop ancien (moyens/controle.py).
    controle_le: Mapped[date | None] = mapped_column(Date, nullable=True)
    controle_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    controle_rappel_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    organisme: Mapped[Organisme] = relationship(lazy="joined")
    territoire: Mapped[Territoire | None] = relationship(lazy="joined")
