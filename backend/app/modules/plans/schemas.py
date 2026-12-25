from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

from app.core.traduction import traduire_ar
from app.modules.evacuations.entrees import EvacuationIn
from app.modules.interventions.schemas import RenfortOut
from app.modules.organismes.autorites import titre_autorite
from app.modules.plans.historique import modules_affiches
from app.modules.plans.models import MOTIFS_ATTENTE, MOTIFS_ENGAGEMENT, MOTIFS_GRAVITE, ORIGINES
from app.modules.territoires.schemas import TerritoireRef

# Deux phases : urgence (code « urgence ») puis relèvement.
Phase = Literal["urgence", "rehabilitation"]
# L1 (11/12) : gravité d'un plan (règle le rythme des points de situation, plans/delais.py) et rythme qui en découle.
GravitePlan = Literal["normale", "critique"]
Regime = Literal["critique", "normale", "releve"]


class PlanIn(BaseModel):
    type_code: str
    motif: str = Field(default="", max_length=1000)
    exercice: bool = False
    # L1 : gravité choisie par l'autorité ; vide : « critique » si le signalement d'origine l'est, sinon « normale ».
    gravite: GravitePlan | None = None
    # L3 : zone d'évacuation décidée au déclenchement (types C1, C2, C4, C5, C6, C9 ; refusée pour les autres).
    # Relecture du 12/12 : OBLIGATOIRE pour ces types (422 si elle manque), hors niveau national ; contrôlé par
    # `PlanService.declencher(evacuation_exigee=True)`.
    evacuation: EvacuationIn | None = None


class GraviteIn(BaseModel):
    """L1 : l'autorité (ou son représentant) change la gravité du plan : motif prédéfini, précision facultative
    (obligatoire pour « autre »)."""

    gravite: GravitePlan
    motif_code: Literal[tuple(MOTIFS_GRAVITE)]  # type: ignore[valid-type]
    precision: str = Field(default="", max_length=500)


class PhaseIn(BaseModel):
    phase: Phase


class MotifIn(BaseModel):
    motif: str = Field(default="", max_length=1000)


class DemandeIn(BaseModel):
    motif: str = Field(default="", max_length=1000)
    type_code: str | None = None


class TraitementIn(BaseModel):
    accepter: bool
    motif: str | None = Field(default=None, max_length=1000)
    type_code: str | None = None
    # L1 : gravité du plan déclenché (voir PlanIn).
    gravite: GravitePlan | None = None
    # L3 : zone d'évacuation décidée au déclenchement (voir PlanIn).
    evacuation: EvacuationIn | None = None


class ParametresOut(BaseModel):
    delai_relance_minutes: int
    point_situation_minutes: int = 30
    relance_renfort_immediat_minutes: int = 5
    relance_renfort_minutes: int = 15
    relance_interdiction_minutes: int = 10
    rappel_compte_rendu_minutes: int = 360
    appel_sans_reponse_minutes: int = 15
    point_superieur_minutes: int = 360
    # L1 (11/12) : délais selon la gravité et la phase (les deux réglages ci-dessus = urgence normale).
    point_situation_critique_minutes: int = 15
    point_situation_releve_minutes: int = 120
    point_superieur_critique_minutes: int = 120
    point_superieur_releve_minutes: int = 1440
    # L4 (tâche C) : délai entre deux contrôles d'un moyen, en mois.
    controle_moyens_mois: int = 6
    # Suite 9, tâche 64 : délais indicatifs des actions attendues (choix de l'application).
    delai_confirmation_minutes: int = 10
    delai_intervention_minutes: int = 10
    delai_sur_place_minutes: int = 30
    delai_hors_controle_minutes: int = 15
    delai_engagement_minutes: int = 30
    delai_accuse_evacuation_minutes: int = 15
    delai_demande_pc_minutes: int = 30
    # Suite 9, tâche 65 : poids de la note d'un exercice (choix de l'application).
    note_poids_chaine: int = 40
    note_poids_modules: int = 40
    note_poids_autorite: int = 20
    note_poids_reactivite: int = 6
    note_poids_etapes: int = 6
    note_poids_comptes_rendus: int = 4
    note_poids_coordination: int = 2
    note_poids_conformite: int = 2
    # Suite 4, tâche 27 (loi 25-11) : responsable du traitement, contact, durées de conservation.
    responsable_traitement: str | None = None
    contact_donnees: str | None = None
    duree_signalements_mois: int = 24
    duree_comptes_inactifs_mois: int = 36
    duree_journal_mois: int = 60
    duree_ip_journal_acces_jours: int = 30
    # Pages légales (tâche 61) : mentions légales et numéro de déclaration à l'autorité nationale.
    editeur_application: str | None = None
    responsable_publication: str | None = None
    hebergeur: str | None = None
    numero_declaration_anpdp: str | None = None
    # Lot 1 (18/12, choix de l'application) : qui pilote un exercice (secrétaire général par défaut).
    pilote_exercice: str = "secretaire_general"
    # Suite 11, tâche 82 : rayons de base de la zone d'évacuation proposée par les règles (choix de l'application).
    zone_rayon_c1_m: int = 1000
    zone_rayon_c2_m: int = 800
    zone_rayon_c3_m: int = 1000
    zone_rayon_c4_m: int = 2000
    zone_rayon_c5_m: int = 1600
    zone_rayon_c6_m: int = 10000
    zone_rayon_c7_m: int = 600
    zone_rayon_c8_m: int = 600
    zone_rayon_c9_m: int = 1200
    zone_rayon_c10_m: int = 600
    zone_rayon_defaut_m: int = 1000
    # 25/12 : regroupement des signalements d'une même catastrophe et faux signalements (choix de l'application).
    regroupement_actif: bool = True
    regroupement_rayons: dict[str, int] = Field(default_factory=dict)
    signalements_max_par_heure: int = 10
    seuil_fausses_alertes: int = 2

    @field_validator("regroupement_rayons", mode="before")
    @classmethod
    def _rayons_en_vigueur(cls, valeur: dict | None) -> dict[str, int]:
        from app.modules.signalements.groupes import RAYONS_DEFAUT

        return {**RAYONS_DEFAUT, **(valeur or {})}


