"""Journal des décisions (RG-O20) : une ligne par décision, en ajout seul."""

from datetime import UTC, datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, event
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.exceptions import PermissionDeniedError
from app.modules.auth.models import User


def _now() -> datetime:
    return datetime.now(UTC)


class Journal(Base):
    __tablename__ = "journal"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Vide quand l'action vient de la plateforme (routage, relance, proposition d'escalade…).
    acteur_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(40), index=True)
    objet_type: Mapped[str] = mapped_column(String(30))
    objet_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    date: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)

    acteur: Mapped[User | None] = relationship(lazy="joined")


class JournalPurge(Base):
    """Suite 4, tâche 27 (loi 18-07, art. 9 e) : effacement des lignes du journal plus anciennes que la durée de
    conservation. La base n'accepte la suppression d'une ligne du journal que pendant une purge enregistrée ici
    (`en_cours`, dans la même transaction) ; toute autre modification ou suppression reste refusée."""

    __tablename__ = "journal_purges"

    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    avant: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    supprimees: Mapped[int] = mapped_column(Integer, default=0)
    en_cours: Mapped[bool] = mapped_column(Boolean, default=False)


class JournalImmuable(PermissionDeniedError):
    def __init__(self) -> None:
        super().__init__("Le journal est en ajout seul : aucune modification ni suppression.")


# Protection côté code ; la base est protégée elle aussi par des déclencheurs (core/database.py).
@event.listens_for(Journal, "before_update")
def _no_update(*_: object) -> None:
    raise JournalImmuable()


@event.listens_for(Journal, "before_delete")
def _no_delete(*_: object) -> None:
    raise JournalImmuable()
