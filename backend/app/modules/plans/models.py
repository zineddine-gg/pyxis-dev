"""Chaîne du plan ORSEC (OC-04) : demandes de déclenchement, plans, modules mobilisés, mises en alerte,
participations des agents et paramètres.

Remplace les « plans ORSEC » et « activations » du sprint 2 (tables plans_orsec et activations,
gardées en base sans être supprimées).
"""

from datetime import UTC, datetime
import enum
from typing import Any

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, text
from sqlalchemy.orm import Mapped, backref, mapped_column, relationship

from app.core.database import Base, SafeGeometry
from app.modules.auth.models import User
from app.modules.designations.models import Periode
from app.modules.interventions.models import Intervention
from app.modules.organismes.models import Module, TypeCatastrophe
from app.modules.territoires.models import Territoire

ORIGINES = {
    "hors_controle": "Situation hors de contrôle",
    "demande_apc": "Demande du président de l'APC",
    "demande_wali": "Demande du wali",
    # Retirée au sprint 3 (décret n° 19-59 : pas de proposition automatique) ; libellé gardé pour l'historique.
    "proposition_auto": "Proposition de la plateforme (retirée)",
}
NIVEAU_LIBELLE = {"commune": "communal", "wilaya": "de wilaya", "national": "national"}


def _now() -> datetime:
    return datetime.now(UTC)


