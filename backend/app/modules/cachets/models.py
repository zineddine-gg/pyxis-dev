"""Cachet et signature scannés de l'autorité, et copie figée au moment de l'acte (suite 7, tâche 51).

- `ImageAutorite` : l'image que le compte a déposée dans son profil (une par sorte : cachet, signature). Remplacée ou
  retirée à tout moment ; cela ne change aucun plan déjà approuvé ou visé.
- `CachetActe` : copie figée, attachée au plan au moment de l'approbation (autorité du territoire) ou du visa (wali,
  plan communal) : nom, qualité, date de l'acte et fichiers recopiés. Jamais modifiée ensuite ; une nouvelle
  approbation du même plan (après renvoi) remplace celle de l'approbation précédente.

Les fichiers sont rangés hors du dossier public (`upload_dir/cachets`), sous un nom tiré au hasard.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.auth.models import User

SORTES = ("cachet", "signature")
# Complément de la tâche 51 : « secretariat » = signature et cachet du chef de l'unité de la Protection civile
# (directeur du module 1 de la commune, secrétariat du plan), en dernier sur la fiche « التأشيرة », après le visa du wali.
ACTES = ("approbation", "visa", "secretariat")


def _now() -> datetime:
    return datetime.now(UTC)


class ImageAutorite(Base):
    __tablename__ = "images_autorite"
    __table_args__ = (UniqueConstraint("user_id", "sorte", name="uq_image_autorite"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id", ondelete="CASCADE"), index=True)
    sorte: Mapped[str] = mapped_column(String(10))  # cachet | signature
    fichier: Mapped[str] = mapped_column(String(80))
    depose_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class CachetActe(Base):
    __tablename__ = "cachets_actes_plan"
    __table_args__ = (UniqueConstraint("plan_id", "acte", name="uq_cachet_acte_plan"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans_orsec_redaction.id", ondelete="CASCADE"), index=True)
    acte: Mapped[str] = mapped_column(String(12))  # approbation | visa | secretariat
    auteur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    # Recopiés au moment de l'acte : un changement de nom ou de rôle plus tard ne modifie pas le plan.
    nom: Mapped[str] = mapped_column(String(160))
    role_code: Mapped[str] = mapped_column(String(40))
    territoire: Mapped[str] = mapped_column(String(120))
    le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    cachet: Mapped[str | None] = mapped_column(String(80), nullable=True)
    signature: Mapped[str | None] = mapped_column(String(80), nullable=True)

    auteur: Mapped[User] = relationship(lazy="joined")
