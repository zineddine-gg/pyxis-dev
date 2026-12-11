"""Zones à risque d'une commune ou d'une wilaya (D15 ; canevas ORSEC communal, fiches 01.ب et 11-01.ا :
cartes thématiques de répartition des risques, risques partagés avec les communes voisines).

Une zone a un type (catégories C1 à C10 de la fiche 02), un niveau, une emprise (centre et rayon, ou tout
le territoire) et au moins une source. Le secrétaire général de la commune ou de la wilaya les tient à jour ;
tous les comptes les consultent. Une zone n'est jamais supprimée : elle est retirée avec un motif.

OC-12 C3 (D29) : la Protection civile surveille les zones dangereuses. Chaque zone porte un état de surveillance
(normale, surveillée, interdite) posé par le PCO de la Protection civile, et l'historique de ses changements
(`ChangementEtatZone`). Choix de l'application : aucun texte ne décrit cet état ni ce circuit.
"""

from datetime import UTC, datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.territoires.models import Territoire

NIVEAUX_RISQUE = {"faible": "Faible", "moyen": "Moyen", "eleve": "Élevé"}
# OC-12 C3 (D29) : état de surveillance d'une zone par la Protection civile (« normale » par défaut).
ETAT_NORMALE, ETAT_SURVEILLEE, ETAT_INTERDITE = "normale", "surveillee", "interdite"
ETATS_SURVEILLANCE = {
    ETAT_NORMALE: "Normale",
    ETAT_SURVEILLEE: "Surveillée",
    ETAT_INTERDITE: "Interdite d'accès",
}
MOTIF_ETAT_MAX = 1000
PRECISION_ETAT_MAX = 1000
ETATS_ACTIFS = {ETAT_SURVEILLEE, ETAT_INTERDITE}

# Motifs prédéfinis d'un changement d'état (choix de l'application, pas des textes) : libellé français (notifications,
# journal) et états vers lesquels le motif est permis. « autre » exige une précision ; les autres l'acceptent en option.
MOTIFS_ETAT_ZONE: dict[str, tuple[str, frozenset[str]]] = {
    "vigilance_meteo": ("Vigilance ou bulletin météo spécial", frozenset(ETATS_ACTIFS)),
    "alertes_recues": ("Alertes des citoyens reçues dans la zone", frozenset(ETATS_ACTIFS)),
    "degats_constates": ("Dégâts constatés sur place", frozenset(ETATS_ACTIFS)),
    "risque_aggravation": ("Risque d'aggravation", frozenset(ETATS_ACTIFS)),
    "danger_immediat": ("Danger immédiat pour les personnes", frozenset({ETAT_INTERDITE})),
    "operations_secours": ("Opérations de secours en cours", frozenset({ETAT_INTERDITE})),
    "danger_reduit": ("Danger réduit : accès rouvert sous surveillance", frozenset({ETAT_SURVEILLEE})),
    "danger_ecarte": ("Danger écarté", frozenset({ETAT_NORMALE})),
    "fin_vigilance": ("Fin de la vigilance météo", frozenset({ETAT_NORMALE})),
    "evaluation_favorable": ("Évaluation sur place favorable", frozenset({ETAT_NORMALE})),
    "autre": ("Autre", frozenset(ETATS_SURVEILLANCE)),
}

# Missions de surveillance confiées par un PCO à ses agents (choix de l'application) : libellé et états de zone où la
# mission est permise (on n'interdit l'accès qu'à une zone interdite).
MISSIONS_ZONE: dict[str, tuple[str, frozenset[str]]] = {
    "surveiller": ("Surveiller la zone", frozenset(ETATS_ACTIFS)),
    "interdire_acces": ("Interdire l'accès", frozenset({ETAT_INTERDITE})),
    "evaluer_degats": ("Évaluer les dégâts", frozenset(ETATS_ACTIFS)),
    "signaler_evolution": ("Signaler l'évolution", frozenset(ETATS_ACTIFS)),
}
# Constats prédéfinis du compte rendu d'un agent (la précision dictée s'y ajoute).
CONSTATS_MISSION_ZONE: dict[str, str] = {
    "ras": "Rien à signaler",
    "stable": "Situation stable",
    "aggravation": "Situation qui s'aggrave",
    "amelioration": "Situation qui s'améliore",
    "acces_boucle": "Accès bouclé",
    "personnes_presentes": "Personnes présentes dans la zone",
    "degats": "Dégâts constatés",
}
# a_faire → en_cours → faite ; annulee : la zone est revenue à l'état normal avant la fin.
ETATS_MISSION_ZONE = ("a_faire", "en_cours", "faite")
ETAT_MISSION_ANNULEE = "annulee"
ETATS_MISSION_OUVERTS = ("a_faire", "en_cours")
CONSIGNE_MISSION_MAX = 1000
COMPTE_RENDU_MISSION_MAX = 2000
AGENTS_PAR_ENVOI_MAX = 20

