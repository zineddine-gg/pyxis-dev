"""Suite, tâche 13 : suivi en direct des PCO, des PCF et des agents pendant un plan déclenché.

Choix de l'application (aucun texte ne règle ce suivi ; loi 18-07 sur la protection des données personnelles) :
- une position n'est enregistrée que pendant le service : plan déclenché ET compte engagé sur ce plan (voir
  service.py) ; jamais pour un citoyen ;
- la position vient du GPS de l'appareil seulement avec l'accord du compte (le même accord que les postes de
  commandement, L4 : table `accords_geolocalisation`, révocable) ; sans accord, seulement un point choisi sur la carte ;
- chaque position est rattachée à UN plan : un exercice n'est jamais mêlé à un plan réel ;
- les traces sont gardées 30 jours après la levée du plan, puis supprimées par une tâche périodique ; le rapport de
  levée n'en garde qu'un résumé par module, jamais les points.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.organismes.models import Module

# Choix de l'application : durée de conservation des traces après la levée du plan.
CONSERVATION_JOURS = 30
# Rôles suivis et leur libellé court (fonction, jamais le rôle technique).
PCO, PCF, AGENT = "pco", "pcf", "agent"
FONCTIONS = (PCO, PCF, AGENT)


def _now() -> datetime:
    return datetime.now(UTC)


class PositionSuivi(Base):
    """Une position d'un compte en service sur un plan (une ligne par position reçue)."""

    __tablename__ = "positions_suivi"
    __table_args__ = (Index("ix_positions_suivi_plan_compte", "plan_id", "compte_id", "releve_le"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    compte_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"), index=True)
    # Fonction au moment de la position (pco, pcf, agent) et module du compte.
    fonction: Mapped[str] = mapped_column(String(8))
    module_id: Mapped[int | None] = mapped_column(ForeignKey("modules.id"), nullable=True)
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    # gps (appareil, avec l'accord du compte) | carte (point choisi à la main)
    source: Mapped[str] = mapped_column(String(8))
    precision_m: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Heure de la position sur l'appareil (file d'attente hors ligne) et heure de réception par le serveur.
    releve_le: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    recu_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    exercice: Mapped[bool] = mapped_column(Boolean, default=False)

    compte: Mapped[User] = relationship(lazy="joined")
    module: Mapped[Module | None] = relationship(lazy="joined")
