"""Schémas des évacuations (OC-12 C2, D28). Motifs et consignes : codes des listes prédéfinies (models.py)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.traduction import traduire_ar
from app.modules.evacuations.entrees import ConsigneEvacuation, EvacuationIn, MotifEvacuation  # noqa: F401
from app.modules.evacuations.models import PRECISION_MAX
from app.modules.journal.fonctions import fonction
from app.modules.plans.schemas import PlanRef
from app.modules.territoires.schemas import TerritoireRef

MotifRefus = Literal["danger_maitrise", "mise_a_l_abri", "zone_a_preciser", "accueil_insuffisant", "autre"]
MotifLevee = Literal["danger_ecarte", "zone_securisee", "retour_autorise", "autre"]
# L3 : « évacuation non faite » signalée par la Protection civile, puis traitée par l'autorité (models.py).
NatureAnomalie = Literal["non_faite", "pas_commencee"]
MotifAnomalie = Literal["refus_habitants", "acces_impossible", "moyens_insuffisants", "population_non_prevenue", "autre"]
MotifTraitementAnomalie = Literal["evacuation_relancee", "moyens_envoyes", "forces_ordre", "evacuation_faite", "autre"]


class ConsigneCitoyen(BaseModel):
    fr: str
    ar: str


class EvacuationPubliqueOut(BaseModel):
    """BV-03 : évacuation en cours, pour la carte du citoyen (route publique) : lieu, rayon, consignes, date."""

    id: int
    zone: str | None
    # Communes dont les habitants sont prévenus ; `wilaya` seulement quand elle est concernée tout entière.
    communes: list[str]
    wilaya: str | None
    latitude: float | None
    longitude: float | None
    rayon_m: int | None
    consignes: list[ConsigneCitoyen]
    depuis: datetime | None

    @classmethod
    def of(cls, e: dict) -> "EvacuationPubliqueOut":
        consignes = [ConsigneCitoyen(fr=c, ar=traduire_ar(c) or c) for c in e["consignes"]]
        return cls(**{**e, "consignes": consignes})


class SignalementAnomalieIn(BaseModel):
    """L3 : PCO ou PCF de la Protection civile : évacuation non faite ou pas commencée, motif prédéfini, précision
    dictée (obligatoire pour « autre »), position facultative (latitude et longitude ensemble)."""

    model_config = ConfigDict(extra="forbid")

    nature: NatureAnomalie
    motif_code: MotifAnomalie
    precision: str = Field(default="", max_length=PRECISION_MAX)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


class TraitementAnomalieIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    motif_code: MotifTraitementAnomalie
    precision: str = Field(default="", max_length=PRECISION_MAX)


class DecisionIn(BaseModel):
    """Décision d'une proposition : modules prévenus (vide : ceux de la proposition) ; consignes et précision (absentes :
    celles de la proposition)."""

    model_config = ConfigDict(extra="forbid")

    modules: list[int] = Field(default_factory=list, max_length=13)
    consignes: list[ConsigneEvacuation] | None = Field(default=None, max_length=10)
    consigne_precision: str | None = Field(default=None, max_length=PRECISION_MAX)


class RefusIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    motif_code: MotifRefus
    precision: str = Field(default="", max_length=PRECISION_MAX)


class LeveeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    motif_code: MotifLevee
    precision: str = Field(default="", max_length=PRECISION_MAX)


class ActeurOut(BaseModel):
    nom_complet: str
    fonction: str

    @classmethod
    def of(cls, u) -> "ActeurOut | None":
        return cls(nom_complet=u.nom_complet, fonction=fonction(u)) if u is not None else None


class ModulePrevenuOut(BaseModel):
    numero: int
    nom: str
    nom_arabe: str


class AccuseOut(BaseModel):
    module_numero: int
    territoire: str
    par: str
    le: datetime


class AnomalieOut(BaseModel):
    """L3 : « évacuation non faite » signalée par la Protection civile."""

    id: int
    reference: str
    evacuation_id: int
    evacuation_reference: str
    plan_id: int
    exercice: bool
    nature: str
    motif_code: str
    precision: str
    latitude: float | None
    longitude: float | None
    territoire: str | None
    signalee_par: ActeurOut | None
    signalee_le: datetime
    ouverte: bool
    traitee_par: ActeurOut | None
    traitee_le: datetime | None
    traitement_motif_code: str | None
    traitement_precision: str
    peut_traiter: bool

    @classmethod
    def of(cls, a, service, user) -> "AnomalieOut":
        return cls(
            id=a.id, reference=a.reference, evacuation_id=a.evacuation_id, evacuation_reference=a.evacuation.reference,
            plan_id=a.plan_id, exercice=a.exercice, nature=a.nature, motif_code=a.motif_code,
            precision=a.precision or "", latitude=a.latitude, longitude=a.longitude,
            territoire=a.territoire.nom if a.territoire is not None else None,
            signalee_par=ActeurOut.of(a.signalee_par), signalee_le=a.signalee_le, ouverte=a.ouverte,
            traitee_par=ActeurOut.of(a.traitee_par), traitee_le=a.traitee_le,
            traitement_motif_code=a.traitement_motif_code, traitement_precision=a.traitement_precision or "",
            peut_traiter=service.peut_traiter(user, a),
        )


class EvacuationOut(BaseModel):
    id: int
    reference: str
    plan: PlanRef
    territoire: TerritoireRef
    territoire_latitude: float | None
    territoire_longitude: float | None
    # proposee | decidee | refusee | levee | retiree
    etat: str
    exercice: bool
    zone_id: int | None
    zone_libelle: str
    zone_type_code: str | None
    latitude: float | None
    longitude: float | None
    rayon_m: int | None
    motif_code: str
    precision: str
    consignes: list[str]
    consigne_precision: str
    modules: list[ModulePrevenuOut]
    accuses: list[AccuseOut]
    proposee_par: ActeurOut | None
    proposee_le: datetime | None
    decidee_par: ActeurOut | None
    decidee_le: datetime | None
    refusee_par: ActeurOut | None
    refusee_le: datetime | None
    refus_motif_code: str | None
    refus_precision: str
    levee_par: ActeurOut | None
    levee_le: datetime | None
    levee_motif_code: str | None
    levee_precision: str
    cree_le: datetime
    # L3 : décidée dans le formulaire de déclenchement ; anomalies signalées par la Protection civile.
    au_declenchement: bool = False
    # Suite 10, tâche 70 : origine de la zone (proposition de l'IA ou des règles, gardée ou modifiée, ou tracé à la
    # main) et raison écrite de la proposition. Vide : évacuation d'avant la tâche 70.
    zone_origine: str = ""
    zone_raison: str = ""
    anomalies: list[AnomalieOut] = []
    anomalies_ouvertes: int = 0
    # Droits du compte qui lit (le serveur les vérifie de nouveau à chaque action).
    peut_decider: bool
    peut_lever: bool
    peut_retirer: bool
    peut_accuser: bool
    accuse: bool
    peut_signaler: bool = False

    @classmethod
    def of(cls, e, service, user, modules_par_numero: dict) -> "EvacuationOut":
        decideur = service.peut_decider(user, e.plan)
        # L3 (relecture du 12/12) : anomalies réservées à l'autorité et à la Protection civile concernée.
        anomalies = list(e.anomalies) if service.peut_lire_anomalies(user, e.plan) else []
        return cls(
            id=e.id, reference=e.reference, plan=PlanRef.of(e.plan), territoire=TerritoireRef.of(e.territoire),
            territoire_latitude=e.territoire.latitude, territoire_longitude=e.territoire.longitude,
            etat=e.etat, exercice=e.exercice, zone_id=e.zone_id, zone_libelle=e.zone_libelle,
            zone_type_code=e.zone.type_code if e.zone is not None else None,
            latitude=e.latitude, longitude=e.longitude, rayon_m=e.rayon_m,
            motif_code=e.motif_code, precision=e.precision or "", consignes=list(e.consignes or []),
            consigne_precision=e.consigne_precision or "",
            modules=[
                ModulePrevenuOut(numero=n, nom=modules_par_numero[n].nom, nom_arabe=modules_par_numero[n].nom_arabe or "")
                for n in e.modules or [] if n in modules_par_numero
            ],
            accuses=[
                AccuseOut(module_numero=a.module.numero, territoire=a.territoire.nom, par=a.par.nom_complet, le=a.le)
                for a in e.accuses
            ],
            proposee_par=ActeurOut.of(e.proposee_par), proposee_le=e.proposee_le,
            decidee_par=ActeurOut.of(e.decidee_par), decidee_le=e.decidee_le,
            refusee_par=ActeurOut.of(e.refusee_par), refusee_le=e.refusee_le,
            refus_motif_code=e.refus_motif_code, refus_precision=e.refus_precision or "",
            levee_par=ActeurOut.of(e.levee_par), levee_le=e.levee_le, levee_motif_code=e.levee_motif_code,
            levee_precision=e.levee_precision or "", cree_le=e.cree_le,
            au_declenchement=bool(e.au_declenchement),
            zone_origine=e.zone_origine or "", zone_raison=e.zone_raison or "",
            anomalies=[AnomalieOut.of(a, service, user) for a in anomalies],
            anomalies_ouvertes=sum(1 for a in anomalies if a.ouverte),
            peut_decider=decideur and e.etat == "proposee",
            peut_lever=decideur and e.etat == "decidee",
            peut_retirer=e.etat == "proposee" and e.proposee_par_id == user.id and e.plan.actif,
            peut_accuser=service.peut_accuser(user, e),
            accuse=service.accuse_de(user, e) is not None,
            peut_signaler=service.peut_signaler(user, e),
        )


class ModuleOptionOut(BaseModel):
    numero: int
    nom: str
    nom_arabe: str
    mobilise: bool
    par_defaut: bool
    obligatoire: bool


class ZoneOptionOut(BaseModel):
    id: int
    libelle: str
    type_code: str
    niveau: str
    territoire: str
    territoire_id: int
    # commune | wilaya : une zone de commune fixe la commune évacuée.
    territoire_type: str
    # Zone de wilaya : identifiants des communes du plan qu'elle concerne (les seules qu'on peut choisir).
    communes: list[int] = []
    latitude: float | None
    longitude: float | None
    rayon_m: int | None
    territoire_latitude: float | None
    territoire_longitude: float | None
    etat_surveillance: str


class CommuneOptionOut(BaseModel):
    id: int
    nom: str
    latitude: float | None
    longitude: float | None


class OptionsEvacuationOut(BaseModel):
    plan: PlanRef
    # decider (autorité du plan) ; L3 : la Protection civile ne propose plus.
    role: str
    centre_latitude: float | None
    centre_longitude: float | None
    modules: list[ModuleOptionOut]
    zones: list[ZoneOptionOut]
    communes: list[CommuneOptionOut]


class OptionsDeclenchementOut(BaseModel):
    """L3 : formulaire de déclenchement. `au_declenchement` : le type exige la zone d'évacuation (C1, C2, C4, C5, C6,
    C9) ; sinon pas d'évacuation d'office."""

    territoire: TerritoireRef
    type_code: str
    au_declenchement: bool
    types_au_declenchement: list[str]
    centre_latitude: float | None
    centre_longitude: float | None
    modules: list[ModuleOptionOut]
    zones: list[ZoneOptionOut]
    communes: list[CommuneOptionOut]


# ------------------------------------------------------------------ IA3 : anomalies d'évacuation (loi 24-04, art. 3)

MotifEvacuationNonFaite = Literal[
    "acces_bloque",
    "moyens_insuffisants",
    "refus_population",
    "hebergement_indisponible",
    "danger_immediat",
    "autre",
]


class EvacuationNonFaiteIn(BaseModel):
    """Déclaration « évacuation non faite » par la Protection civile (module 1)."""

    model_config = ConfigDict(extra="forbid")

    motif_code: MotifEvacuationNonFaite
    precision: str = Field(default="", max_length=PRECISION_MAX)
    risque_loi_24_04: int | None = Field(default=None, ge=1, le=18)


class VerifierAnomalieIAIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    risque_loi_24_04: int | None = Field(default=None, ge=1, le=18)


class AnomalieEvacuationIAOut(BaseModel):
    id: int
    reference: str
    plan: PlanRef
    territoire: TerritoireRef
    type_anomalie: str
    gravite: str
    statut: str
    exercice: bool
    motif_code: str | None
    precision: str
    raison: str
    raison_ar: str | None
    recommandation_humaine: str
    recommandation_humaine_ar: str | None
    risques_loi_24_04: list[int]
    sources: list[str]
    declaree_par: ActeurOut | None
    signalee_le: datetime
    acquittee_par: ActeurOut | None
    acquittee_le: datetime | None
    destinataires_notifies: int
    action_automatique: bool = False
    mention_gouvernance: str
    mention_gouvernance_ar: str | None
    peut_acquitter: bool

    @classmethod
    def of(cls, a, service, user) -> "AnomalieEvacuationIAOut":
        from app.modules.evacuations.anomalies_ia import MENTION_GOUVERNANCE

        return cls(
            id=a.id,
            reference=a.reference,
            plan=PlanRef.of(a.plan),
            territoire=TerritoireRef.of(a.territoire),
            type_anomalie=a.type_anomalie,
            gravite=a.gravite,
            statut=a.statut,
            exercice=a.exercice,
            motif_code=a.motif_code,
            precision=a.precision or "",
            raison=a.raison,
            raison_ar=traduire_ar(a.raison),
            recommandation_humaine=a.recommandation_humaine or "",
            recommandation_humaine_ar=traduire_ar(a.recommandation_humaine),
            risques_loi_24_04=list(a.risques_loi_24_04 or []),
            sources=list(a.sources or []),
            declaree_par=ActeurOut.of(a.declaree_par),
            signalee_le=a.signalee_le,
            acquittee_par=ActeurOut.of(a.acquittee_par),
            acquittee_le=a.acquittee_le,
            destinataires_notifies=a.destinataires_notifies or 0,
            action_automatique=False,
            mention_gouvernance=MENTION_GOUVERNANCE,
            mention_gouvernance_ar=traduire_ar(MENTION_GOUVERNANCE),
            peut_acquitter=service.peut_acquitter(user, a),
        )


class VerificationAnomalieIAOut(BaseModel):
    anomalie_detectee: bool
    deja_signalee: bool
    anomalie: AnomalieEvacuationIAOut | None
    raison: str
    raison_ar: str | None
    recommandation_humaine: str
    recommandation_humaine_ar: str | None
    risques_loi_24_04: list[int]
    action_automatique: bool = False
    mention_gouvernance: str
    mention_gouvernance_ar: str | None
    sources: list[str]