# OC-12 C4 (D30) : faire respecter une zone interdite est confié au module 2 « Sécurité et ordre public » de chaque
# territoire concerné (choix de l'application : aucun texte ne prévoit d'interdiction d'accès pendant une catastrophe).
# a_prendre → prise (le PCO du module 2 l'a prise en charge, avec ses mesures) → levee (la zone n'est plus interdite).
CHARGE_A_PRENDRE, CHARGE_PRISE, CHARGE_LEVEE = "a_prendre", "prise", "levee"
ETATS_CHARGE = {CHARGE_A_PRENDRE: "Interdiction demandée", CHARGE_PRISE: "Accès fermé par le module 2", CHARGE_LEVEE: "Levée"}
CHARGES_OUVERTES = (CHARGE_A_PRENDRE, CHARGE_PRISE)
LIBELLE_CHARGE = "Faire respecter l'interdiction d'accès"
# Mesures prédéfinies que le PCO du module 2 déclare en prenant la charge (la précision dictée s'y ajoute).
MESURES_INTERDICTION: dict[str, str] = {
    "barrages_acces": "Barrages aux accès de la zone",
    "patrouilles": "Patrouilles autour de la zone",
    "signalisation": "Signalisation et rubalise posées",
    "deviation": "Circulation déviée",
    "eloignement_public": "Curieux et passants éloignés",
    "passage_secours": "Passage réservé aux secours",
}
PRECISION_CHARGE_MAX = 1000


def _now() -> datetime:
    return datetime.now(UTC)


class ZoneRisque(Base):
    __tablename__ = "zones_risque"

    id: Mapped[int] = mapped_column(primary_key=True)
    territoire_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"), index=True)
    type_code: Mapped[str] = mapped_column(String(4), index=True)
    libelle: Mapped[str] = mapped_column(String(120))
    niveau: Mapped[str] = mapped_column(String(8), default="moyen")
    description: Mapped[str] = mapped_column(Text, default="")
    # Emprise : un cercle (centre, rayon en mètres) ; vide = tout le territoire (ex. zone sismique).
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    rayon_m: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Communes concernées (risque partagé avec les communes voisines).
    communes: Mapped[list] = mapped_column(JSON, default=list)
    # Sources : [{titre, url}] ; au moins une.
    sources: Mapped[list] = mapped_column(JSON, default=list)
    # Zone du référentiel (recherche documentaire) ou saisie par un secrétaire général.
    reference: Mapped[bool] = mapped_column(Boolean, default=False)
    actif: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    motif_retrait: Mapped[str | None] = mapped_column(Text, nullable=True)
    cree_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    modifie_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)
    # OC-12 C3 (D29) : état de surveillance posé par la Protection civile, son motif, qui et quand. Colonnes ajoutées
    # aux bases existantes par `_ADDED_COLUMNS` (sans index, comme les autres colonnes ajoutées).
    etat_surveillance: Mapped[str] = mapped_column(String(12), default=ETAT_NORMALE)
    etat_motif: Mapped[str | None] = mapped_column(Text, nullable=True)
    etat_modifie_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    etat_modifie_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    # Motif prédéfini du dernier changement (`MOTIFS_ETAT_ZONE`) et sa précision dictée ; `etat_motif` garde le texte
    # complet (libellé et précision). Vides pour un changement d'avant les motifs prédéfinis.
    etat_motif_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    etat_precision: Mapped[str | None] = mapped_column(Text, nullable=True)

    territoire: Mapped[Territoire] = relationship(lazy="joined")
    cree_par: Mapped[User | None] = relationship(foreign_keys=[cree_par_id], lazy="joined")
    etat_modifie_par: Mapped[User | None] = relationship(foreign_keys=[etat_modifie_par_id], lazy="joined")


