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
# Les mêmes consignes dites aux habitants (BV-03) : celles qui s'adressent aux services sont reformulées.
CONSIGNES_CITOYEN: dict[str, str] = {
    "point_regroupement": "Rejoignez le point de regroupement",
    "itineraire": "Suivez l'itinéraire indiqué par les forces de l'ordre",
    "vulnerables_dabord": "Aidez d'abord les personnes vulnérables (malades, âgées, enfants, handicapées)",
    "couper_gaz_electricite": "Coupez le gaz et l'électricité avant de partir",
    "hebergement_provisoire": "Si vous ne savez pas où aller, demandez un hébergement aux secours",
    "transport_sans_vehicule": "Si vous n'avez pas de véhicule, dites-le aux secours",
    "recensement": "Faites-vous recenser à l'arrivée",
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

# Module des secours (fiche 06, app/seed.py). Suite 11, tâche 84 : les modules prévenus d'une évacuation ne se
# choisissent plus ; ce sont tous les modules mobilisés sur le plan (plus de liste « par défaut »).
MODULE_SECOURS = 1

PRECISION_MAX = 1000
# Suite 10, tâche 70 : origine de la zone d'évacuation (zone_origine) et longueur maximale de la raison recopiée.
ORIGINES_ZONE = ("ia_gardee", "ia_modifiee", "ia_refusee", "regles_gardee", "regles_modifiee", "regles_refusee", "manuelle")
RAISON_ZONE_MAX = 2000
RAYON_MIN, RAYON_MAX = 50, 20_000

# L3 (11/12, EQ02-452) : types de catastrophe dont l'évacuation est décidée AU DÉCLENCHEMENT du plan (décision de
# l'utilisateur, ticket L3) : C1 (tout C1 : séismes et risques géologiques), C2 inondations, C4 feux de forêts, C5
# industriels et énergétiques, C6 radiologiques et nucléaires, C9 pollutions. Pour C3, C7, C8 et C10, pas d'évacuation
# d'office : l'autorité peut toujours en décider une à la main, pendant le plan. Choix de l'application, pas de la loi.
TYPES_EVACUATION_DECLENCHEMENT = frozenset({"C1", "C2", "C4", "C5", "C6", "C9"})

# L3 : « évacuation non faite » signalée par la Protection civile (PCO ou PCF) sur une évacuation en cours.
NON_FAITE, PAS_COMMENCEE = "non_faite", "pas_commencee"
NATURES_ANOMALIE: dict[str, str] = {
    NON_FAITE: "Évacuation non faite",
    PAS_COMMENCEE: "Évacuation pas commencée",
}
MOTIFS_ANOMALIE: dict[str, str] = {
    "refus_habitants": "Refus des habitants de partir",
    "acces_impossible": "Accès à la zone impossible",
    "moyens_insuffisants": "Moyens de transport ou d'encadrement insuffisants",
    "population_non_prevenue": "Population non prévenue",
    "autre": "Autre",
}
MOTIFS_TRAITEMENT_ANOMALIE: dict[str, str] = {
    "evacuation_relancee": "Évacuation relancée",
    "moyens_envoyes": "Moyens supplémentaires envoyés",
    "forces_ordre": "Forces de l'ordre sollicitées",
    "evacuation_faite": "Évacuation faite depuis",
    "autre": "Autre",
}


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
    # L3 : décidée par l'autorité dans le formulaire de déclenchement du plan (types de TYPES_EVACUATION_DECLENCHEMENT).
    au_declenchement: Mapped[bool] = mapped_column(Boolean, default=False)
    # Suite 10, tâche 70 : d'où vient la zone (proposition de l'IA ou des règles, gardée ou modifiée par l'autorité, ou
    # tracée à la main) et la raison écrite de la proposition, recopiée telle que l'autorité l'a vue. Vide : saisie
    # d'avant la tâche 70. L'autorité décide toujours seule (choix de l'application, OC-15).
    zone_origine: Mapped[str] = mapped_column(String(20), default="")
    zone_raison: Mapped[str] = mapped_column(Text, default="")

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
    anomalies: Mapped[list["AnomalieEvacuation"]] = relationship(
        back_populates="evacuation", lazy="selectin", order_by="AnomalieEvacuation.id", cascade="all, delete-orphan"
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


class AnomalieEvacuation(Base):
    """L3 : la Protection civile (PCO ou PCF) signale qu'une évacuation en cours n'est pas faite ou pas commencée.
    L'anomalie reste ouverte pour l'autorité (badge, son) jusqu'à ce qu'elle la marque « traitée » (motif prédéfini).
    Aucune détection automatique : c'est le pôle IA (EQ02-459)."""

    __tablename__ = "anomalies_evacuation"

    id: Mapped[int] = mapped_column(primary_key=True)
    evacuation_id: Mapped[int] = mapped_column(ForeignKey("evacuations.id", ondelete="CASCADE"), index=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id"), index=True)
    exercice: Mapped[bool] = mapped_column(Boolean, default=False)
    nature: Mapped[str] = mapped_column(String(20))
    motif_code: Mapped[str] = mapped_column(String(30))
    precision: Mapped[str] = mapped_column(Text, default="")
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    territoire_id: Mapped[int | None] = mapped_column(ForeignKey("territoires.id"), nullable=True)
    signalee_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    signalee_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    traitee_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    traitee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    traitement_motif_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    traitement_precision: Mapped[str] = mapped_column(Text, default="")

    evacuation: Mapped[Evacuation] = relationship(back_populates="anomalies")
    plan: Mapped[Plan] = relationship(lazy="joined")
    territoire: Mapped[Territoire | None] = relationship(lazy="joined")
    signalee_par: Mapped[User] = relationship(foreign_keys=[signalee_par_id], lazy="selectin")
    traitee_par: Mapped[User | None] = relationship(foreign_keys=[traitee_par_id], lazy="selectin")

    @property
    def reference(self) -> str:
        return f"ANO-{self.id:04d}"

    @property
    def ouverte(self) -> bool:
        return self.traitee_le is None


# ------------------------------------------------------------------ IA3 : anomalies d'évacuation (loi 24-04, art. 3)

# Décision AVIS_15_CHOIX.md (point 1, 10/12/2026) : à la mise en œuvre du plan, l'évacuation concerne
# les risques 1, 3, 5, 6, 8, 11, 13, 15, 17 et 18 de l'article 3 de la loi n° 24-04.
RISQUES_EVACUATION_LOI_24_04: dict[int, str] = {
    1: "Séismes",
    3: "Inondations",
    5: "Risques climatiques extrêmes",
    6: "Incendies de forêts",
    8: "Risques industriels et énergétiques",
    11: "Risques radiologiques et nucléaires",
    13: "Pollutions atmosphérique, marine et hydrique",
    15: "Catastrophes liées aux grands rassemblements",
    17: "Risques biotechnologiques",
    18: "Risques miniers",
}

CORRESPONDANCE_TYPE_RISQUES_24_04: dict[str, list[int]] = {
    "C1": [1],
    "C2": [3],
    "C3": [5],
    "C4": [6],
    "C5": [8, 18],
    "C6": [11],
    "C7": [],
    "C8": [],
    "C9": [13],
    "C10": [15],
}

ANOMALIE_NON_FAITE = "evacuation_non_faite"
ANOMALIE_MANQUANTE = "evacuation_manquante"
STATUT_ANOMALIE_SIGNALEE = "signalee"
STATUT_ANOMALIE_ACQUITTEE = "acquittee"

MOTIFS_EVACUATION_NON_FAITE: dict[str, str] = {
    "acces_bloque": "Accès à la zone bloqué ou impraticable",
    "moyens_insuffisants": "Moyens de transport ou de secours insuffisants",
    "refus_population": "Refus ou résistance d'une partie de la population",
    "hebergement_indisponible": "Site d'hébergement provisoire non prêt ou saturé",
    "danger_immediat": "Danger immédiat empêchant le déplacement sécurisé",
    "autre": "Autre",
}


class AnomalieEvacuationIA(Base):
    """Signalement IA d'une anomalie d'évacuation adressé au PCF concerné (IA3). À ne pas confondre avec `AnomalieEvacuation` (L3),
    signalée à la main par la Protection civile sur une évacuation en cours.

    Simple signalement, jamais d'action automatique (même principe que D35 / EQ02-387).
    """

    __tablename__ = "anomalies_evacuation_ia"
    __table_args__ = (Index("ix_anomalies_evacuation_ia_plan_statut", "plan_id", "statut"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    territoire_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"))
    # evacuation_non_faite | evacuation_manquante
    type_anomalie: Mapped[str] = mapped_column(String(30))
    # haute | moyenne
    gravite: Mapped[str] = mapped_column(String(12), default="haute")
    # signalee | acquittee
    statut: Mapped[str] = mapped_column(String(16), default=STATUT_ANOMALIE_SIGNALEE)
    exercice: Mapped[bool] = mapped_column(Boolean, default=False)

    motif_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    precision: Mapped[str] = mapped_column(Text, default="")
    raison: Mapped[str] = mapped_column(Text)
    recommandation_humaine: Mapped[str] = mapped_column(Text, default="")
    risques_loi_24_04: Mapped[list] = mapped_column(JSON, default=list)
    sources: Mapped[list] = mapped_column(JSON, default=list)

    declaree_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    signalee_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    acquittee_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    acquittee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    destinataires_notifies: Mapped[int] = mapped_column(Integer, default=0)

    plan: Mapped[Plan] = relationship(lazy="joined")
    territoire: Mapped[Territoire] = relationship(lazy="joined")
    declaree_par: Mapped[User | None] = relationship(foreign_keys=[declaree_par_id], lazy="selectin")
    acquittee_par: Mapped[User | None] = relationship(foreign_keys=[acquittee_par_id], lazy="selectin")

    @property
    def reference(self) -> str:
        return f"ANO-EVA-{self.id:04d}"
