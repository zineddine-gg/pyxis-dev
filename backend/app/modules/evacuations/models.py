"""Décisions d'évacuation pendant un plan déclenché (OC-12 C2, D28, BF42, RG-O44).

AUCUN TEXTE ne dit qui décide une évacuation : le mot n'apparaît que dans le nom du module 1 « Secours, sauvetage et
évacuation » (décret 19-59, art. 43). La direction des secours est au PCF (art. 29 et 36), le terrain au PCO de la
Protection civile (art. 31 et 38). Tout ce circuit est donc un CHOIX DE L'APPLICATION (point à confirmer n° 3 de
l'OC-12) : le PCO de la Protection civile propose, l'autorité du plan (président de l'APC ou wali, directeur du PCF)
décide ou refuse ; elle peut aussi décider directement ; elle lève l'évacuation quand le danger est passé.

Listes prédéfinies (motifs, consignes, motifs de refus et de levée) : choix de l'application, pas des textes ; « autre »
exige une précision dictée. Libellés français (notifications, journal, main courante) ; l'écran a ses propres textes.
"""

from datetime import UTC, datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.organismes.models import Module
from app.modules.plans.models import Plan
from app.modules.risques.models import ZoneRisque
from app.modules.territoires.models import Territoire

# États : proposée par la Protection civile, puis décidée ou refusée par l'autorité (ou retirée par son auteur) ;
# une évacuation décidée est levée par l'autorité, ou avec le plan.
PROPOSEE, DECIDEE, REFUSEE, LEVEE, RETIREE = "proposee", "decidee", "refusee", "levee", "retiree"
ETATS_EVACUATION = {
    PROPOSEE: "Proposée par la Protection civile",
    DECIDEE: "Décidée",
    REFUSEE: "Refusée",
    LEVEE: "Levée",
    RETIREE: "Proposition retirée",
}

MOTIFS_EVACUATION: dict[str, str] = {
    "montee_eaux": "Montée des eaux",
    "front_feu": "Front de feu qui approche",
    "effondrement": "Risque d'effondrement",
    "fuite_gaz": "Fuite de gaz ou de produit dangereux",
    "glissement_terrain": "Glissement de terrain",
    "repliques": "Répliques sismiques",
    "autre": "Autre",
}
CONSIGNES_EVACUATION: dict[str, str] = {
    "point_regroupement": "Rejoindre le point de regroupement",
    "itineraire": "Suivre l'itinéraire indiqué par les forces de l'ordre",
    "vulnerables_dabord": "Évacuer d'abord les personnes vulnérables (malades, âgées, enfants, handicapées)",
    "couper_gaz_electricite": "Couper le gaz et l'électricité avant de partir",
    "hebergement_provisoire": "Orienter les sinistrés vers l'hébergement provisoire",
    "transport_sans_vehicule": "Transporter les personnes sans véhicule",
    "recensement": "Recenser les personnes évacuées à l'arrivée",
}
MOTIFS_REFUS: dict[str, str] = {
    "danger_maitrise": "Danger maîtrisé sur place",
    "mise_a_l_abri": "Mise à l'abri sur place préférable",
    "zone_a_preciser": "Zone à préciser",
    "accueil_insuffisant": "Capacité d'accueil insuffisante pour l'instant",
    "autre": "Autre",
}
MOTIFS_LEVEE: dict[str, str] = {
    "danger_ecarte": "Danger écarté",
    "zone_securisee": "Zone sécurisée",
    "retour_autorise": "Retour des habitants autorisé",
    "autre": "Autre",
}
# Levée automatique avec le plan (pas un motif proposé à l'écran).
LEVEE_AVEC_PLAN = "plan_leve"
MOTIFS_LEVEE_TOUS = {**MOTIFS_LEVEE, LEVEE_AVEC_PLAN: "Plan levé"}

# Modules prévenus par défaut : secours (1), sécurité (2), hébergement provisoire (7), transport (12) ; la santé (3) si
# elle est mobilisée sur le plan. Numéros de la fiche 06 (app/seed.py). Le module 1 l'est toujours : l'évacuation est
# sa mission (nom du module, décret 19-59, art. 43). Choix de l'application.
MODULE_SECOURS = 1
MODULES_PAR_DEFAUT = (1, 2, 7, 12)
MODULE_SANTE = 3