class ParametresIn(BaseModel):
    """Délais de relance et intervalle des points de situation : aucune escalade automatique (décret n° 19-59)."""

    delai_relance_minutes: int | None = Field(default=None, ge=1, le=1440)
    # OC-13 C1 (D37) : intervalle attendu entre deux points de situation de la Protection civile (phase d'urgence).
    point_situation_minutes: int | None = Field(default=None, ge=5, le=720)
    # OC-13 C3 (D39) : délai avant la relance d'un renfort sans réponse (« immédiat », puis les autres).
    relance_renfort_immediat_minutes: int | None = Field(default=None, ge=1, le=60)
    relance_renfort_minutes: int | None = Field(default=None, ge=1, le=240)
    # OC-12 C4 (D30) : délai avant la relance d'une zone interdite que le module 2 n'a pas prise en charge.
    relance_interdiction_minutes: int | None = Field(default=None, ge=2, le=240)
    # OC-13 C7 (D43) : rappel d'un compte rendu non remis au PCF (5 min à 48 h) ; appel d'un agent sans réponse
    # signalé au PCO de son module (2 min à 4 h).
    rappel_compte_rendu_minutes: int | None = Field(default=None, ge=5, le=2880)
    appel_sans_reponse_minutes: int | None = Field(default=None, ge=2, le=240)
    # OC-13 C5 (D41) : intervalle des points de situation envoyés au wali ou au ministre (5 min à 24 h ; 6 h par
    # défaut, point à confirmer n° 5 de l'OC-13).
    point_superieur_minutes: int | None = Field(default=None, ge=5, le=1440)
    # L1 (11/12) : point PCO → PCF d'un plan critique en urgence (5 min à 4 h ; 15 min par défaut) et en relèvement
    # (15 min à 24 h ; 120 min par défaut) ; point au niveau supérieur d'un plan critique (15 min à 24 h ; 2 h par
    # défaut) et en relèvement (1 h à 72 h ; 24 h par défaut). Choix de l'OC-13.
    point_situation_critique_minutes: int | None = Field(default=None, ge=5, le=240)
    point_situation_releve_minutes: int | None = Field(default=None, ge=15, le=1440)
    point_superieur_critique_minutes: int | None = Field(default=None, ge=15, le=1440)
    point_superieur_releve_minutes: int | None = Field(default=None, ge=60, le=4320)
    # L4 (tâche C) : délai entre deux contrôles d'un moyen de l'inventaire (1 à 36 mois ; 6 par défaut, choix de
    # l'application) ; au-delà, le directeur du module reçoit un rappel.
    controle_moyens_mois: int | None = Field(default=None, ge=1, le=36)
    # Suite 9, tâche 64 : délais indicatifs des actions attendues (exercices/attendus.py, DELAIS_NOUVEAUX : mêmes bornes).
    # Aucun texte n'en fixe : valeurs et bornes = choix de l'application.
    delai_confirmation_minutes: int | None = Field(default=None, ge=1, le=240)
    delai_intervention_minutes: int | None = Field(default=None, ge=1, le=240)
    delai_sur_place_minutes: int | None = Field(default=None, ge=5, le=480)
    delai_hors_controle_minutes: int | None = Field(default=None, ge=1, le=240)
    delai_engagement_minutes: int | None = Field(default=None, ge=5, le=480)
    delai_accuse_evacuation_minutes: int | None = Field(default=None, ge=1, le=240)
    delai_demande_pc_minutes: int | None = Field(default=None, ge=5, le=480)
    # Suite 9, tâche 65 : poids de la note d'un exercice (choix de l'application). Le serveur vérifie que les trois
    # parts de la note globale font 100 et que les cinq critères d'un module font 20.
    note_poids_chaine: int | None = Field(default=None, ge=0, le=100)
    note_poids_modules: int | None = Field(default=None, ge=0, le=100)
    note_poids_autorite: int | None = Field(default=None, ge=0, le=100)
    note_poids_reactivite: int | None = Field(default=None, ge=0, le=20)
    note_poids_etapes: int | None = Field(default=None, ge=0, le=20)
    note_poids_comptes_rendus: int | None = Field(default=None, ge=0, le=20)
    note_poids_coordination: int | None = Field(default=None, ge=0, le=20)
    note_poids_conformite: int | None = Field(default=None, ge=0, le=20)
    # Suite 4, tâche 27 (loi 25-11) : responsable du traitement et contact cités dans la notice
    # « Confidentialité » (texte vide : la notice affiche « à renseigner par l'administrateur ») ; durées de
    # conservation (choix de l'application, aucun texte ne les fixe) : signalements maîtrisés, clos ou rejetés (6 mois à 10 ans),
    # comptes de citoyens sans connexion (6 mois à 10 ans), journal (1 an à 10 ans), adresses IP du journal d'accès
    # (1 à 365 jours).
    responsable_traitement: str | None = Field(default=None, max_length=200)
    contact_donnees: str | None = Field(default=None, max_length=200)
    duree_signalements_mois: int | None = Field(default=None, ge=6, le=120)
    duree_comptes_inactifs_mois: int | None = Field(default=None, ge=6, le=120)
    duree_journal_mois: int | None = Field(default=None, ge=12, le=120)
    duree_ip_journal_acces_jours: int | None = Field(default=None, ge=1, le=365)
    # Pages légales (tâche 61) : textes vides = « à renseigner par l'administrateur » sur les pages.
    editeur_application: str | None = Field(default=None, max_length=200)
    responsable_publication: str | None = Field(default=None, max_length=200)
    hebergeur: str | None = Field(default=None, max_length=200)
    numero_declaration_anpdp: str | None = Field(default=None, max_length=100)
    # Suite 11, tâche 82 : rayons de base (mètres) de la zone proposée par les règles, dans les bornes de la saisie
    # d'une évacuation (evacuations/models.py : RAYON_MIN 50 m, RAYON_MAX 20 km).
    zone_rayon_c1_m: int | None = Field(default=None, ge=50, le=20_000)
    zone_rayon_c2_m: int | None = Field(default=None, ge=50, le=20_000)
    zone_rayon_c3_m: int | None = Field(default=None, ge=50, le=20_000)
    zone_rayon_c4_m: int | None = Field(default=None, ge=50, le=20_000)
    zone_rayon_c5_m: int | None = Field(default=None, ge=50, le=20_000)
    zone_rayon_c6_m: int | None = Field(default=None, ge=50, le=20_000)
    zone_rayon_c7_m: int | None = Field(default=None, ge=50, le=20_000)
    zone_rayon_c8_m: int | None = Field(default=None, ge=50, le=20_000)
    zone_rayon_c9_m: int | None = Field(default=None, ge=50, le=20_000)
    zone_rayon_c10_m: int | None = Field(default=None, ge=50, le=20_000)
    zone_rayon_defaut_m: int | None = Field(default=None, ge=50, le=20_000)
    # Lot 1 (18/12, choix de l'application) : pilote des exercices (lance, envoie le signalement de départ, termine).
    pilote_exercice: Literal["secretaire_general", "autorite"] | None = None
    # 25/12 : regroupement des signalements et faux signalements.
    regroupement_actif: bool | None = None
    regroupement_rayons: dict[str, int] | None = None
    signalements_max_par_heure: int | None = Field(default=None, ge=0, le=200)
    seuil_fausses_alertes: int | None = Field(default=None, ge=1, le=20)

    @field_validator("regroupement_rayons")
    @classmethod
    def _rayons(cls, valeur: dict[str, int] | None) -> dict[str, int] | None:
        from app.modules.signalements.groupes import RAYON_MAX_M, RAYON_MIN_M, RAYONS_DEFAUT

        for code, metres in (valeur or {}).items():
            if code not in RAYONS_DEFAUT:
                raise ValueError("Distance de regroupement : type d'événement inconnu.")
            if not RAYON_MIN_M <= metres <= RAYON_MAX_M:
                raise ValueError("Distance de regroupement : entre 50 m et 20 000 m.")
        return valeur


