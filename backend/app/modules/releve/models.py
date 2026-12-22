"""L5 : suivi des mesures de relèvement, une ligne par plan, mesure et module concerné (état et précision dictée)."""

from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.organismes.models import Module


def _now() -> datetime:
    return datetime.now(UTC)


class SuiviReleve(Base):
    __tablename__ = "suivis_releve"
    __table_args__ = (UniqueConstraint("plan_id", "mesure", "module_id", name="uq_suivi_releve"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    mesure: Mapped[str] = mapped_column(String(20))
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    etat: Mapped[str] = mapped_column(String(16), default="non_commence")
    # Précision dictée (facultative) : jamais seule, elle accompagne l'état choisi dans la liste.
    commentaire: Mapped[str | None] = mapped_column(Text, nullable=True)
    maj_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    maj_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    module: Mapped[Module] = relationship(lazy="joined")
    maj_par: Mapped[User] = relationship(lazy="joined")


class DesignationReleve(Base):
    """Suite 13, tâche 104 : module déjà mobilisé que l'autorité charge d'une mesure qu'aucun module mobilisé ne peut
    suivre d'après la répartition (`referentiel.MESURES`). Un seul par mesure et par plan ; une nouvelle désignation
    remplace l'ancienne (le journal garde les deux). Aucun module n'est jamais ajouté au plan."""

    __tablename__ = "designations_releve"
    __table_args__ = (UniqueConstraint("plan_id", "mesure", name="uq_designation_releve"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    mesure: Mapped[str] = mapped_column(String(20))
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    module: Mapped[Module] = relationship(lazy="joined")
    par: Mapped[User] = relationship(lazy="joined")