PRECISION_MAX = 1000
RAYON_MIN, RAYON_MAX = 50, 20_000


def _now() -> datetime:
    return datetime.now(UTC)


class Evacuation(Base):
    """Une évacuation : zone (zone du référentiel ou cercle), motif, consignes, modules prévenus, et chaque étape (qui,
    quand). Jamais supprimée."""

    __tablename__ = "evacuations"
    __table_args__ = (Index("ix_evacuations_plan_etat", "plan_id", "etat"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    # Territoire où se trouve la zone évacuée : la commune du plan, ou pour un plan de wilaya la commune choisie (ou le
    # territoire de la zone du référentiel).
    territoire_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"))
    etat: Mapped[str] = mapped_column(String(10), default=PROPOSEE)
    exercice: Mapped[bool] = mapped_column(Boolean, default=False)
    # Zone : une zone du référentiel (zones_risque), ou un cercle tracé sur la carte. Le libellé et l'emprise sont
    # recopiés : l'évacuation reste lisible si la zone change ensuite.
    zone_id: Mapped[int | None] = mapped_column(ForeignKey("zones_risque.id", ondelete="SET NULL"), nullable=True)
    zone_libelle: Mapped[str] = mapped_column(String(150), default="")
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    rayon_m: Mapped[int | None] = mapped_column(Integer, nullable=True)
    motif_code: Mapped[str] = mapped_column(String(30))
    precision: Mapped[str] = mapped_column(Text, default="")
    consignes: Mapped[list] = mapped_column(JSON, default=list)
    consigne_precision: Mapped[str] = mapped_column(Text, default="")
    # Numéros des modules prévenus (proposés par la Protection civile, arrêtés par l'autorité).
    modules: Mapped[list] = mapped_column(JSON, default=list)

    proposee_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    proposee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decidee_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    decidee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    refusee_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    refusee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    refus_motif_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    refus_precision: Mapped[str] = mapped_column(Text, default="")
    levee_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    levee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    levee_motif_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    levee_precision: Mapped[str] = mapped_column(Text, default="")
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    plan: Mapped[Plan] = relationship(lazy="joined")
    territoire: Mapped[Territoire] = relationship(lazy="joined")
    zone: Mapped[ZoneRisque | None] = relationship(lazy="selectin")
    proposee_par: Mapped[User | None] = relationship(foreign_keys=[proposee_par_id], lazy="selectin")
    decidee_par: Mapped[User | None] = relationship(foreign_keys=[decidee_par_id], lazy="selectin")
    refusee_par: Mapped[User | None] = relationship(foreign_keys=[refusee_par_id], lazy="selectin")
    levee_par: Mapped[User | None] = relationship(foreign_keys=[levee_par_id], lazy="selectin")
    accuses: Mapped[list["AccuseEvacuation"]] = relationship(
        back_populates="evacuation", lazy="selectin", order_by="AccuseEvacuation.id", cascade="all, delete-orphan"
    )

    @property
    def reference(self) -> str:
        return f"EVA-{self.id:04d}"

    @property
    def en_cours(self) -> bool:
        return self.etat == DECIDEE


class AccuseEvacuation(Base):
    """Accusé de réception d'une évacuation décidée par un module prévenu, pour un territoire (le premier PCO ou PCF
    du module sur ce territoire qui l'accuse)."""

    __tablename__ = "evacuation_accuses"
    __table_args__ = (
        Index("uq_evacuation_accuse", "evacuation_id", "module_id", "territoire_id", unique=True),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    evacuation_id: Mapped[int] = mapped_column(ForeignKey("evacuations.id", ondelete="CASCADE"), index=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    territoire_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"))
    par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    evacuation: Mapped[Evacuation] = relationship(back_populates="accuses")
    module: Mapped[Module] = relationship(lazy="joined")
    territoire: Mapped[Territoire] = relationship(lazy="joined")
    par: Mapped[User] = relationship(lazy="joined")