class TypeRef(BaseModel):
    code: str
    libelle: str


class PlanRef(BaseModel):
    id: int
    reference: str
    libelle: str
    niveau: str
    territoire: TerritoireRef
    actif: bool
    exercice: bool
    # L1 (11/12) : plusieurs plans peuvent être actifs sur un territoire (un par type) : le type les distingue à
    # l'écran.
    type_code: str | None = None
    type_libelle: str | None = None

    @classmethod
    def of(cls, p) -> "PlanRef":
        return cls(
            id=p.id,
            reference=p.reference,
            libelle=p.libelle,
            niveau=p.niveau,
            territoire=TerritoireRef.of(p.territoire),
            actif=p.actif,
            exercice=p.exercice,
            type_code=p.type_code,
            type_libelle=p.type_ref.libelle if p.type_ref is not None else None,
        )


class ModuleMobiliseOut(BaseModel):
    numero: int
    nom: str
    mobilise_le: datetime
    libere_le: datetime | None
    # Titre de l'autorité qui dirige le module (le PCF) au niveau du plan.
    autorite: str = ""
    # OC-13 C6 (D42) : module ajouté par l'autorité pour ce plan (hors table « type → modules »), avec son motif.
    supplementaire: bool = False
    motif: str | None = None
    # Code du motif prédéfini (ampleur, besoin_specifique, nouveau_risque, demande_pco, autre) ; vide : motif en texte.
    motif_code: str | None = None
    # L1 : en attente (le module se prépare) ou engagé sur le terrain ; dernier changement (motif prédéfini et texte) ;
    # `pilotable` : le compte qui lit est le PCF du module et peut l'engager ou le remettre en attente.
    etat: Literal["attente", "engage"] = "engage"
    engage_le: datetime | None = None
    etat_le: datetime | None = None
    etat_motif_code: str | None = None
    etat_motif: str | None = None
    pilotable: bool = False


class EngagementIn(BaseModel):
    """L1 : le PCF engage son module (motif prédéfini) avec une précision facultative."""

    motif_code: Literal[tuple(MOTIFS_ENGAGEMENT)]  # type: ignore[valid-type]
    precision: str = Field(default="", max_length=500)


class MiseEnAttenteIn(BaseModel):
    """L1 : le PCF remet son module en attente (motif prédéfini ; précision obligatoire pour « autre »)."""

    motif_code: Literal[tuple(MOTIFS_ATTENTE)]  # type: ignore[valid-type]
    precision: str = Field(default="", max_length=500)


class CompteRenduAttenduOut(BaseModel):
    """Compte rendu attendu d'un module pour une phase, avec son état (contrôle de la levée)."""

    # urgence (phase d'urgence) | rehabilitation
    phase: str
    phase_libelle: str
    module_numero: int
    module_nom: str
    module_nom_arabe: str = ""
    # a_venir | a_rediger | non_demande | remis
    etat: str
    compte_rendu_id: int | None
    redacteur: str | None
    remis_le: datetime | None
    # Faux : aucun compte de PCF du module sur le territoire du plan, personne ne peut le rédiger.
    pcf: bool
    # Titre du PCF qui rédige (« Directeur de la Santé et de la Population »), au niveau du plan.
    autorite: str = ""