class Parametres(Base):
    """Une seule ligne (id = 1), modifiable par l'administrateur."""

    __tablename__ = "parametres"

    id: Mapped[int] = mapped_column(primary_key=True)
    delai_relance_minutes: Mapped[int] = mapped_column(Integer, default=15)
    # Colonnes gardées pour ne rien perdre ; l'escalade automatique est retirée (sprint 3, EQ02-144).
    seuil_escalade_wilaya: Mapped[int] = mapped_column(Integer, default=2)
    seuil_escalade_national: Mapped[int] = mapped_column(Integer, default=2)
    # OC-13 C1 (D37) : intervalle attendu entre deux points de situation de la Protection civile en phase d'urgence.
    point_situation_minutes: Mapped[int] = mapped_column(Integer, default=30)
    # OC-13 C3 (D39) : délai au-delà duquel un renfort sans réponse est relancé (« immédiat », puis les autres).
    relance_renfort_immediat_minutes: Mapped[int] = mapped_column(Integer, default=5)
    relance_renfort_minutes: Mapped[int] = mapped_column(Integer, default=15)
    # OC-12 C4 (D30) : délai avant la relance d'une zone interdite que le module 2 n'a pas prise en charge (le retard
    # est signalé au double de ce délai).
    relance_interdiction_minutes: Mapped[int] = mapped_column(Integer, default=10)
    # OC-13 C7 (D43) : délai au-delà duquel un compte rendu de module non remis est rappelé à son PCF (puis, au double,
    # signalé à l'autorité du plan) et délai au-delà duquel un agent appelé sans réponse est signalé au PCO de son
    # module. Valeurs par défaut : choix de l'application (aucun texte ne fixe de délai).
    rappel_compte_rendu_minutes: Mapped[int] = mapped_column(Integer, default=360)
    appel_sans_reponse_minutes: Mapped[int] = mapped_column(Integer, default=15)
    # OC-13 C5 (D41) : intervalle des points de situation envoyés au niveau supérieur (wali pour un plan communal,
    # ministre pour un plan de wilaya), en plus de celui envoyé à chaque changement de phase. 6 h par défaut : point à
    # confirmer n° 5 de l'OC-13 (le décret 19-59 dit « régulièrement », art. 37, sans fixer de fréquence).
    point_superieur_minutes: Mapped[int] = mapped_column(Integer, default=360)
    # L1 (11/12) : délais selon la gravité du plan et sa phase (choix de l'OC-13, voir plans/delais.py). Les deux
    # colonnes ci-dessus restent le délai de l'urgence « normale » ; celles-ci donnent l'urgence critique et le
    # relèvement (qui prime sur la gravité).
    point_situation_critique_minutes: Mapped[int] = mapped_column(Integer, default=15)
    point_situation_releve_minutes: Mapped[int] = mapped_column(Integer, default=120)
    point_superieur_critique_minutes: Mapped[int] = mapped_column(Integer, default=120)
    point_superieur_releve_minutes: Mapped[int] = mapped_column(Integer, default=1440)
    # L4 (tâche C) : décret 19-59, art. 46 al. 3 (ressources « disponibles et opérationnelles à tout moment ») ; le
    # contrôle et son délai de 6 mois par défaut, réglable par l'administrateur, sont des choix de l'application.
    controle_moyens_mois: Mapped[int] = mapped_column(Integer, default=6)
    # Suite 9, tâche 64 : délais indicatifs des actions attendues (exercices/attendus.py), réglables par
    # l'administrateur. Aucun texte n'en fixe : valeurs par défaut = choix de l'application.
    delai_confirmation_minutes: Mapped[int] = mapped_column(Integer, default=10)
    delai_intervention_minutes: Mapped[int] = mapped_column(Integer, default=10)
    delai_sur_place_minutes: Mapped[int] = mapped_column(Integer, default=30)
    delai_hors_controle_minutes: Mapped[int] = mapped_column(Integer, default=15)
    delai_engagement_minutes: Mapped[int] = mapped_column(Integer, default=30)
    delai_accuse_evacuation_minutes: Mapped[int] = mapped_column(Integer, default=15)
    delai_demande_pc_minutes: Mapped[int] = mapped_column(Integer, default=30)
    # Suite 9, tâche 65 : poids de la note d'un exercice (exercices/notation.py), réglables par l'administrateur. Aucun
    # texte n'en fixe : valeurs par défaut = choix de l'application. Note globale sur 100 % (chaîne d'alerte, modules,
    # autorité) ; note d'un module sur 20 (réactivité, étapes faites, comptes rendus, coordination, conformité).
    note_poids_chaine: Mapped[int] = mapped_column(Integer, default=40)
    note_poids_modules: Mapped[int] = mapped_column(Integer, default=40)
    note_poids_autorite: Mapped[int] = mapped_column(Integer, default=20)
    note_poids_reactivite: Mapped[int] = mapped_column(Integer, default=6)
    note_poids_etapes: Mapped[int] = mapped_column(Integer, default=6)
    note_poids_comptes_rendus: Mapped[int] = mapped_column(Integer, default=4)
    note_poids_coordination: Mapped[int] = mapped_column(Integer, default=2)
    note_poids_conformite: Mapped[int] = mapped_column(Integer, default=2)
    # Suite 4, tâche 27 (loi 25-11) : responsable du traitement et contact affichés dans la notice
    # « Confidentialité » (vides : « à renseigner par l'administrateur ») ; durées de conservation. Les valeurs par
    # défaut sont des choix de l'application : aucun texte ne fixe de durée.
    responsable_traitement: Mapped[str | None] = mapped_column(String(200), nullable=True)
    contact_donnees: Mapped[str | None] = mapped_column(String(200), nullable=True)
    duree_signalements_mois: Mapped[int] = mapped_column(Integer, default=24)
    duree_comptes_inactifs_mois: Mapped[int] = mapped_column(Integer, default=36)
    duree_journal_mois: Mapped[int] = mapped_column(Integer, default=60)
    duree_ip_journal_acces_jours: Mapped[int] = mapped_column(Integer, default=30)
    # Pages légales (tâche 61) : mentions légales et déclaration à l'autorité nationale (loi 25-11 et
    # 32). Vides : les pages affichent « à renseigner par l'administrateur ». Aucune valeur n'est inventée.
    editeur_application: Mapped[str | None] = mapped_column(String(200), nullable=True)
    responsable_publication: Mapped[str | None] = mapped_column(String(200), nullable=True)
    hebergeur: Mapped[str | None] = mapped_column(String(200), nullable=True)
    numero_declaration_anpdp: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # Lot 1 (18/12, choix de l'application) : qui pilote un exercice (exercices/models.py, PILOTES_EXERCICE).
    pilote_exercice: Mapped[str] = mapped_column(String(20), default="secretaire_general")
    # Suite 11, tâche 82 : rayons de base (mètres) de la zone d'évacuation proposée par les règles
    # (zone_evacuation_ia/regles.py), par type de catastrophe, réglables par l'administrateur. Aucun texte n'en fixe :
    # valeurs par défaut = choix de l'application (décision du chef de projet du 19/12).
    zone_rayon_c1_m: Mapped[int] = mapped_column(Integer, default=1000)
    zone_rayon_c2_m: Mapped[int] = mapped_column(Integer, default=800)
    zone_rayon_c3_m: Mapped[int] = mapped_column(Integer, default=1000)
    zone_rayon_c4_m: Mapped[int] = mapped_column(Integer, default=2000)
    zone_rayon_c5_m: Mapped[int] = mapped_column(Integer, default=1600)
    zone_rayon_c6_m: Mapped[int] = mapped_column(Integer, default=10000)
    zone_rayon_c7_m: Mapped[int] = mapped_column(Integer, default=600)
    zone_rayon_c8_m: Mapped[int] = mapped_column(Integer, default=600)
    zone_rayon_c9_m: Mapped[int] = mapped_column(Integer, default=1200)
    zone_rayon_c10_m: Mapped[int] = mapped_column(Integer, default=600)
    zone_rayon_defaut_m: Mapped[int] = mapped_column(Integer, default=1000)
    # 25/12 (choix de l'application, signalements/groupes.py et moderation.py) : regroupement automatique des
    # signalements d'une même catastrophe, distances par type d'événement (vide : valeurs par défaut), nombre de
    # signalements par heure et par citoyen (0 : pas de limite), fausses alertes volontaires avant de prévenir
    # l'administrateur.
    regroupement_actif: Mapped[bool] = mapped_column(Boolean, default=True)
    regroupement_rayons: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    signalements_max_par_heure: Mapped[int] = mapped_column(Integer, default=10)
    seuil_fausses_alertes: Mapped[int] = mapped_column(Integer, default=2)


