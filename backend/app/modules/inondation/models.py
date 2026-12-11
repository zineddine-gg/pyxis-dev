"""Suivi des démarches du plan d'intervention inondation (fiche 03-01) pendant un plan « Inondations » (C2).

Une ligne = une action de la fiche faite par un module dans un plan : qui l'a cochée et quand. Décocher une
action supprime la ligne ; les deux gestes sont journalisés.
"""

from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.auth.models import User


def _now() -> datetime:
    return datetime.now(UTC)


class ActionInondation(Base):
    __tablename__ = "actions_inondation"
    __table_args__ = (UniqueConstraint("plan_id", "module_id", "code", name="uq_action_inondation"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    code: Mapped[str] = mapped_column(String(24))
    fait_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    fait_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    fait_par: Mapped[User] = relationship(lazy="joined")