class PlanOut(BaseModel):
    id: int
    reference: str
    libelle: str
    niveau: str
    territoire: TerritoireRef
    latitude: float | None
    longitude: float | None
    type: TypeRef
    consignes: str
    phase: str
    etat: str
    exercice: bool
    # Lot 1 (18/12) : exercice du programme dont le plan d'exercice est issu (l'écran n'y range que ses signalements).
    exercice_id: int | None = None
    # L1 : gravité du plan (normale | critique), dernier changement, et rythme des points qui en découle (la phase de
    # relèvement prime) avec ses délais en minutes (point PCO → PCF, point au niveau supérieur).
    gravite: GravitePlan = "normale"
    gravite_le: datetime | None = None
    regime: Regime = "normale"
    delai_point_minutes: int | None = None
    delai_superieur_minutes: int | None = None
    motif: str
    declenche_par: str
    declenche_le: datetime
    leve_le: datetime | None
    leve_par: str | None
    motif_levee: str | None
    plan_englobant: PlanRef | None
    plans_englobes: list[PlanRef]
    modules: list[ModuleMobiliseOut]
    demande_origine_id: int | None
    peut_gerer: bool
    # Suite 3 : la levée reste à l'autorité du plan (le wali décide sur un plan communal rattaché, sans le lever), et
    # le compte décide au titre du plan qui englobe celui-ci.
    peut_lever: bool = False
    par_autorite_englobante: bool = False
    # L4 : le compte lit le fil des messages entre PCF de ce plan (même règle que GET /messages-pcf).
    peut_lire_messages_pcf: bool = False
    # Suite, tâche 8 : le compte lit le registre des décisions des PCF (même règle que GET /decisions-pcf).
    peut_lire_decisions_pcf: bool = False
    # Suite 9, tâche 66 : le compte lit la préparation des modules et les demandes de la Protection civile (mêmes règles
    # que GET /preparation et GET /demandes-pc).
    peut_lire_preparation: bool = False
    peut_lire_demandes_pc: bool = False
    # Contrôle de la levée : comptes rendus attendus des deux phases ; levée possible une fois tous remis.
    comptes_rendus: list[CompteRenduAttenduOut] = []
    levee_possible: bool = False
    levee_raison: str | None = None
    # Suite 2, tâche 15 : la même raison en arabe, pour l'écran en arabe.
    levee_raison_ar: str | None = None

    @classmethod
    def of(
        cls, p, peut_gerer: bool = False, suivi: dict | None = None, pilotables: set[int] | None = None,
        params=None, peut_lire_messages_pcf: bool = False, peut_lever: bool | None = None,
        par_autorite_englobante: bool = False, peut_lire_decisions_pcf: bool = False,
    ) -> "PlanOut":
        from app.modules.plans.delais import delai_point_situation, delai_point_superieur, regime

        suivi = suivi or {}
        pilotables = pilotables or set()
        return cls(
            id=p.id,
            reference=p.reference,
            libelle=p.libelle,
            niveau=p.niveau,
            territoire=TerritoireRef.of(p.territoire),
            latitude=p.territoire.latitude,
            longitude=p.territoire.longitude,
            type=TypeRef(code=p.type_ref.code, libelle=p.type_ref.libelle),
            consignes=p.type_ref.consignes,
            phase=p.phase,
            etat=p.etat,
            exercice=p.exercice,
            exercice_id=p.exercice_id,
            gravite=p.gravite or "normale",
            gravite_le=p.gravite_le,
            regime=regime(p),
            delai_point_minutes=delai_point_situation(params, p) if params is not None else None,
            delai_superieur_minutes=delai_point_superieur(params, p) if params is not None else None,
            motif=p.motif,
            declenche_par=p.declenche_par.nom_complet,
            declenche_le=p.declenche_le,
            leve_le=p.leve_le,
            leve_par=p.leve_par.nom_complet if p.leve_par else None,
            motif_levee=p.motif_levee,
            plan_englobant=PlanRef.of(p.plan_englobant) if p.plan_englobant else None,
            plans_englobes=[PlanRef.of(e) for e in p.plans_englobes],
            # Une entrée par module (OC-13 C6) : sa mobilisation en cours, sinon la plus récente.
            modules=[
                ModuleMobiliseOut(numero=m.module.numero, nom=m.module.nom, mobilise_le=m.mobilise_le, libere_le=m.libere_le,
                                  autorite=titre_autorite(m.module.numero, p.niveau),
                                  supplementaire=bool(m.supplementaire), motif=m.motif, motif_code=m.motif_code,
                                  etat=m.etat or "engage", engage_le=m.engage_le, etat_le=m.etat_le,
                                  etat_motif_code=m.etat_motif_code, etat_motif=m.etat_motif,
                                  pilotable=m.libere_le is None and m.module.numero in pilotables)
                for m in sorted(modules_affiches(p.modules), key=lambda m: m.module.numero)
            ],
            demande_origine_id=p.demande_origine_id,
            peut_gerer=peut_gerer,
            peut_lever=peut_gerer if peut_lever is None else peut_lever,
            par_autorite_englobante=par_autorite_englobante,
            peut_lire_messages_pcf=peut_lire_messages_pcf,
            peut_lire_decisions_pcf=peut_lire_decisions_pcf,
            comptes_rendus=[
                CompteRenduAttenduOut(**{"autorite": titre_autorite(c["module_numero"], p.niveau), **c})
                for c in suivi.get("comptes_rendus", [])
            ],
            levee_possible=suivi.get("levee_possible", False),
            levee_raison=suivi.get("levee_raison"),
            levee_raison_ar=suivi.get("levee_raison_ar"),
        )


class DemandeOut(BaseModel):
    id: int
    reference: str
    niveau: str
    territoire: TerritoireRef
    origine: str
    origine_libelle: str
    auteur: str | None
    type: TypeRef | None
    motif: str
    exercice: bool
    etat: str
    motif_refus: str | None
    cree_le: datetime
    traitee_le: datetime | None
    traitee_par: str | None
    relances: int
    intervention_id: int | None
    signalement_id: int | None
    peut_traiter: bool
    # L2 : autorité au nom de laquelle le représentant a fait la demande (vide si l'auteur est l'autorité).
    au_nom_de: str | None = None

    @classmethod
    def of(cls, d, peut_traiter: bool = False) -> "DemandeOut":
        return cls(
            id=d.id,
            reference=d.reference,
            niveau=d.niveau,
            territoire=TerritoireRef.of(d.territoire),
            origine=d.origine,
            origine_libelle=ORIGINES.get(d.origine, d.origine),
            auteur=d.auteur.nom_complet if d.auteur else None,
            type=TypeRef(code=d.type_ref.code, libelle=d.type_ref.libelle) if d.type_ref else None,
            motif=d.motif,
            exercice=d.exercice,
            etat=d.etat,
            motif_refus=d.motif_refus,
            cree_le=d.cree_le,
            traitee_le=d.traitee_le,
            traitee_par=d.traitee_par.nom_complet if d.traitee_par else None,
            relances=d.relances,
            intervention_id=d.intervention_id,
            signalement_id=d.signalement_id,
            peut_traiter=peut_traiter,
            au_nom_de=d.au_nom_de.nom_complet if d.au_nom_de is not None and d.au_nom_de_id != d.auteur_id else None,
        )


