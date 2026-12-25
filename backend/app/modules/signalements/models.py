"""Modèle de données des signalements et de leur routage vers les modules (RG-O02)."""

from datetime import UTC, datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.organismes.models import Module, TypeCatastrophe
from app.modules.signalements.referentiels import Statut
from app.modules.territoires.models import Territoire


def _now() -> datetime:
    return datetime.now(UTC)


# Lot 1 (18/12, choix de l'application) : origine d'un signalement, liste fermée. « capteur » et « drone » sont
# prévus pour le lot 7 (aucune route ne les crée encore).
SOURCES_SIGNALEMENT: dict[str, str] = {
    "citoyen": "Citoyen",
    "agent": "Agent de terrain",
    "exercice": "Exercice",
    "capteur": "Capteur",
    "drone": "Drone",
}


class Signalement(Base):
    __tablename__ = "signalements"

    id: Mapped[int] = mapped_column(primary_key=True)
    auteur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"), index=True)

    # Type d'événement choisi par le citoyen et sa catégorie C1 à C10 (qui commande le routage).
    categorie: Mapped[str] = mapped_column(String(32), index=True)
    type_code: Mapped[str | None] = mapped_column(ForeignKey("types_catastrophe.code"), nullable=True)
    description: Mapped[str] = mapped_column(Text)
    # Commune de l'incident (choisie, ou déduite de la position) ; les libellés restent pour l'affichage.
    commune_id: Mapped[int | None] = mapped_column(ForeignKey("territoires.id"), nullable=True, index=True)
    wilaya: Mapped[str] = mapped_column(String(80))
    commune: Mapped[str] = mapped_column(String(80))
    adresse: Mapped[str | None] = mapped_column(String(200), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    source_position: Mapped[str | None] = mapped_column(String(16), nullable=True)
    nombre_personnes: Mapped[int] = mapped_column(Integer, default=0)
    degats: Mapped[list[str]] = mapped_column(JSON, default=list)
    photo_fichier: Mapped[str | None] = mapped_column(String(80), nullable=True)

    statut: Mapped[str] = mapped_column(String(16), default=Statut.NON_VERIFIE, index=True)
    gravite: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Module qui a pris en charge le signalement (le premier qui confirme, RG-O04).
    module_id: Mapped[int | None] = mapped_column(ForeignKey("modules.id"), nullable=True)
    motif_decision: Mapped[str | None] = mapped_column(Text, nullable=True)
    decide_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    decide_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    # Suite 4, tâche 27 (loi 25-11) : texte, adresse et photo effacés, position arrondie, à la fin de la
    # durée de conservation ou à la demande d'effacement de son auteur.
    anonymise_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Lot 1 (18/12, choix de l'application) : un signalement d'exercice est marqué explicitement, jamais déduit. Il
    # est créé par le pilote d'un exercice lancé (`exercices/service.py`) et suit le vrai circuit (Protection civile,
    # PCO, PCF, « hors de contrôle », autorité, plan d'exercice). Un signalement de citoyen n'est JAMAIS un exercice.
    exercice: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    # Exercice du programme annuel (L6, `exercices_programmes.id`) ; pas de clé étrangère déclarée (la table est créée
    # par un autre module) : le lien est contrôlé par le service.
    exercice_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    # Origine du signalement (liste fermée, SOURCES_SIGNALEMENT) : citoyen, agent, exercice ; capteur et drone plus
    # tard (lot 7).
    source: Mapped[str] = mapped_column(String(12), default="citoyen")
    # Suite 11, tâche 86 (décision du chef de projet, point 6) : signalement fait hors ligne et envoyé au retour du
    # réseau. `cle_envoi` : identifiant unique créé par le téléphone (un envoi rejoué ne crée pas de doublon) ;
    # `signale_le` : heure réelle du signalement (heure du téléphone corrigée de son décalage), vide s'il est parti
    # tout de suite (l'heure de réception `cree_le` fait alors foi).
    cle_envoi: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    signale_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Regroupement (25/12, signalements/groupes.py) : signalement principal de la catastrophe (vide : celui-ci porte la
    # carte) ; type d'abord choisi par le citoyen (le type du signalement suit celui de la carte) ; carte dont la
    # Protection civile l'a séparé (jamais reproposée).
    principal_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    categorie_declaree: Mapped[str | None] = mapped_column(String(32), nullable=True)
    detache_de_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Nature d'un rejet (NATURES_REJET) : erreur de bonne foi, ou fausse alerte volontaire (la seule qui compte contre
    # l'auteur). Vide : pas rejeté, exercice, ou rejeté avant le 25/12.
    nature_rejet: Mapped[str | None] = mapped_column(String(12), nullable=True)

    auteur: Mapped[User] = relationship(foreign_keys=[auteur_id], lazy="joined")
    decide_par: Mapped[User | None] = relationship(foreign_keys=[decide_par_id], lazy="joined")
    commune_ref: Mapped[Territoire | None] = relationship(lazy="joined")
    type_ref: Mapped[TypeCatastrophe | None] = relationship(lazy="joined")
    module: Mapped[Module | None] = relationship(lazy="joined")
    routages: Mapped[list["Routage"]] = relationship(back_populates="signalement", lazy="selectin")
    corrections_type: Mapped[list["CorrectionType"]] = relationship(
        back_populates="signalement", lazy="selectin", order_by="CorrectionType.id"
    )

    @property
    def reference(self) -> str:
        return f"SIG-{self.id:05d}"


class Routage(Base):
    """Une alerte de module : le signalement envoyé à un responsable (ou, en repli, à un directeur)."""

    __tablename__ = "routages"

    id: Mapped[int] = mapped_column(primary_key=True)
    signalement_id: Mapped[int] = mapped_column(ForeignKey("signalements.id", ondelete="CASCADE"), index=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"), index=True)
    destinataire_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"), index=True)
    # premier_envoi | appui
    motif: Mapped[str] = mapped_column(String(16), default="premier_envoi")
    envoye_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    lu_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    signalement: Mapped[Signalement] = relationship(back_populates="routages")
    module: Mapped[Module] = relationship(lazy="joined")
    destinataire: Mapped[User] = relationship(lazy="joined")


class DossierFauxSignalements(Base):
    """Auteur de fausses alertes volontaires signalé à l'administrateur de la wilaya, qui décide : bannir ou ignorer.
    Un seul dossier par auteur et par wilaya."""

    __tablename__ = "dossiers_faux_signalements"
    __table_args__ = (UniqueConstraint("auteur_id", "wilaya_id", name="uq_dossier_faux_auteur_wilaya"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    auteur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id", ondelete="CASCADE"), index=True)
    wilaya_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"), index=True)
    # a_traiter | ignore | banni
    etat: Mapped[str] = mapped_column(String(12), default="a_traiter", index=True)
    # Fausses alertes volontaires comptées à la dernière alerte (une nouvelle rouvre un dossier ignoré).
    nombre: Mapped[int] = mapped_column(Integer, default=0)
    alerte_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    traite_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    traite_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    auteur: Mapped[User] = relationship(foreign_keys=[auteur_id], lazy="joined")


class CorrectionType(Base):
    """Suite 7, tâche 49 : type du signalement corrigé par le PCO de la Protection civile (ancien et nouveau type,
    auteur, heure, motif). Jamais effacé : c'est l'historique du type."""

    __tablename__ = "corrections_type_signalement"

    id: Mapped[int] = mapped_column(primary_key=True)
    signalement_id: Mapped[int] = mapped_column(ForeignKey("signalements.id", ondelete="CASCADE"), index=True)
    ancienne_categorie: Mapped[str] = mapped_column(String(32))
    nouvelle_categorie: Mapped[str] = mapped_column(String(32))
    auteur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    motif: Mapped[str] = mapped_column(String(24))
    precision: Mapped[str] = mapped_column(String(300), default="")
    le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    signalement: Mapped[Signalement] = relationship(back_populates="corrections_type")
    auteur: Mapped[User] = relationship(lazy="joined")
