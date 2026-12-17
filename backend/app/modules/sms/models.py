"""SMS à envoyer par la passerelle SMS Gate en mode serveur local (suite 6).

Une ligne par notification à doubler d'un SMS, écrite dans la même transaction que la notification : une action annulée
n'envoie rien. Le numéro n'est PAS gardé ici : il est lu sur le compte au moment de l'envoi (loi 18-07, art. 9 :
données limitées à ce qui sert), et la ligne disparaît avec sa notification.
"""

from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def _now() -> datetime:
    return datetime.now(UTC)


class SmsEnvoi(Base):
    __tablename__ = "sms_envois"

    id: Mapped[int] = mapped_column(primary_key=True)
    notification_id: Mapped[int] = mapped_column(ForeignKey("notifications.id", ondelete="CASCADE"), index=True)
    # a_envoyer, envoye, echec (erreur après le nombre d'essais réglé), abandonne (compte sans numéro valide, compte
    # désactivé, ou message trop ancien).
    etat: Mapped[str] = mapped_column(String(16), default="a_envoyer", index=True)
    # Identifiant donné au message chez la passerelle : un second envoi du même message est refusé par elle (conflit),
    # ce qui évite un double SMS si le serveur s'arrête entre l'envoi et l'enregistrement.
    reference: Mapped[str] = mapped_column(String(40))
    tentatives: Mapped[int] = mapped_column(Integer, default=0)
    # Cause de la dernière erreur, sans le numéro ni le texte.
    erreur: Mapped[str | None] = mapped_column(String(200), nullable=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    traite_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Accusé renvoyé par le téléphone (ZSMS, ou SMS Gate quand il peut joindre CADM) : parti (le téléphone l'a envoyé à
    # l'opérateur), recu (remis au destinataire), echoue (le téléphone n'a pas pu l'envoyer). Vide : pas d'accusé.
    remise: Mapped[str | None] = mapped_column(String(16), nullable=True)
    remise_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Raison donnée par le téléphone pour un échec, sans le numéro ni le texte.
    remise_motif: Mapped[str | None] = mapped_column(String(200), nullable=True)