class TraitementOut(BaseModel):
    demande: DemandeOut
    plan: PlanOut | None


class AlerteRaison(BaseModel):
    raison: str
    debut: datetime
    plan_source: PlanRef


class AlerteTerritoireOut(BaseModel):
    territoire: TerritoireRef
    latitude: float | None
    longitude: float | None
    raisons: list[AlerteRaison]


class ParticipantOut(BaseModel):
    participation_id: int
    agent: str
    telephone: str | None
    commune: str | None
    etat: str
    appele_le: datetime
    confirme_le: datetime | None


class EffectifModuleOut(BaseModel):
    numero: int
    nom: str
    # Titre de l'autorité qui dirige le module (le PCF) au niveau du plan.
    autorite: str = ""
    mobilise: bool
    # L1 : état de la mobilisation en cours (attente | engage) ; vide si le module n'est plus mobilisé.
    etat: str | None = None
    appeles: int
    confirmes: int
    indisponibles: int
    liberes: int
    agents: list[ParticipantOut]


class EffectifsOut(BaseModel):
    plan: PlanRef
    total_appeles: int
    total_confirmes: int
    modules: list[EffectifModuleOut]


class AppelOut(BaseModel):
    id: int
    etat: str
    appele_le: datetime
    confirme_le: datetime | None
    libere_le: datetime | None
    module: str
    plan: PlanRef
    type: str
    phase: str

    @classmethod
    def of(cls, p) -> "AppelOut":
        return cls(
            id=p.id,
            etat=p.etat,
            appele_le=p.appele_le,
            confirme_le=p.confirme_le,
            libere_le=p.libere_le,
            module=f"{p.module.numero}. {p.module.nom}",
            plan=PlanRef.of(p.plan),
            type=p.plan.type_ref.libelle,
            phase=p.plan.phase,
        )


class ConsignesAr(BaseModel):
    """Consignes d'un type en arabe, pour l'écran du citoyen en arabe : la version arabe connue du serveur, ou rien si
    l'administrateur a réécrit le texte (l'écran garde alors le français, traduisible sur place)."""

    @computed_field
    @property
    def consignes_ar(self) -> str | None:
        return traduire_ar(getattr(self, "consignes", None))


class PlanPublicOut(ConsignesAr):
    plan: PlanRef
    type: str
    type_code: str | None = None
    consignes: str
    phase: str
    autorite: str
    declenche_le: datetime
    latitude: float | None
    longitude: float | None


# ---------------------------------------------------------------- L3 : mise en alerte par l'autorité

# Motifs des art. 27 (wilaya) et 34 (commune) du décret 19-59 ; le service vérifie ceux du niveau du territoire.
MotifAlerte = Literal[
    "menace", "plan_commune_declenche", "plan_wilaya_limitrophe", "plan_commune_limitrophe", "bulletin_veille", "autre",
]
MotifLeveeAlerte = Literal["menace_ecartee", "retour_normale", "autre"]


class AlerteAutoriteIn(BaseModel):
    """Le wali ou le P/APC (ou son représentant) met son territoire en alerte pour un type, sans déclencher le plan :
    motif prédéfini et précision dictée (obligatoire pour « autre »)."""

    model_config = ConfigDict(extra="forbid")

    type_code: str
    motif_code: MotifAlerte
    precision: str = Field(default="", max_length=1000)
    exercice: bool = False


class LeveeAlerteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    motif_code: MotifLeveeAlerte
    precision: str = Field(default="", max_length=1000)


class AlerteAutoriteOut(BaseModel):
    id: int
    reference: str
    territoire: TerritoireRef
    type_code: str
    type_libelle: str
    motif_code: str
    precision: str
    exercice: bool
    debut: datetime
    mise_par: str
    active: bool
    # Wilaya : comptes du ministre prévenus (0 : aucun compte, document à transmettre par le wali ; None : commune).
    ministre_prevenus: int | None
    a_transmettre: bool
    levee_le: datetime | None
    levee_motif_code: str | None
    levee_precision: str
    plan_id: int | None
    peut_lever: bool

    @classmethod
    def of(cls, a, peut_lever: bool) -> "AlerteAutoriteOut":
        from app.modules.journal.fonctions import fonction

        return cls(
            id=a.id, reference=a.reference, territoire=TerritoireRef.of(a.territoire), type_code=a.type_code,
            type_libelle=a.type_ref.libelle, motif_code=a.motif_code, precision=a.precision or "", exercice=a.exercice,
            debut=a.debut, mise_par=fonction(a.mise_par), active=a.active, ministre_prevenus=a.ministre_prevenus,
            a_transmettre=a.a_transmettre, levee_le=a.levee_le, levee_motif_code=a.levee_motif_code,
            levee_precision=a.levee_precision or "", plan_id=a.plan_id, peut_lever=peut_lever,
        )


class TypeAlerteOptionOut(BaseModel):
    code: str
    libelle: str
    # Consignes du type saisies par l'administrateur (envoyées aux citoyens) : présentes ou non.
    consignes: bool
    # Ce qui bloque une alerte RÉELLE : plan réel déclenché, alerte réelle en cours (un exercice ne la bloque pas).
    plan_actif: bool
    en_alerte: bool
    # Ce qui bloque une alerte d'EXERCICE : tout plan du type déclenché ou toute alerte du type en cours.
    bloque_exercice: bool = False


class OptionsAlerteOut(BaseModel):
    territoire: TerritoireRef
    types: list[TypeAlerteOptionOut]
    motifs: dict[str, str]
    motifs_levee: dict[str, str]


