"""Suite 9, tâche 67a : outils métier des modules 4, 7, 12, 2 et 8 (champs vides remplis par le module).

Chaque outil est un choix de l'application, à écrire dans un futur ordre de changement (OC). Aucune donnée n'est
pré-remplie : les modèles de communiqués n'ont que des champs vides que le module remplit ; les axes, les rotations et
les positions des sites sont saisis par le module pendant le plan.

- Module 4 : communiqué rédigé à partir d'un modèle (champs remplis par le module), validé par l'autorité du plan
  avant l'envoi aux citoyens des communes du plan (notification dans l'application, et SMS si l'événement est réglé
  pour les SMS) ; démenti d'une rumeur (modèle « démenti »). Un exercice n'est jamais envoyé aux citoyens.
- Module 7 : position des sites d'hébergement sur la carte (colonnes ajoutées à sites_hebergement) et lien entre une
  évacuation décidée et un site ouvert.
- Module 12 : rotations de transport vers un site ouvert (prévue, en route, arrivée, annulée), en chiffres.
- Modules 2 et 8 : état d'un axe sur la carte (fermé, dévié, dégagé), avec la consigne au citoyen.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.organismes.models import Module
from app.modules.plans.models import Plan

MODULE_COMMUNICATION = 4
MODULE_HEBERGEMENT = 7
MODULE_TRANSPORT = 12
MODULES_AXES = (2, 8)

CHAMP_MAX = 200
PRECISION_MAX = 500

# ---------------------------------------------------------------- communiqués (module 4)

# Modèles : texte en français et en arabe avec des champs vides {cle}, remplis par le module (choix de l'application,
# décret 19-59, art. 16 « communication de crise » ; loi 24-04, art. 10 ; canevas 7د-1 : informer et contrer les
# rumeurs). Aucun lieu, numéro ou nom n'est écrit d'avance.
MODELES_COMMUNIQUE: dict[str, dict] = {
    "evacuation": {
        "champs": ["lieu", "rassemblement"],
        "fr": "Évacuation de {lieu} : rendez-vous au point de rassemblement {rassemblement}. Suivez les consignes de la "
              "Protection civile.",
        "ar": "إخلاء {lieu}: توجّهوا إلى نقطة التجمع {rassemblement}. اتبعوا تعليمات الحماية المدنية.",
    },
    "site_ouvert": {
        "champs": ["site"],
        "fr": "Un site d'hébergement provisoire est ouvert : {site}. Les sinistrés peuvent s'y présenter.",
        "ar": "فُتح موقع للإيواء المؤقت: {site}. يمكن للمتضررين التوجه إليه.",
    },
    "route_fermee": {
        "champs": ["axe", "deviation"],
        "fr": "Route fermée : {axe}. Itinéraire conseillé : {deviation}.",
        "ar": "طريق مغلق: {axe}. المسار المنصوح به: {deviation}.",
    },
    "numero_utile": {
        "champs": ["service", "numero"],
        "fr": "Numéro utile pendant la crise : {service}, {numero}.",
        "ar": "رقم مفيد خلال الأزمة: {service}، {numero}.",
    },
    "retour_normale": {
        "champs": ["service", "lieu"],
        "fr": "Retour à la normale : {service} est rétabli à {lieu}.",
        "ar": "العودة إلى الوضع العادي: أُعيد {service} في {lieu}.",
    },
    "dementi": {
        "champs": ["rumeur", "information"],
        "fr": "Information officielle : l'information « {rumeur} » est fausse. {information}",
        "ar": "معلومة رسمية: الخبر « {rumeur} » خاطئ. {information}",
    },
}
CHAMPS_COMMUNIQUE = sorted({c for m in MODELES_COMMUNIQUE.values() for c in m["champs"]})

A_VALIDER, ENVOYE, REFUSE = "a_valider", "envoye", "refuse"
ETATS_COMMUNIQUE = (A_VALIDER, ENVOYE, REFUSE)
MOTIFS_REFUS_COMMUNIQUE: dict[str, str] = {
    "information_inexacte": "Information inexacte",
    "pas_encore_annoncable": "Pas encore annonçable",
    "a_reformuler": "À reformuler",
    "deja_annonce": "Déjà annoncé",
    "autre": "Autre motif",
}

# ---------------------------------------------------------------- axes (modules 2 et 8)

FERME, DEVIE, DEGAGE = "ferme", "devie", "degage"
ETATS_AXE = (FERME, DEVIE, DEGAGE)
# Consigne au citoyen, choisie dans une liste fermée selon l'état (choix de l'application).
CONSIGNES_AXE: dict[str, dict[str, str]] = {
    "eviter_axe": {"fr": "Évitez cet axe.", "ar": "تجنّبوا هذا المحور."},
    "suivre_deviation": {"fr": "Suivez la déviation indiquée.", "ar": "اتبعوا التحويلة المبيّنة."},
    "laisser_passage_secours": {"fr": "Laissez le passage aux secours.", "ar": "اتركوا الطريق للإسعافات."},
    "circulation_retablie": {"fr": "La circulation est rétablie, restez prudents.", "ar": "عادت حركة المرور، كونوا حذرين."},
}
CONSIGNES_PAR_ETAT: dict[str, tuple[str, ...]] = {
    FERME: ("eviter_axe", "laisser_passage_secours"),
    DEVIE: ("suivre_deviation", "laisser_passage_secours"),
    DEGAGE: ("circulation_retablie",),
}
POINTS_AXE_MAX = 50

# ---------------------------------------------------------------- rotations (module 12)

PREVUE, EN_ROUTE, ARRIVEE, ANNULEE = "prevue", "en_route", "arrivee", "annulee"
ETATS_ROTATION = (PREVUE, EN_ROUTE, ARRIVEE, ANNULEE)
ROTATIONS_OUVERTES = (PREVUE, EN_ROUTE)
MOTIFS_ANNULATION_ROTATION: dict[str, str] = {
    "plus_necessaire": "Plus nécessaire",
    "vehicule_indisponible": "Véhicule indisponible",
    "axe_coupe": "Axe coupé",
    "site_plein": "Site plein",
    "autre": "Autre motif",
}
PERSONNES_MAX = 2_000
VEHICULES_MAX = 200


def _now() -> datetime:
    return datetime.now(UTC)


class Communique(Base):
    __tablename__ = "communiques"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    exercice: Mapped[bool] = mapped_column(Boolean, default=False)
    modele_code: Mapped[str] = mapped_column(String(30))
    champs: Mapped[dict] = mapped_column(JSON, default=dict)
    texte_fr: Mapped[str] = mapped_column(Text)
    texte_ar: Mapped[str] = mapped_column(Text)
    sms: Mapped[bool] = mapped_column(Boolean, default=False)
    etat: Mapped[str] = mapped_column(String(12), default=A_VALIDER, index=True)
    redige_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    redacteur_fonction: Mapped[str] = mapped_column(String(200), default="")
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    decide_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    decide_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    motif_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    motif_precision: Mapped[str] = mapped_column(Text, default="")
    nb_citoyens: Mapped[int] = mapped_column(Integer, default=0)

    plan: Mapped[Plan] = relationship(lazy="joined")
    redige_par: Mapped[User] = relationship(foreign_keys=[redige_par_id], lazy="joined")

    @property
    def reference(self) -> str:
        return f"COM-{self.id:04d}"


class EtatAxe(Base):
    __tablename__ = "etats_axes"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    exercice: Mapped[bool] = mapped_column(Boolean, default=False)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    nom: Mapped[str] = mapped_column(String(CHAMP_MAX))
    # Tracé de l'axe sur la carte : liste de [latitude, longitude] (2 points au moins), saisi par le module.
    points: Mapped[list] = mapped_column(JSON, default=list)
    etat: Mapped[str] = mapped_column(String(10))
    deviation: Mapped[str] = mapped_column(String(CHAMP_MAX), default="")
    consigne_code: Mapped[str] = mapped_column(String(30))
    cree_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    maj_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    maj_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    maj_fonction: Mapped[str] = mapped_column(String(200), default="")

    plan: Mapped[Plan] = relationship(lazy="joined")
    module: Mapped[Module] = relationship(lazy="joined")


class RotationTransport(Base):
    __tablename__ = "rotations_transport"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    exercice: Mapped[bool] = mapped_column(Boolean, default=False)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites_hebergement.id"))
    evacuation_id: Mapped[int | None] = mapped_column(ForeignKey("evacuations.id", ondelete="SET NULL"), nullable=True)
    depart: Mapped[str] = mapped_column(String(CHAMP_MAX))
    personnes: Mapped[int] = mapped_column(Integer)
    vehicules: Mapped[int] = mapped_column(Integer)
    etat: Mapped[str] = mapped_column(String(10), default=PREVUE)
    cree_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    parti_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    arrive_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    annule_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    motif_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    motif_precision: Mapped[str] = mapped_column(Text, default="")

    plan: Mapped[Plan] = relationship(lazy="joined")

    @property
    def reference(self) -> str:
        return f"ROT-{self.id:04d}"


class EvacuationSite(Base):
    """Une évacuation décidée orientée vers un site ouvert du plan (module 7), avec le nombre de personnes attendues."""

    __tablename__ = "evacuations_sites"
    __table_args__ = (UniqueConstraint("evacuation_id", "site_id", name="uq_evacuation_site"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    evacuation_id: Mapped[int] = mapped_column(ForeignKey("evacuations.id", ondelete="CASCADE"), index=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites_hebergement.id"), index=True)
    personnes_prevues: Mapped[int] = mapped_column(Integer, default=0)
    lie_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    lie_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
