"""Coordination de l'intervention : la Protection civile et tous les modules engagés sur une alerte confirmée (OC-12,
point C5 ; D31, BF45).

Aucun texte ne décrit cette coordination : c'est un choix de l'application, à la demande du PO (revue du sprint 6 :
« prévoir une connexion avec le module concerné pour coordonner la sécurité »), élargi le 05/12 à la demande de
l'utilisateur : « la coordination, c'est entre tous les modules et la Protection civile, pas qu'un module ». Une
coordination par alerte confirmée par la Protection civile ; elle porte le périmètre de sécurité partagé et le fil
commun des PCO des modules engagés (voir `service.CoordinationSecuriteService.modules_engages`). Le module 2
« Sécurité et ordre public » y reste associé d'office à la confirmation (`association.py`).

Les noms des tables (`coordinations_securite`, `messages_securite`) sont gardés : ils existent déjà dans les bases
de test. Les tables naissent des modèles au démarrage (`init_db`), sans migration, comme depuis le sprint 4 ; les
colonnes ajoutées passent par `_ADDED_COLUMNS` (`core/database.py`).
"""

from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.organismes.models import Module
from app.modules.signalements.models import Signalement

# Numéro du module « Sécurité et ordre public » dans le référentiel (fiche 06, `seed.MODULES`).
MODULE_SECURITE = 2
# Côté de l'auteur d'un message : PCO de la Protection civile (module 1), PCO du module 2, ou PCO d'un autre module
# engagé (le module exact est dans `module_id`).
COTES = {
    "secours": "PCO de la Protection civile",
    "securite": "PCO du module 2 (sécurité et ordre public)",
    "module": "PCO d'un module engagé",
}
# Bornes des saisies (vérifiées par le serveur).
TEXTE_MAX = 1000
CONSIGNE_MAX = 300

# Type d'un message du fil, choisi dans une liste (choix de l'équipe, aucun texte ne les fixe). Le code ne change
# jamais ; le libellé sert aux notifications et au journal, l'écran a ses propres libellés en français et en arabe.
CATEGORIES: dict[str, str] = {
    "information": "Information",
    "perimetre": "Périmètre de sécurité",
    "fermeture_route": "Fermeture de route",
    "evacuation_secteur": "Évacuation d'un secteur",
    "point_regroupement": "Point de regroupement",
    "acces_secours": "Accès des secours",
    "besoin_appui": "Besoin d'appui",
    "point_terrain": "Point du terrain",
    "mission_terminee": "Mission terminée",
}
CATEGORIE_DEFAUT = "information"


def _now() -> datetime:
    return datetime.now(UTC)


class CoordinationSecurite(Base):
    """La coordination d'une alerte confirmée et le périmètre de sécurité défini par la Protection civile.

    `module_id` : le module 2 associé d'office à la confirmation (D31) ; les autres modules engagés sont calculés à
    partir des alertes, des renforts acceptés et des interventions, jamais enregistrés ici."""

    __tablename__ = "coordinations_securite"

    id: Mapped[int] = mapped_column(primary_key=True)
    signalement_id: Mapped[int] = mapped_column(
        ForeignKey("signalements.id", ondelete="CASCADE"), unique=True, index=True
    )
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    associe_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # Périmètre de sécurité : cercle (centre et rayon en mètres) et consigne courte, posés par la Protection civile.
    perimetre_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    perimetre_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    perimetre_rayon_m: Mapped[int | None] = mapped_column(Integer, nullable=True)
    perimetre_consigne: Mapped[str | None] = mapped_column(String(CONSIGNE_MAX), nullable=True)
    perimetre_maj_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    perimetre_maj_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)

    signalement: Mapped[Signalement] = relationship(lazy="joined")
    module: Mapped[Module] = relationship(lazy="joined")
    perimetre_maj_par: Mapped[User | None] = relationship(lazy="joined")
    messages: Mapped[list["MessageSecurite"]] = relationship(
        back_populates="coordination", lazy="selectin", order_by="MessageSecurite.id", cascade="all, delete-orphan"
    )


class MessageSecurite(Base):
    """Un message du fil commun ; jamais modifié ni supprimé.

    `destinataires` : numéros des modules visés (liste absente : tous les modules engagés). Un message ciblé n'est lu
    que par le module auteur, les modules visés, la Protection civile (qui coordonne) et l'autorité."""

    __tablename__ = "messages_securite"

    id: Mapped[int] = mapped_column(primary_key=True)
    coordination_id: Mapped[int] = mapped_column(
        ForeignKey("coordinations_securite.id", ondelete="CASCADE"), index=True
    )
    auteur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    # « secours » (Protection civile), « securite » (module 2) ou « module » (autre module engagé).
    cote: Mapped[str] = mapped_column(String(10))
    texte: Mapped[str] = mapped_column(Text)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    # Module de l'auteur au moment du message (absent sur les messages d'avant l'élargissement : déduit du côté).
    module_id: Mapped[int | None] = mapped_column(ForeignKey("modules.id"), nullable=True)
    # Type du message, code de CATEGORIES (absent sur les anciens messages : « information »).
    categorie: Mapped[str | None] = mapped_column(String(30), nullable=True)
    destinataires: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)

    coordination: Mapped[CoordinationSecurite] = relationship(back_populates="messages")
    auteur: Mapped[User] = relationship(lazy="joined")
    module: Mapped[Module | None] = relationship(lazy="joined")