class ChangementEtatZone(Base):
    """Un changement d'état de surveillance d'une zone (OC-12 C3, D29) ; jamais modifié ni supprimé."""

    __tablename__ = "changements_etat_zone"

    id: Mapped[int] = mapped_column(primary_key=True)
    zone_id: Mapped[int] = mapped_column(ForeignKey("zones_risque.id", ondelete="CASCADE"), index=True)
    ancien_etat: Mapped[str] = mapped_column(String(12))
    nouvel_etat: Mapped[str] = mapped_column(String(12))
    motif: Mapped[str] = mapped_column(Text)
    auteur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    # Motif prédéfini et précision dictée (vides pour un changement d'avant les motifs prédéfinis).
    motif_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    precision: Mapped[str | None] = mapped_column(Text, nullable=True)

    auteur: Mapped[User] = relationship(lazy="joined")


class MissionZone(Base):
    """Mission de surveillance d'une zone confiée par un PCO à un de ses agents (une ligne par agent).

    Choix de l'application (aucun texte) : mission prédéfinie (`MISSIONS_ZONE`) et consigne dictée ; l'agent la passe
    en cours puis faite, avec un compte rendu (constat prédéfini et précision dictée). Elle est annulée si la zone
    revient à l'état normal avant la fin."""

    __tablename__ = "missions_zone"

    id: Mapped[int] = mapped_column(primary_key=True)
    zone_id: Mapped[int] = mapped_column(ForeignKey("zones_risque.id", ondelete="CASCADE"), index=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    emetteur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    agent_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"), index=True)
    code: Mapped[str] = mapped_column(String(30))
    consigne: Mapped[str | None] = mapped_column(Text, nullable=True)
    etat: Mapped[str] = mapped_column(String(12), default="a_faire")
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    etat_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    constat: Mapped[str | None] = mapped_column(String(30), nullable=True)
    compte_rendu: Mapped[str | None] = mapped_column(Text, nullable=True)
    compte_rendu_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    zone: Mapped[ZoneRisque] = relationship(lazy="joined")
    emetteur: Mapped[User] = relationship(foreign_keys=[emetteur_id], lazy="joined")
    agent: Mapped[User] = relationship(foreign_keys=[agent_id], lazy="joined")

    @property
    def ouverte(self) -> bool:
        return self.etat in ETATS_MISSION_OUVERTS


class ChargeInterdiction(Base):
    """OC-12 C4 (D30) : « Faire respecter l'interdiction d'accès » confié au module 2 d'un territoire concerné par une
    zone interdite (une ligne par territoire et par interdiction). Choix de l'application (aucun texte) : créée quand la
    zone devient interdite, prise en charge par le PCO du module 2 avec des mesures prédéfinies, levée quand la zone
    n'est plus interdite ; relancée si personne ne la prend (`relance_le`, puis `retard_le`)."""

    __tablename__ = "charges_interdiction"

    id: Mapped[int] = mapped_column(primary_key=True)
    zone_id: Mapped[int] = mapped_column(ForeignKey("zones_risque.id", ondelete="CASCADE"), index=True)
    territoire_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"), index=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    etat: Mapped[str] = mapped_column(String(12), default=CHARGE_A_PRENDRE, index=True)
    changement_id: Mapped[int | None] = mapped_column(ForeignKey("changements_etat_zone.id"), nullable=True)
    confiee_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    prise_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    prise_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    mesures: Mapped[list] = mapped_column(JSON, default=list)
    precision: Mapped[str | None] = mapped_column(Text, nullable=True)
    mesures_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    relance_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retard_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    levee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    levee_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    # Nouvel état de la zone à la levée (surveillée ou normale).
    levee_etat: Mapped[str | None] = mapped_column(String(12), nullable=True)
    # Retour du test du 06/12 : la Protection civile DEMANDE l'interdiction (motif prédéfini), le module 2 ferme
    # l'accès ; la Protection civile peut ensuite demander la levée (le module 2 lève).
    motif_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    motif: Mapped[str | None] = mapped_column(Text, nullable=True)
    levee_demandee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    levee_demandee_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    levee_demandee_motif: Mapped[str | None] = mapped_column(Text, nullable=True)

    zone: Mapped[ZoneRisque] = relationship(lazy="joined")
    territoire: Mapped[Territoire] = relationship(lazy="joined")
    confiee_par: Mapped[User] = relationship(foreign_keys=[confiee_par_id], lazy="joined")
    prise_par: Mapped[User | None] = relationship(foreign_keys=[prise_par_id], lazy="joined")

    @property
    def ouverte(self) -> bool:
        return self.etat in CHARGES_OUVERTES