class AlerteCitoyenOut(ConsignesAr):
    """Alerte de l'autorité qui couvre la commune (hors exercices), avec les consignes du type."""

    reference: str
    territoire: TerritoireRef
    type: str
    consignes: str
    debut: datetime
    latitude: float | None = None
    longitude: float | None = None
    # Suite 5 : code du type, pour afficher son nom dans la langue de l'écran (le libellé reste en français).
    type_code: str | None = None

    @classmethod
    def of(cls, a) -> "AlerteCitoyenOut":
        return cls(
            reference=a.reference, territoire=TerritoireRef.of(a.territoire), type=a.type_ref.libelle,
            consignes=a.type_ref.consignes or "", debut=a.debut, latitude=a.territoire.latitude,
            longitude=a.territoire.longitude, type_code=a.type_ref.code,
        )


class SituationPubliqueOut(BaseModel):
    plans: list[PlanPublicOut]
    alertes: list[AlerteTerritoireOut]
    # L3 : territoires mis en alerte par leur autorité (sans plan), hors exercices.
    alertes_autorite: list[AlerteCitoyenOut] = []


class PlanCitoyenOut(ConsignesAr):
    """L1 : un plan qui couvre la commune du citoyen, avec son type et ses consignes."""

    plan: PlanRef
    type: str
    consignes: str
    type_code: str | None = None


class SituationOut(ConsignesAr):
    """Bandeau du citoyen : sa commune est-elle en plan ou en alerte, et quelles consignes suivre ?
    L1 : `plan` reste le premier plan (le plus proche, le plus récent) ; `plans` les donne tous (plusieurs types de
    catastrophe peuvent être en cours en même temps)."""

    commune: TerritoireRef | None
    plan: PlanRef | None
    type: str | None
    type_code: str | None = None
    consignes: str | None
    en_alerte: bool
    alerte_source: PlanRef | None
    plans: list[PlanCitoyenOut] = []
    # L3 : alertes mises par l'autorité de la commune ou de sa wilaya (sans plan), avec les consignes du type.
    alertes_autorite: list[AlerteCitoyenOut] = []


# ---------------------------------------------------------------- tableau de situation (D38)

class SituationAgentOut(BaseModel):
    """Un agent appelé par le plan, pour le module concerné."""

    id: int
    nom: str
    telephone: str | None
    commune: str | None
    etat: str


class SituationInterventionOut(BaseModel):
    """Une intervention du module pendant le plan (l'essentiel pour le tableau)."""

    id: int
    reference: str
    etat: str
    debut: datetime
    commune: str
    categorie: str
    gravite: int | None


class SituationCompteRenduOut(BaseModel):
    """Le compte rendu d'une phase pour le module (dernier bilan inclus)."""

    id: int
    phase: str
    etat: str
    remis_le: datetime | None
    actions: str
    ressources_humaines: str
    moyens_materiels: str
    bilan: str
    difficultes: str


class SituationModuleOut(BaseModel):
    """Ce qu'un module mobilisé montre à l'autorité et à son PCF : effectifs, interventions, renforts et comptes rendus."""

    numero: int
    nom: str
    autorite: str
    mobilise: bool
    # L1 : état de la mobilisation en cours (attente | engage) et heure du premier engagement.
    etat: str | None = None
    engage_le: datetime | None = None
    mobilise_le: datetime | None
    libere_le: datetime | None
    appeles: int
    confirmes: int
    agents: list[SituationAgentOut]
    interventions: list[SituationInterventionOut]
    # Renforts demandés ou reçus par le module, avec leur date de création (l'ancienneté se calcule à l'écran).
    renforts: list[RenfortOut]
    comptes_rendus: list[SituationCompteRenduOut]
    dernier_bilan: str | None
    dernier_bilan_le: datetime | None
    # Suite 11, tâche 88 : point de situation en retard (mêmes règles que le rappel), pour trier par urgence.
    point_en_retard: bool = False


class TableauSituationOut(BaseModel):
    """Tableau de situation du PCF (D38) : un plan et l'état de chacun de ses modules mobilisés."""

    plan: PlanRef
    libelle: str
    phase: str
    etat: str
    exercice: bool
    declenche_le: datetime
    modules: list[SituationModuleOut]
    genere_le: datetime

# ---------------------------------------------------------------------- OC-13 C1 (D37) : points de situation

_PLAFOND = 1_000_000  # borne de saisie, pour refuser une valeur aberrante


MAX_MOYENS_POINT = 50
MAX_BESOINS_POINT = 13
MAX_MISSIONS_BESOIN = 20


class MoyenEngageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    moyen_id: int
    quantite: int = Field(ge=1, le=_PLAFOND)


class BesoinModuleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    module_numero: int = Field(ge=1)
    # Codes des missions prédéfinies du module visé (renforts/referentiel.py).
    missions: list[str] = Field(default_factory=list, max_length=MAX_MISSIONS_BESOIN)
    precision: str = Field(default="", max_length=500)


class PointSituationIn(BaseModel):
    """Chiffres seulement, aucun nom de personne (choix de l'application ; loi 25-11). Moyens et besoins
    choisis dans des listes : les anciens champs de texte libre (moyens_engages, besoins) ne sont plus acceptés
    (422)."""

    model_config = ConfigDict(extra="forbid")

    deces: int = Field(default=0, ge=0, le=_PLAFOND)
    blesses: int = Field(default=0, ge=0, le=_PLAFOND)
    disparus: int = Field(default=0, ge=0, le=_PLAFOND)
    sinistres: int = Field(default=0, ge=0, le=_PLAFOND)
    heberges: int = Field(default=0, ge=0, le=_PLAFOND)
    # Moyens choisis dans l'inventaire du module, avec la quantité engagée, et précision dictée facultative.
    moyens: list[MoyenEngageIn] = Field(default_factory=list, max_length=MAX_MOYENS_POINT)
    precision_moyens: str = Field(default="", max_length=500)
    # Aide attendue des autres modules : module visé, missions prédéfinies, précision dictée.
    besoins_modules: list[BesoinModuleIn] = Field(default_factory=list, max_length=MAX_BESOINS_POINT)


class MoyenEngageOut(BaseModel):
    moyen_id: int | None
    libelle: str
    type: str
    quantite: int

    @classmethod
    def of(cls, m) -> "MoyenEngageOut":
        return cls(moyen_id=m.moyen_id, libelle=m.libelle, type=m.type, quantite=m.quantite)


