"""Proposition de moyens par l'IA pour le PCO (suite 7, tâche 50) : aide à la décision, jamais appliquée seule.

Une ligne par proposition demandée par un PCO sur un signalement. On garde ce qui a été proposé (lignes valables,
lignes retirées par le serveur, ce qui manquait), si l'IA a répondu ou si ce sont les règles simples (« sans IA »), le
marqueur d'exercice, ce que le PCO a validé (et ce que les routes habituelles ont fait), et son avis. Les faits envoyés
au modèle ne sont pas gardés : ils ne contiennent ni nom ni numéro et se recalculent.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.organismes.models import Module

PROPOSEE, VALIDEE, INSUFFISANTE = "proposee", "validee", "insuffisante"
MODE_IA, MODE_REGLES = "ia", "regles"


def _now() -> datetime:
    return datetime.now(UTC)


class PropositionMoyens(Base):
    __tablename__ = "propositions_moyens"

    id: Mapped[int] = mapped_column(primary_key=True)
    signalement_id: Mapped[int] = mapped_column(ForeignKey("signalements.id", ondelete="CASCADE"), index=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"), index=True)
    pco_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"), index=True)
    # proposee | insuffisante (« pas assez d'éléments ») | validee
    statut: Mapped[str] = mapped_column(String(16), default=PROPOSEE)
    # ia (réponse du modèle relue par le serveur) | regles (IA éteinte ou trop lente : « sans IA »)
    mode: Mapped[str] = mapped_column(String(8))
    # Raison du repli sans IA : desactivee, trop_lent, injoignable, reponse_non_conforme.
    repli: Mapped[str | None] = mapped_column(String(24), nullable=True)
    exercice: Mapped[bool] = mapped_column(Boolean, default=False)
    lignes: Mapped[dict] = mapped_column(JSON, default=dict)
    retirees: Mapped[list] = mapped_column(JSON, default=list)
    manques: Mapped[list] = mapped_column(JSON, default=list)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    valide_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Ce que le PCO a validé et ce que les routes habituelles ont fait (intervention, demandes de renfort).
    resultat: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    avis: Mapped[str | None] = mapped_column(String(12), nullable=True)
    avis_motif: Mapped[str | None] = mapped_column(String(32), nullable=True)
    avis_precision: Mapped[str | None] = mapped_column(Text, nullable=True)
    avis_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duree_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    module: Mapped[Module] = relationship(lazy="joined")
    pco: Mapped[User] = relationship(lazy="joined")