class DemandeDeclenchement(Base):
    __tablename__ = "demandes_declenchement"
    __table_args__ = (
        # Une demande en attente au plus par commune et par signalement.
        Index(
            "uq_demande_en_attente",
            "territoire_id",
            "signalement_id",
            unique=True,
            sqlite_where=text("etat = 'en_attente' AND signalement_id IS NOT NULL"),
            postgresql_where=text("etat = 'en_attente' AND signalement_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    niveau: Mapped[str] = mapped_column(String(12))
    territoire_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"), index=True)
    origine: Mapped[str] = mapped_column(String(20))
    # Vide seulement pour les anciennes propositions automatiques (retirées au sprint 3).
    auteur_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    # L2 : autorité au nom de laquelle la demande du niveau supérieur est faite (le P/APC ou le wali lui-même, ou
    # l'autorité que représente l'auteur). Elle voit la demande et apprend la décision, même faite par son représentant.
    au_nom_de_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    intervention_id: Mapped[int | None] = mapped_column(ForeignKey("interventions.id"), nullable=True)
    signalement_id: Mapped[int | None] = mapped_column(ForeignKey("signalements.id"), nullable=True)
    type_code: Mapped[str | None] = mapped_column(ForeignKey("types_catastrophe.code"), nullable=True)
    motif: Mapped[str] = mapped_column(Text, default="")
    exercice: Mapped[bool] = mapped_column(Boolean, default=False)
    etat: Mapped[str] = mapped_column(String(12), default="en_attente", index=True)
    motif_refus: Mapped[str | None] = mapped_column(Text, nullable=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    traitee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    traitee_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    relances: Mapped[int] = mapped_column(Integer, default=0)
    derniere_relance_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    territoire: Mapped[Territoire] = relationship(lazy="joined")
    auteur: Mapped[User | None] = relationship(foreign_keys=[auteur_id], lazy="joined")
    au_nom_de: Mapped[User | None] = relationship(foreign_keys=[au_nom_de_id], lazy="joined")
    traitee_par: Mapped[User | None] = relationship(foreign_keys=[traitee_par_id], lazy="joined")
    type_ref: Mapped[TypeCatastrophe | None] = relationship(lazy="joined")
    intervention: Mapped[Intervention | None] = relationship(
        backref=backref("demandes", lazy="selectin", order_by="DemandeDeclenchement.id")
    )

    @property
    def reference(self) -> str:
        return f"DEM-{self.id:04d}"


class Plan(Base):
    __tablename__ = "plans"
    __table_args__ = (
        # L1 (11/12) : plusieurs plans actifs peuvent coexister sur un même territoire (inondation et feu en même temps),
        # mais un seul par type de catastrophe. (Ancien index « uq_plan_actif », un seul plan par territoire : retiré
        # des bases existantes au démarrage, voir core/database.py.)
        # Suite 2, tâche 14 (décision de l'utilisateur) : un plan d'exercice ne bloque jamais le vrai plan du même type ;
        # l'index porte donc aussi sur la nature (un plan réel et un exercice au plus, par type et par territoire).
        Index(
            "uq_plan_actif_type",
            "territoire_id",
            "type_code",
            "exercice",
            unique=True,
            sqlite_where=text("etat = 'declenche'"),
            postgresql_where=text("etat = 'declenche'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    niveau: Mapped[str] = mapped_column(String(12))
    territoire_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"), index=True)
    type_code: Mapped[str] = mapped_column(ForeignKey("types_catastrophe.code"))
    phase: Mapped[str] = mapped_column(String(16), default="urgence")
    etat: Mapped[str] = mapped_column(String(12), default="declenche", index=True)
    plan_englobant_id: Mapped[int | None] = mapped_column(ForeignKey("plans.id"), nullable=True)
    declenche_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    motif: Mapped[str] = mapped_column(Text)
    declenche_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    leve_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    leve_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    motif_levee: Mapped[str | None] = mapped_column(Text, nullable=True)
    exercice: Mapped[bool] = mapped_column(Boolean, default=False)
    demande_origine_id: Mapped[int | None] = mapped_column(ForeignKey("demandes_declenchement.id"), nullable=True)
    # OC-10 : semestre ORSEC en cours au déclenchement (historique). Colonne ajoutée aux bases existantes, sans index.
    periode_id: Mapped[int | None] = mapped_column(ForeignKey("periodes.id"), nullable=True)
    # OC-13 C1 (D37) : dernier rappel envoyé au PCO de la Protection civile faute de point de situation (un rappel par
    # intervalle) ; début de la période sans point (dernier point ou déclenchement) dont le retard a été signalé à son
    # PCF (un signalement par période). Le début de la période, et non l'heure du signalement : un point daté juste
    # avant le signalement mais enregistré après ouvre ainsi une nouvelle période, dont le retard est signalé lui aussi.
    point_rappel_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    point_retard_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # OC-13 C7 (D43) : dernier récapitulatif des comptes rendus en retard envoyé à l'autorité du plan (un par délai).
    cr_recap_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # OC-13 C5 (D41) : dernier point de situation envoyé au niveau supérieur (changement de phase, intervalle ou envoi
    # de l'autorité) ; l'intervalle suivant part de là.
    point_superieur_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # L1 (11/12) : gravité du plan (« normale » ou « critique »), fixée au déclenchement (choix de l'autorité, sinon
    # gravité « critique » du signalement d'origine) et modifiable par l'autorité ou son représentant. Elle règle le
    # rythme des points de situation (plans/delais.py) ; en relèvement, le délai du relèvement prime.
    gravite: Mapped[str] = mapped_column(String(10), default="normale")
    gravite_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Suite, tâche 13 : traces du suivi en direct supprimées (30 jours après la levée ; choix de l'application).
    traces_suivi_supprimees_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Lot 0 (18/12, choix de l'application) : modules prévus pour le type, figés au déclenchement pour les deux phases
    # ({"urgence": [1, 2, …], "rehabilitation": […]}). Une table type → modules modifiée ensuite (révision d'après le
    # canevas, réglage) ne change pas un plan déjà déclenché, même au passage en relèvement. Vide (anciens plans) :
    # la table en vigueur sert.
    modules_prevus: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # Lot 1 (18/12, choix de l'application) : exercice du programme annuel (`exercices_programmes.id`) dont ce plan
    # d'exercice est issu (demande née d'un signalement d'exercice, ou demande du niveau supérieur faite depuis le plan
    # d'exercice de ce programme). Le plan ne reprend que les signalements de cet exercice (plans/perimetre.py). Vide :
    # plan réel, ou plan d'exercice déclenché directement (sans signalement).
    exercice_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)

    territoire: Mapped[Territoire] = relationship(lazy="joined")
    type_ref: Mapped[TypeCatastrophe] = relationship(lazy="joined")
    periode: Mapped[Periode | None] = relationship(lazy="joined")
    declenche_par: Mapped[User] = relationship(foreign_keys=[declenche_par_id], lazy="joined")
    leve_par: Mapped[User | None] = relationship(foreign_keys=[leve_par_id], lazy="joined")
    plan_englobant: Mapped["Plan | None"] = relationship(
        remote_side=[id], back_populates="plans_englobes", lazy="joined", join_depth=1
    )
    plans_englobes: Mapped[list["Plan"]] = relationship(back_populates="plan_englobant", lazy="selectin")
    modules: Mapped[list["ModuleMobilise"]] = relationship(
        back_populates="plan", lazy="selectin", order_by="ModuleMobilise.id"
    )

    @property
    def reference(self) -> str:
        return f"PLAN-{self.id:04d}"

    @property
    def actif(self) -> bool:
        return self.etat == "declenche"

    @property
    def libelle(self) -> str:
        return f"Plan {NIVEAU_LIBELLE[self.niveau]} — {self.territoire.nom}"


# L1 (11/12) : gravité d'un plan et motifs prédéfinis de son changement par l'autorité (choix de l'application ;
# « autre » exige une précision).
GRAVITES_PLAN = {"normale": "normale", "critique": "critique"}
MOTIFS_GRAVITE: dict[str, str] = {
    "aggravation": "Aggravation de la situation",
    "victimes": "Victimes nombreuses ou en hausse",
    "extension": "Extension de la zone touchée",
    "stabilisation": "Situation stabilisée",
    "autre": "Autre",
}


# OC-13 C6 (D42) : motifs prédéfinis du module supplémentaire (choix de l'application, pas des textes). « autre »
# exige une précision ; les autres l'acceptent en option. Libellés français (notifications, journal, rapport).
MOTIFS_MODULE_SUPPLEMENTAIRE: dict[str, str] = {
    "ampleur": "Ampleur dépassant les modules prévus",
    "besoin_specifique": "Besoin spécifique du module",
    "nouveau_risque": "Nouveau risque apparu sur le terrain",
    "demande_pco": "Demande du PCO",
    "autre": "Autre",
}
# L1 (11/12) : le module supplémentaire (D42) est retiré (« les modules qui ne sont pas prévus pour le type
# n'interviennent pas ») ; ces motifs servent seulement à lire les anciennes lignes.

# L1 : états d'un module mobilisé, et motifs prédéfinis du PCF qui engage son module ou le remet en attente (choix de
# l'application). « autre » exige une précision. Libellés français (notifications, journal) ; l'écran les traduit.
ETATS_MODULE = {"attente": "en attente", "engage": "engagé"}
MOTIFS_ENGAGEMENT: dict[str, str] = {
    "besoin_pc": "Besoin exprimé par la Protection civile",
    "necessite_evidente": "Nécessité évidente",
    "renfort_valide": "Demande de renfort validée",
}
MOTIFS_ATTENTE: dict[str, str] = {
    "mission_terminee": "Mission du module terminée sur le terrain",
    "plus_de_besoin": "Plus de besoin sur le terrain",
    "relais_autre_module": "Relais pris par un autre module",
    "autre": "Autre",
}
# Engagements automatiques (jamais choisis à l'écran).
MOTIFS_AUTOMATIQUES: dict[str, str] = {
    "premier_sur_le_terrain": "Protection civile : première sur le terrain, engagée dès le déclenchement",
    "renfort_accepte": "Renfort validé et accepté : le module envoie ses agents",
}


class ModuleMobilise(Base):
    __tablename__ = "modules_mobilises"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    mobilise_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    libere_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # OC-13 C6 (D42) : module ajouté par l'autorité pour ce plan seulement (la table « type → modules » ne change pas),
    # avec son motif et son auteur. Il reste mobilisé aux changements de phase, jusqu'à la levée.
    supplementaire: Mapped[bool] = mapped_column(Boolean, default=False)
    motif: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Code du motif prédéfini (MOTIFS_MODULE_SUPPLEMENTAIRE) ; vide pour un motif envoyé en texte (ancien format).
    motif_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    mobilise_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    # L1 (11/12) : un module mobilisé se prépare (« attente ») ; il s'engage sur le terrain quand son PCF dit « go »
    # (ou quand il accepte un renfort validé). La Protection civile est engagée dès le déclenchement. Anciennes lignes :
    # « engage » (valeur par défaut de la colonne ajoutée). Dernier changement : motif prédéfini et texte complet.
    etat: Mapped[str] = mapped_column(String(10), default="engage")
    engage_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    engage_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    etat_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    etat_motif_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    etat_motif: Mapped[str | None] = mapped_column(Text, nullable=True)
    # L1 (11/12) : en relèvement (Protection civile libérée), chaque module rend compte lui-même : dernier rappel envoyé
    # à son PCO et début de la période sans point dont le retard a été signalé à son PCF (même logique que
    # plans.point_rappel_le / point_retard_le).
    point_rappel_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    point_retard_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    plan: Mapped[Plan] = relationship(back_populates="modules")
    module: Mapped[Module] = relationship(lazy="joined")
    engage_par: Mapped[User | None] = relationship(foreign_keys=[engage_par_id], lazy="joined")

    @property
    def engage(self) -> bool:
        return (self.etat or "engage") == "engage"


class MiseEnAlerte(Base):
    """Un territoire est « en alerte » s'il a au moins une mise en alerte non levée."""

    __tablename__ = "mises_en_alerte"

    id: Mapped[int] = mapped_column(primary_key=True)
    territoire_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"), index=True)
    plan_source_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    # limitrophe | niveau_superieur
    raison: Mapped[str] = mapped_column(String(20))
    debut: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    levee: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    territoire: Mapped[Territoire] = relationship(lazy="joined")
    plan_source: Mapped[Plan] = relationship(lazy="joined")


# L3 (11/12, Jira EQ02-452) : mise en alerte d'un territoire par son autorité (décret 19-59, art. 27 et 34), sans
# déclencher le plan. Correction du 11/12 (relecture des textes) : les motifs reprennent les cas de mise en alerte des
# art. 27 (wilaya) et 34 (commune) ; le bulletin de la cellule de veille renvoie à l'art. 21 de la loi 24-04. Les PPI et
# les sites sensibles cités par ces articles sont hors du périmètre de l'application et ne sont pas proposés. « Autre »
# exige une précision. Libellés français (notifications, journal) ; l'écran les traduit.
MOTIFS_ALERTE_WILAYA: dict[str, str] = {
    # Décret 19-59, art. 27 (wilaya).
    "menace": "Menace de catastrophe",
    "plan_commune_declenche": "Plan ORSEC d'une commune de la wilaya déclenché",
    "plan_wilaya_limitrophe": "Plan ORSEC d'une wilaya limitrophe déclenché",
    "bulletin_veille": "Bulletin de la cellule de veille",
    "autre": "Autre",
}
MOTIFS_ALERTE_COMMUNE: dict[str, str] = {
    # Décret 19-59, art. 34 (commune).
    "menace": "Menace de catastrophe",
    "plan_commune_limitrophe": "Plan ORSEC d'une commune limitrophe déclenché",
    "bulletin_veille": "Bulletin de la cellule de veille",
    "autre": "Autre",
}
MOTIFS_ALERTE_PAR_NIVEAU: dict[str, dict[str, str]] = {
    "wilaya": MOTIFS_ALERTE_WILAYA, "commune": MOTIFS_ALERTE_COMMUNE,
}
# Tous les libellés (affichage d'une alerte, quel que soit son niveau).
MOTIFS_ALERTE: dict[str, str] = {**MOTIFS_ALERTE_WILAYA, **MOTIFS_ALERTE_COMMUNE}
MOTIFS_LEVEE_ALERTE: dict[str, str] = {
    "menace_ecartee": "Menace écartée",
    "retour_normale": "Retour à la normale",
    "autre": "Autre",
}
# Clôture automatique : le plan du même type est déclenché sur le territoire (pas un motif proposé à l'écran).
ALERTE_CLOSE_PAR_PLAN = "plan_declenche"
MOTIFS_LEVEE_ALERTE_TOUS = {**MOTIFS_LEVEE_ALERTE, ALERTE_CLOSE_PAR_PLAN: "Plan déclenché"}


class AlerteAutorite(Base):
    """L3 : territoire mis en alerte par son autorité (wali, président de l'APC) ou son représentant, pour un type de
    catastrophe, sans déclencher le plan. Distincte de `MiseEnAlerte` (alerte automatique causée par un plan, qui garde
    son plan source). Levée à la main par l'autorité, ou close quand le plan du même type est déclenché. Jamais
    supprimée."""

    __tablename__ = "alertes_autorite"
    __table_args__ = (
        # Une alerte en cours au plus par territoire, par type de catastrophe et par nature (réelle ou exercice) :
        # un exercice ne bloque pas une alerte réelle (relecture L3 du 12/12). L'ancien index sans la nature
        # (« uq_alerte_autorite_active ») est retiré des bases existantes au démarrage (core/database.py).
        Index(
            "uq_alerte_autorite_active_nature",
            "territoire_id",
            "type_code",
            "exercice",
            unique=True,
            sqlite_where=text("levee_le IS NULL"),
            postgresql_where=text("levee_le IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    territoire_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"), index=True)
    niveau: Mapped[str] = mapped_column(String(12))
    type_code: Mapped[str] = mapped_column(ForeignKey("types_catastrophe.code"))
    motif_code: Mapped[str] = mapped_column(String(30))
    precision: Mapped[str] = mapped_column(Text, default="")
    exercice: Mapped[bool] = mapped_column(Boolean, default=False)
    debut: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    mise_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    # Mise en alerte d'une wilaya (art. 27 al. 2) : comptes du ministre prévenus ; 0 = aucun compte actif, document à
    # transmettre par le wali (même logique que les points au niveau supérieur). Vide pour une commune.
    ministre_prevenus: Mapped[int | None] = mapped_column(Integer, nullable=True)
    levee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    levee_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    levee_motif_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    levee_precision: Mapped[str] = mapped_column(Text, default="")
    # Plan du même type déclenché ensuite sur le territoire (l'alerte est alors close).
    plan_id: Mapped[int | None] = mapped_column(ForeignKey("plans.id"), nullable=True)

    territoire: Mapped[Territoire] = relationship(lazy="joined")
    type_ref: Mapped[TypeCatastrophe] = relationship(lazy="joined")
    mise_par: Mapped[User] = relationship(foreign_keys=[mise_par_id], lazy="joined")
    levee_par: Mapped[User | None] = relationship(foreign_keys=[levee_par_id], lazy="joined")
    plan: Mapped["Plan | None"] = relationship(lazy="joined")

    @property
    def reference(self) -> str:
        return f"ALR-{self.id:04d}"

    @property
    def active(self) -> bool:
        return self.levee_le is None

    @property
    def a_transmettre(self) -> bool:
        return self.ministre_prevenus == 0


class Participation(Base):
    """Appel et recensement d'un agent d'un module mobilisé (RG-O11)."""

    __tablename__ = "participations"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    agent_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"), index=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    # appele | confirme | indisponible | libere
    etat: Mapped[str] = mapped_column(String(14), default="appele")
    appele_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    confirme_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    libere_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # OC-13 C7 (D43) : appel resté sans réponse : rappel envoyé à l'agent et signalement au PCO de son module (une
    # seule fois chacun) ; relances manuelles du PCO (dernière et nombre).
    rappel_agent_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    pco_prevenu_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    relance_pco_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    relances_pco: Mapped[int] = mapped_column(Integer, default=0)

    plan: Mapped[Plan] = relationship(lazy="joined")
    agent: Mapped[User] = relationship(lazy="joined")
    module: Mapped[Module] = relationship(lazy="joined")


class PointSituation(Base):
    """OC-13 C1 (D37) : point de situation envoyé par le PCO d'un module mobilisé à son PCF pendant un plan déclenché.

    Décret 19-59, art. 32 (wilaya) et 39 (commune) : le directeur du PCO rend compte régulièrement au directeur du PCF
    de l'évolution de la situation. Les champs, l'intervalle et le rappel sont des choix de l'application (OC-13).
    Des chiffres seulement, aucun nom de personne (choix de l'application ; loi 25-11).
    """

    __tablename__ = "points_situation"
    __table_args__ = (Index("ix_points_situation_plan_module", "plan_id", "module_id", "cree_le"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    # Territoire du PCO qui rend compte (sa commune, ou la wilaya).
    territoire_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"))
    auteur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    deces: Mapped[int] = mapped_column(Integer, default=0)
    blesses: Mapped[int] = mapped_column(Integer, default=0)
    disparus: Mapped[int] = mapped_column(Integer, default=0)
    sinistres: Mapped[int] = mapped_column(Integer, default=0)
    heberges: Mapped[int] = mapped_column(Integer, default=0)
    # Depuis la version structurée (moyens et besoins choisis, ci-dessous) : précision dictée sur les moyens engagés.
    # Pour un point plus ancien : le texte libre des moyens engagés.
    moyens_engages: Mapped[str] = mapped_column(String(500), default="")
    # Texte libre des besoins des points plus anciens (lecture seule) ; vide pour un point structuré.
    besoins: Mapped[str] = mapped_column(Text, default="")

    plan: Mapped[Plan] = relationship(lazy="joined")
    module: Mapped[Module] = relationship(lazy="joined")
    territoire: Mapped[Territoire] = relationship(lazy="joined")
    auteur: Mapped[User] = relationship(lazy="joined")
    moyens_lignes: Mapped[list["PointSituationMoyen"]] = relationship(
        back_populates="point", lazy="selectin", order_by="PointSituationMoyen.id", cascade="all, delete-orphan"
    )
    besoins_lignes: Mapped[list["PointSituationBesoin"]] = relationship(
        back_populates="point", lazy="selectin", order_by="PointSituationBesoin.id", cascade="all, delete-orphan"
    )


class PointSituationMoyen(Base):
    """Moyen engagé, choisi dans l'inventaire du module (table moyens), avec la quantité engagée. La désignation et le
    type sont recopiés : le point reste lisible si le moyen est renommé ou retiré de l'inventaire."""

    __tablename__ = "point_situation_moyens"

    id: Mapped[int] = mapped_column(primary_key=True)
    point_id: Mapped[int] = mapped_column(ForeignKey("points_situation.id", ondelete="CASCADE"), index=True)
    moyen_id: Mapped[int | None] = mapped_column(ForeignKey("moyens.id", ondelete="SET NULL"), nullable=True)
    libelle: Mapped[str] = mapped_column(String(120))
    type: Mapped[str] = mapped_column(String(16), default="materiel")
    quantite: Mapped[int] = mapped_column(Integer, default=1)

    point: Mapped[PointSituation] = relationship(back_populates="moyens_lignes")


class PointSituationBesoin(Base):
    """Aide attendue d'un autre module : missions prédéfinies de ce module (mêmes phrases que les renforts, OC-11),
    recopiées avec leur code, et précision dictée facultative (obligatoire si aucune mission n'est choisie)."""

    __tablename__ = "point_situation_besoins"

    id: Mapped[int] = mapped_column(primary_key=True)
    point_id: Mapped[int] = mapped_column(ForeignKey("points_situation.id", ondelete="CASCADE"), index=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    # [{"code": "M3-X-001", "texte": "Envoyez une ambulance médicalisée au point de rendez-vous."}, ...]
    missions: Mapped[list] = mapped_column(JSON, default=list)
    precision: Mapped[str] = mapped_column(Text, default="")

    point: Mapped[PointSituation] = relationship(back_populates="besoins_lignes")
    module: Mapped[Module] = relationship(lazy="joined")


# OC-13 C5 (D41) : pourquoi un point de situation part au niveau supérieur.
ORIGINES_POINT_SUPERIEUR = {
    "phase": "Changement de phase",
    "intervalle": "Point à intervalle fixe",
    "manuel": "Envoyé par l'autorité du plan",
}
# Motifs prédéfinis d'un envoi par l'autorité (choix de l'application) ; « autre » exige une précision.
MOTIFS_POINT_SUPERIEUR: dict[str, str] = {
    "evolution": "Évolution importante de la situation",
    "demande_superieur": "Demande de l'autorité supérieure",
    "nouveaux_besoins": "Nouveaux besoins à faire connaître",
    "avant_reunion": "Avant une réunion de crise",
    "autre": "Autre",
}


class PointSuperieur(Base):
    """OC-13 C5 (D41, RG-O18, RG-O19) : point de situation d'un plan envoyé au niveau supérieur, sans rédaction.

    Décret 19-59 : le P/APC « en informe, immédiatement, le wali » (art. 35) et le directeur du PCF communal rend compte
    « régulièrement » au wali (art. 37) ; le wali rend compte au ministre de l'Intérieur (art. 30). Le contenu (repris
    du bilan des points de situation des modules, D37), les moments (chaque changement de phase, puis à intervalle
    fixe) et l'envoi par l'autorité sont des choix de l'application (OC-13 C5, point à confirmer n° 5).

    Le contenu est figé au moment de l'envoi (JSON) : c'est ce que l'autorité supérieure a reçu, même si les points des
    modules changent ensuite. Des chiffres et des listes seulement, jamais de nom de personne ni de texte dicté.
    """

    __tablename__ = "points_superieurs"
    __table_args__ = (Index("ix_points_superieurs_plan_date", "plan_id", "cree_le"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    # Niveau et territoire destinataires : la wilaya (wali) pour un plan communal, le niveau national (ministre) pour un
    # plan de wilaya.
    destinataire_niveau: Mapped[str] = mapped_column(String(12))
    destinataire_territoire_id: Mapped[int | None] = mapped_column(ForeignKey("territoires.id"), nullable=True, index=True)
    # phase | intervalle | manuel (ORIGINES_POINT_SUPERIEUR)
    origine: Mapped[str] = mapped_column(String(12))
    phase: Mapped[str] = mapped_column(String(16))
    phase_precedente: Mapped[str | None] = mapped_column(String(16), nullable=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # Envoi par l'autorité du plan : son compte, son motif prédéfini et sa précision dictée ; vides pour un envoi
    # automatique.
    envoye_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    motif_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    precision: Mapped[str] = mapped_column(Text, default="")
    contenu: Mapped[dict] = mapped_column(JSON, default=dict)
    # Comptes de l'autorité supérieure effectivement prévenus ; 0 : aucun compte actif (le point reste à transmettre
    # par l'autorité du plan, qui peut le télécharger).
    destinataires: Mapped[int] = mapped_column(Integer, default=0)

    plan: Mapped[Plan] = relationship(lazy="joined")
    destinataire_territoire: Mapped[Territoire | None] = relationship(lazy="joined")
    envoye_par: Mapped[User | None] = relationship(lazy="joined")

    @property
    def reference(self) -> str:
        return f"PSUP-{self.id:04d}"

    @property
    def a_transmettre(self) -> bool:
        return self.destinataires == 0


class StatutZoneRisque(str, enum.Enum):
    DOCUMENTAIRE = "DOCUMENTAIRE"
    BROUILLON = "BROUILLON"
    VALIDE_SG = "VALIDE_SG"
    EN_VIGUEUR = "EN_VIGUEUR"
    ARCHIVE = "ARCHIVE"


class ZoneRisque(Base):
    """Table des zones à risque officielles du plan ORSEC (D9 & D10, OC-07)."""

    __tablename__ = "zone_risque"

    id: Mapped[int] = mapped_column(primary_key=True)
    territoire_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("territoires.id", ondelete="CASCADE"), index=True)
    plan_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("plans.id", ondelete="SET NULL"), nullable=True, index=True)
    type_catastrophe_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    code_zone: Mapped[str] = mapped_column(String(50))
    libelle: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    geom_surface: Mapped[Any | None] = mapped_column(SafeGeometry("POLYGON", 4326), nullable=True)
    geom_point: Mapped[Any | None] = mapped_column(SafeGeometry("POINT", 4326), nullable=True)
    rayon_securite_m: Mapped[float] = mapped_column(Numeric(10, 2), default=0.0)

    statut: Mapped[str] = mapped_column(String(30), default="DOCUMENTAIRE", index=True)
    est_source_documentaire: Mapped[bool] = mapped_column(Boolean, default=False)
    valide_par_sg_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("utilisateurs.id"), nullable=True)
    date_validation_sg: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    date_derniere_maj: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    territoire: Mapped[Territoire] = relationship(lazy="joined")
    plan: Mapped["Plan | None"] = relationship(lazy="joined")
    valide_par_sg: Mapped[User | None] = relationship(foreign_keys=[valide_par_sg_id], lazy="joined")