class MissionBesoinOut(BaseModel):
    code: str
    texte: str


class BesoinModuleOut(BaseModel):
    module_numero: int
    module_nom: str
    missions: list[MissionBesoinOut]
    precision: str

    @classmethod
    def of(cls, b) -> "BesoinModuleOut":
        return cls(
            module_numero=b.module.numero,
            module_nom=b.module.nom,
            missions=[MissionBesoinOut(code=m["code"], texte=m["texte"]) for m in b.missions or []],
            precision=b.precision or "",
        )


class MoyenRecenseOut(BaseModel):
    """Moyen de l'inventaire du module, proposé au PCO pour son point de situation."""

    id: int
    designation: str
    type: str
    etat: str
    quantite: int
    commune: str


class MissionProposeeOut(BaseModel):
    code: str
    texte: str
    origine: str
    reference: str


class ModuleBesoinOptionOut(BaseModel):
    numero: int
    nom: str
    nom_arabe: str
    mobilise: bool
    missions: list[MissionProposeeOut]


class OccupationHebergementOut(BaseModel):
    """L6 (partie OC) : totaux des sites d'hébergement provisoire ouverts pour le plan, tels que saisis par le module 7."""

    sites_ouverts: int
    capacite: int
    occupation: int
    maj_le: datetime | None = None


class OptionsPointOut(BaseModel):
    """Listes du formulaire de point de situation : moyens recensés du module du PCO, autres modules et leurs missions
    prédéfinies (selon le type de catastrophe du plan). L6 : pour le PCO du module 7, occupation des sites ouverts de
    son territoire (à reprendre dans « hébergés »)."""

    type_code: str
    hebergement: OccupationHebergementOut | None = None
    moyens: list[MoyenRecenseOut]
    modules: list[ModuleBesoinOptionOut]


class PointSituationOut(BaseModel):
    id: int
    plan_id: int
    module_numero: int
    module_nom: str
    territoire: TerritoireRef
    auteur: str
    cree_le: datetime
    deces: int
    blesses: int
    disparus: int
    sinistres: int
    heberges: int
    # Précision dictée des moyens (texte libre des moyens pour un point ancien).
    moyens_engages: str
    # Texte libre des besoins d'un point ancien ; vide pour un point structuré.
    besoins: str
    moyens: list[MoyenEngageOut] = []
    besoins_modules: list[BesoinModuleOut] = []

    @classmethod
    def of(cls, p) -> "PointSituationOut":
        return cls(
            id=p.id,
            plan_id=p.plan_id,
            module_numero=p.module.numero,
            module_nom=p.module.nom,
            territoire=TerritoireRef.of(p.territoire),
            auteur=p.auteur.nom_complet,
            cree_le=p.cree_le,
            deces=p.deces,
            blesses=p.blesses,
            disparus=p.disparus,
            sinistres=p.sinistres,
            heberges=p.heberges,
            moyens_engages=p.moyens_engages,
            besoins=p.besoins,
            moyens=[MoyenEngageOut.of(m) for m in p.moyens_lignes],
            besoins_modules=[BesoinModuleOut.of(b) for b in p.besoins_lignes],
        )


class BilanOut(BaseModel):
    """Bilan du plan (sert au tableau de situation du PCF, D38) : dernier point de chaque module et retard de la
    Protection civile. Les chiffres des modules ne sont pas additionnés : deux modules peuvent compter les mêmes
    personnes ; le point de la Protection civile, qui dirige le PCO (art. 31 et 38), sert de référence."""

    plan: PlanRef
    phase: str
    # L1 : gravité du plan et rythme des points (critique, normale, relèvement) ; l'intervalle en découle.
    gravite: GravitePlan = "normale"
    regime: Regime = "normale"
    intervalle_minutes: int
    protection_civile: PointSituationOut | None
    derniers_points: list[PointSituationOut]
    # Minutes écoulées au-delà de l'intervalle depuis le dernier point de la Protection civile (ou depuis le
    # déclenchement s'il n'y en a aucun). 0 si elle est à jour ; None pour un plan levé. L1 : aussi en relèvement.
    retard_minutes: int | None
    # L6 (partie OC) : occupation des sites d'hébergement provisoire ouverts pour le plan (None : aucun site ouvert).
    hebergement: OccupationHebergementOut | None = None


# ---------------------------------------------------------------------- OC-13 C4 (D40) : main courante du plan

CategorieMainCourante = Literal[
    "phase", "signalement", "intervention", "renfort", "hors_controle", "point_situation", "compte_rendu", "module",
    "evacuation", "poste", "message", "requisition", "decision", "suivi", "demande_pc",
]


class EntreeMainCouranteOut(BaseModel):
    """Une ligne de la main courante : phrase lisible, sans code brut ni donnée personnelle ; l'auteur est donné par
    sa fonction (« PCO du module 1 — El Kseur »), jamais par son nom."""

    id: int
    date: datetime
    categorie: CategorieMainCourante
    categorie_libelle: str
    titre: str
    libelle: str
    module_numero: int | None
    module_nom: str | None
    territoire: TerritoireRef | None
    acteur: str

    @classmethod
    def of(cls, e) -> "EntreeMainCouranteOut":
        return cls(
            id=e.id,
            date=e.date,
            categorie=e.categorie,
            categorie_libelle=e.categorie_libelle,
            titre=e.titre,
            libelle=e.libelle,
            module_numero=e.module.numero if e.module is not None else None,
            module_nom=e.module.nom if e.module is not None else None,
            territoire=TerritoireRef.of(e.territoire) if e.territoire is not None else None,
            acteur=e.fonction,
        )


class MainCouranteOut(BaseModel):
    """Page de la main courante (lecture seule). `total` : nombre de lignes pour le filtre choisi, toutes pages."""

    plan: PlanRef
    exercice: bool
    declenche_le: datetime
    leve_le: datetime | None
    total: int
    limit: int
    offset: int
    entrees: list[EntreeMainCouranteOut]


# ---------------------------------------------------------------------- rappels (OC-13 C7, D43)


