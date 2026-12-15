"""Table `analyses_photo` : une analyse par signalement avec photo (suite 5, tâche 33)."""

from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def _now() -> datetime:
    return datetime.now(UTC)


class EtatAnalyse:
    EN_ATTENTE = "en_attente"
    EN_COURS = "en_cours"
    TERMINEE = "terminee"
    ECHEC = "echec"
    TOUS = (EN_ATTENTE, EN_COURS, TERMINEE, ECHEC)


class AnalysePhoto(Base):
    __tablename__ = "analyses_photo"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Une analyse par signalement ; effacée avec le signalement (et avec la photo : voir donnees_personnelles/purge.py).
    signalement_id: Mapped[int] = mapped_column(
        ForeignKey("signalements.id", ondelete="CASCADE"), unique=True, index=True
    )
    etat: Mapped[str] = mapped_column(String(12), default=EtatAnalyse.EN_ATTENTE, index=True)
    # Réponse du modèle, contrôlée (schéma fermé) : ce que la photo montre, jamais une décision.
    resultat: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    modele: Mapped[str | None] = mapped_column(String(80), nullable=True)
    duree_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    essais: Mapped[int] = mapped_column(Integer, default=0)
    # Code court de la dernière erreur (injoignable, trop_lent, image_illisible…), jamais un texte du modèle.
    erreur: Mapped[str | None] = mapped_column(String(40), nullable=True)
    prochain_essai_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    debut_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    termine_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    maj_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    # Avis de la Protection civile (PCO du module 1) : sert à mesurer l'IA, ne change rien au signalement.
    avis: Mapped[str | None] = mapped_column(String(20), nullable=True)
    avis_motif: Mapped[str | None] = mapped_column(String(40), nullable=True)
    avis_precision: Mapped[str | None] = mapped_column(Text, nullable=True)
    avis_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    avis_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
