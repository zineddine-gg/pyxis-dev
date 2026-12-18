"""Suite 9, tâche 67b : outils métier des modules 6, 9, 11, 5, 3 et 13 (champs vides remplis par le module).

Chaque outil est un choix de l'application, à écrire dans un futur ordre de changement (OC). Aucune donnée n'est
pré-remplie : secteurs, points, établissements et lieux sont saisis par le module pendant le plan.

- Modules 6, 9 et 11 : état d'un réseau par secteur (électricité et gaz : module 6 ; eau : module 9 ;
  télécommunications : module 11). Pour l'eau, la qualité est reliée à la consigne au citoyen (liste fermée).
- Modules 5 et 9 : points de distribution placés sur la carte (eau : modules 5 et 9 ; vivres et produits non
  alimentaires : module 5), ouverts ou fermés, avec le nombre de personnes servies.
- Module 3 : places à l'hôpital et évacuations sanitaires, en chiffres seulement : aucun nom, aucune donnée de santé
  d'une personne (loi 18-07 sur la protection des données personnelles).
- Module 13 : recensement des dégâts (catégorie, gravité, nombre, coût estimé) et rapport du module remis à l'autorité.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.organismes.models import Module
from app.modules.plans.models import Plan

MODULE_SANTE = 3
MODULE_SOLIDARITE = 5
MODULE_ENERGIE = 6
MODULE_EAU = 9
MODULE_TELECOM = 11
MODULE_DEGATS = 13

# ---------------------------------------------------------------- réseaux (modules 6, 9, 11)

# Réseau → module qui en tient l'état (choix de l'application, d'après les missions des modules du canevas).
RESEAUX: dict[str, dict] = {
    "electricite": {"module": MODULE_ENERGIE, "fr": "Électricité", "ar": "الكهرباء"},
    "gaz": {"module": MODULE_ENERGIE, "fr": "Gaz", "ar": "الغاز"},
    "eau": {"module": MODULE_EAU, "fr": "Eau potable", "ar": "الماء الشروب"},
    "telecom": {"module": MODULE_TELECOM, "fr": "Télécommunications", "ar": "المواصلات السلكية واللاسلكية"},
}
MODULES_RESEAUX = (MODULE_ENERGIE, MODULE_EAU, MODULE_TELECOM)

NORMAL, PERTURBE, COUPE = "normal", "perturbe", "coupe"
ETATS_RESEAU = (NORMAL, PERTURBE, COUPE)

# Qualité de l'eau → consigne au citoyen (liste fermée, choix de l'application). « potable » n'a pas de consigne.
POTABLE, A_BOUILLIR, NON_POTABLE = "potable", "a_bouillir", "non_potable"
QUALITES_EAU = (POTABLE, A_BOUILLIR, NON_POTABLE)
CONSIGNES_EAU: dict[str, dict[str, str]] = {
    A_BOUILLIR: {
        "fr": "Faites bouillir l'eau du robinet avant de la boire ou de cuisiner.",
        "ar": "اغلوا ماء الحنفية قبل شربه أو الطبخ به.",
    },
    NON_POTABLE: {
        "fr": "Ne buvez pas l'eau du robinet : utilisez l'eau des points de distribution.",
        "ar": "لا تشربوا ماء الحنفية: استعملوا ماء نقاط التوزيع.",
    },
}

# ---------------------------------------------------------------- distribution (modules 5 et 9)

NATURES_DISTRIBUTION: dict[str, dict] = {
    "eau": {"modules": (MODULE_SOLIDARITE, MODULE_EAU), "fr": "Eau", "ar": "الماء"},
    "vivres": {"modules": (MODULE_SOLIDARITE,), "fr": "Vivres", "ar": "المواد الغذائية"},
    "non_alimentaire": {"modules": (MODULE_SOLIDARITE,), "fr": "Produits non alimentaires", "ar": "مواد غير غذائية"},
}
MODULES_DISTRIBUTION = (MODULE_SOLIDARITE, MODULE_EAU)
PERSONNES_SERVIES_MAX = 1_000_000

# ---------------------------------------------------------------- santé (module 3), en chiffres seulement

LITS_MAX = 10_000
BLESSES_MAX = 500
EVAC_EN_ROUTE, EVAC_ARRIVEE = "en_route", "arrivee"

# ---------------------------------------------------------------- dégâts (module 13)

CATEGORIES_DEGATS: dict[str, dict[str, str]] = {
    "habitations": {"fr": "Habitations", "ar": "السكنات"},
    "batiments_publics": {"fr": "Bâtiments publics", "ar": "المباني العمومية"},
    "routes_ouvrages": {"fr": "Routes et ouvrages d'art", "ar": "الطرق والمنشآت الفنية"},
    "reseaux": {"fr": "Réseaux (électricité, gaz, eau, télécommunications)", "ar": "الشبكات (كهرباء، غاز، ماء، اتصالات)"},
    "agriculture": {"fr": "Agriculture et élevage", "ar": "الفلاحة وتربية المواشي"},
    "commerces": {"fr": "Commerces et entreprises", "ar": "المحلات والمؤسسات"},
}
GRAVITES_DEGATS: dict[str, dict[str, str]] = {
    "legers": {"fr": "Dégâts légers", "ar": "أضرار طفيفة"},
    "moyens": {"fr": "Dégâts moyens", "ar": "أضرار متوسطة"},
    "graves": {"fr": "Dégâts graves", "ar": "أضرار جسيمة"},
    "detruit": {"fr": "Détruit", "ar": "مدمر"},
}
NOMBRE_DEGATS_MAX = 1_000_000
COUT_MAX = 10**13  # dinars


def _now() -> datetime:
    return datetime.now(UTC)


class EtatReseau(Base):
    """État d'un réseau dans un secteur du plan, tenu par le module du réseau (un seul état par réseau et secteur)."""

    __tablename__ = "etats_reseaux"
    __table_args__ = (UniqueConstraint("plan_id", "reseau", "secteur", name="uq_etat_reseau_secteur"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    exercice: Mapped[bool] = mapped_column(Boolean, default=False)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    reseau: Mapped[str] = mapped_column(String(20))
    secteur: Mapped[str] = mapped_column(String(200))
    etat: Mapped[str] = mapped_column(String(10))
    # Eau seulement : qualité, reliée à la consigne au citoyen ; vide pour les autres réseaux.
    qualite: Mapped[str | None] = mapped_column(String(15), nullable=True)
    foyers_touches: Mapped[int | None] = mapped_column(Integer, nullable=True)
    maj_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    maj_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    maj_fonction: Mapped[str] = mapped_column(String(200), default="")

    plan: Mapped[Plan] = relationship(lazy="joined")
    module: Mapped[Module] = relationship(lazy="joined")


class PointDistribution(Base):
    __tablename__ = "points_distribution"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    exercice: Mapped[bool] = mapped_column(Boolean, default=False)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    nom: Mapped[str] = mapped_column(String(200))
    nature: Mapped[str] = mapped_column(String(20))
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    ouvert: Mapped[bool] = mapped_column(Boolean, default=True)
    personnes_servies: Mapped[int] = mapped_column(Integer, default=0)
    cree_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    maj_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    maj_fonction: Mapped[str] = mapped_column(String(200), default="")

    plan: Mapped[Plan] = relationship(lazy="joined")
    module: Mapped[Module] = relationship(lazy="joined")


class PlacesHopital(Base):
    """Places d'un établissement de santé pendant le plan (module 3) : des nombres, aucun nom de patient."""

    __tablename__ = "places_hopital"
    __table_args__ = (UniqueConstraint("plan_id", "etablissement", name="uq_places_hopital"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    exercice: Mapped[bool] = mapped_column(Boolean, default=False)
    etablissement: Mapped[str] = mapped_column(String(200))
    lits_total: Mapped[int] = mapped_column(Integer)
    lits_libres: Mapped[int] = mapped_column(Integer)
    maj_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    maj_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    maj_fonction: Mapped[str] = mapped_column(String(200), default="")


class EvacuationSanitaire(Base):
    """Évacuation sanitaire vers un établissement (module 3) : un lieu de départ et un nombre de blessés, sans nom."""

    __tablename__ = "evacuations_sanitaires"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    exercice: Mapped[bool] = mapped_column(Boolean, default=False)
    hopital_id: Mapped[int] = mapped_column(ForeignKey("places_hopital.id", ondelete="CASCADE"), index=True)
    depart: Mapped[str] = mapped_column(String(200))
    blesses: Mapped[int] = mapped_column(Integer)
    etat: Mapped[str] = mapped_column(String(10), default=EVAC_EN_ROUTE)
    cree_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    arrive_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    hopital: Mapped[PlacesHopital] = relationship(lazy="joined")

    @property
    def reference(self) -> str:
        return f"EVS-{self.id:04d}"


class Degat(Base):
    """Une ligne du recensement des dégâts (module 13) : lieu, catégorie, gravité, nombre, coût estimé."""

    __tablename__ = "recensement_degats"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    exercice: Mapped[bool] = mapped_column(Boolean, default=False)
    lieu: Mapped[str] = mapped_column(String(200))
    categorie: Mapped[str] = mapped_column(String(30))
    gravite: Mapped[str] = mapped_column(String(15))
    nombre: Mapped[int] = mapped_column(Integer)
    cout_estime: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    cree_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    maj_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    maj_fonction: Mapped[str] = mapped_column(String(200), default="")


class RapportDegats(Base):
    """Rapport du module 13 remis à l'autorité : copie des totaux au moment de la remise et observation dictée."""

    __tablename__ = "rapports_degats"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    exercice: Mapped[bool] = mapped_column(Boolean, default=False)
    totaux: Mapped[dict] = mapped_column(JSON, default=dict)
    observation: Mapped[str] = mapped_column(Text, default="")
    remis_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    remis_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    remis_fonction: Mapped[str] = mapped_column(String(200), default="")

    @property
    def reference(self) -> str:
        return f"RDG-{self.id:04d}"