class CompteRenduRetardOut(BaseModel):
    """Compte rendu demandé au PCF d'un module et pas encore remis, avec son ancienneté et ses rappels."""

    compte_rendu_id: int
    phase: str
    phase_libelle: str
    module_numero: int
    module_nom: str
    module_nom_arabe: str = ""
    # Titre du PCF qui rédige, au niveau du plan.
    autorite: str = ""
    # Nom du PCF du module sur le territoire du plan ; None : aucun compte, personne ne peut le rédiger.
    pcf: str | None
    demande_le: datetime
    minutes: int
    # Délai dépassé (rappel au PCF) ; double délai dépassé (récapitulatif à l'autorité).
    en_retard: bool
    signale_autorite: bool
    # Compte rendu du relèvement : rédigé au fil de la phase, dû à la levée seulement (jamais en retard avant).
    au_fil_de_la_phase: bool = False
    rappels: int
    dernier_rappel_le: datetime | None


class ComptesRendusRetardOut(BaseModel):
    plan: PlanRef
    delai_minutes: int
    dernier_recapitulatif_le: datetime | None
    comptes_rendus: list[CompteRenduRetardOut]


class AgentSansReponseOut(BaseModel):
    participation_id: int
    agent: str
    telephone: str | None
    commune: str | None
    module_numero: int
    module_nom: str
    appele_le: datetime
    minutes: int
    en_retard: bool
    rappel_agent_le: datetime | None
    pco_prevenu_le: datetime | None
    relance_pco_le: datetime | None
    relances_pco: int


class AgentsSansReponseOut(BaseModel):
    plan: PlanRef
    delai_minutes: int
    # Écart minimal entre deux relances du même agent par son PCO.
    relance_minutes: int
    peut_relancer: bool
    agents: list[AgentSansReponseOut]


# Messages prédéfinis de la relance (plans/rappels.py : MESSAGES_RELANCE) ; « autre » exige une précision dictée.
MessageRelanceCode = Literal["repondre", "rejoindre", "appeler_pco", "joignable", "autre"]


class RelanceAgentsIn(BaseModel):
    participation_ids: list[int] = Field(min_length=1, max_length=200)
    message_code: MessageRelanceCode
    precision: str = Field(default="", max_length=300)


class RelanceAgentsOut(BaseModel):
    relances: int
    deja_repondu: int
    trop_recents: int


# ---------------------------------------------------------------------- OC-13 C5 (D41) : niveau supérieur

# Motifs prédéfinis d'un point envoyé par l'autorité (plans/models.py : MOTIFS_POINT_SUPERIEUR).
MotifPointSuperieurCode = Literal["evolution", "demande_superieur", "nouveaux_besoins", "avant_reunion", "autre"]


class PointSuperieurIn(BaseModel):
    motif_code: MotifPointSuperieurCode
    precision: str = Field(default="", max_length=500)


class PointSuperieurOut(BaseModel):
    """Point de situation envoyé au niveau supérieur : contenu figé à l'envoi (chiffres et listes, aucun nom)."""

    id: int
    reference: str
    plan: PlanRef
    # wilaya (wali) | national (ministre)
    destinataire_niveau: str
    destinataire: str
    # Nom du territoire destinataire (wilaya) ; l'écran compose « Wali — … » ou « Ministre … » dans sa langue.
    destinataire_territoire: str | None = None
    # phase | intervalle | manuel
    origine: str
    origine_libelle: str
    phase: str
    phase_precedente: str | None
    cree_le: datetime
    # Fonction de l'autorité qui l'a envoyé à la main (jamais son nom) ; None pour un envoi automatique.
    envoye_par: str | None
    motif_code: str | None
    motif_libelle: str | None
    precision: str
    contenu: dict
    destinataires: int
    # Aucun compte actif au niveau supérieur : l'autorité du plan le transmet par ses canaux (document PDF).
    a_transmettre: bool
    # Pour le compte qui lit : « envoye » (autorité du plan) ou « recu » (autorité destinataire).
    sens: str

    @classmethod
    def of(cls, p, sens: str) -> "PointSuperieurOut":
        from app.modules.journal.fonctions import fonction
        from app.modules.plans.models import MOTIFS_POINT_SUPERIEUR, ORIGINES_POINT_SUPERIEUR
        from app.modules.plans.points_superieurs import destinataire_libelle

        return cls(
            id=p.id, reference=p.reference, plan=PlanRef.of(p.plan), destinataire_niveau=p.destinataire_niveau,
            destinataire=destinataire_libelle(p.destinataire_niveau, p.destinataire_territoire),
            destinataire_territoire=p.destinataire_territoire.nom if p.destinataire_territoire is not None else None,
            origine=p.origine, origine_libelle=ORIGINES_POINT_SUPERIEUR.get(p.origine, p.origine), phase=p.phase,
            phase_precedente=p.phase_precedente, cree_le=p.cree_le,
            envoye_par=fonction(p.envoye_par) if p.envoye_par is not None else None,
            motif_code=p.motif_code, motif_libelle=MOTIFS_POINT_SUPERIEUR.get(p.motif_code) if p.motif_code else None,
            precision=p.precision or "", contenu=p.contenu or {}, destinataires=p.destinataires or 0,
            a_transmettre=p.a_transmettre, sens=sens,
        )


class PointsSuperieursPlanOut(BaseModel):
    plan: PlanRef
    # None : plan national, sans niveau supérieur dans l'application.
    destinataire_niveau: str | None
    destinataire: str | None
    destinataire_territoire: str | None = None
    # Comptes actifs de l'autorité destinataire aujourd'hui ; 0 : les points seront « à transmettre ».
    comptes_destinataires: int
    intervalle_minutes: int
    # L1 : gravité du plan et rythme des points ; l'intervalle en découle.
    gravite: GravitePlan = "normale"
    regime: Regime = "normale"
    dernier_le: datetime | None
    # Prochain envoi automatique (None : plan levé ou national).
    prochain_le: datetime | None
    peut_envoyer: bool
    ecart_minutes: int
    sens: str
    points: list[PointSuperieurOut]
