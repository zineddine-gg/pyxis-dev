"""Moyens matériels d'un module dans une commune : véhicules, engins, matériels, équipes."""

from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String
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
    type: Mapped[str] = mapped_column(String(16))  # vehicule | engin | materiel | equipe | medical
    # L'organisme porte le module (ex. Direction de la protection civile → module 1).
    organisme_id: Mapped[int] = mapped_column(ForeignKey("organismes.id"), index=True)
    territoire_id: Mapped[int | None] = mapped_column(ForeignKey("territoires.id"), nullable=True, index=True)
    commune: Mapped[str] = mapped_column(String(80), default="")
    etat: Mapped[str] = mapped_column(String(16), default="disponible")  # disponible | engage | indisponible
    # Nombre d'unités identiques (ex. 50 tentes) ; 1 pour un véhicule recensé individuellement.
    quantite: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    modifie_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    organisme: Mapped[Organisme] = relationship(lazy="joined")
    territoire: Mapped[Territoire | None] = relationship(lazy="joined")
