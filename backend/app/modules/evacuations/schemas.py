"""Schémas des évacuations (OC-12 C2, D28). Motifs et consignes : codes des listes prédéfinies (models.py)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.evacuations.models import PRECISION_MAX, RAYON_MAX, RAYON_MIN
from app.modules.journal.fonctions import fonction
from app.modules.plans.schemas import PlanRef
from app.modules.territoires.schemas import TerritoireRef

MotifEvacuation = Literal[
    "montee_eaux", "front_feu", "effondrement", "fuite_gaz", "glissement_terrain", "repliques", "autre"
]
ConsigneEvacuation = Literal[
    "point_regroupement", "itineraire", "vulnerables_dabord", "couper_gaz_electricite", "hebergement_provisoire",
    "transport_sans_vehicule", "recensement",
]
MotifRefus = Literal["danger_maitrise", "mise_a_l_abri", "zone_a_preciser", "accueil_insuffisant", "autre"]
MotifLevee = Literal["danger_ecarte", "zone_securisee", "retour_autorise", "autre"]


class EvacuationIn(BaseModel):
    """Proposition (PCO de la Protection civile) ou décision directe (autorité du plan). Zone du référentiel OU cercle
    (centre cliqué sur la carte et rayon) ; commune évacuée pour un plan de wilaya (sinon la plus proche du centre)."""

    model_config = ConfigDict(extra="forbid")

    zone_id: int | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    rayon_m: int | None = Field(default=None, ge=RAYON_MIN, le=RAYON_MAX)
    commune_id: int | None = None
    motif_code: MotifEvacuation
    precision: str = Field(default="", max_length=PRECISION_MAX)
    consignes: list[ConsigneEvacuation] = Field(default_factory=list, max_length=10)
    consigne_precision: str = Field(default="", max_length=PRECISION_MAX)
    # Modules à prévenir (vide : liste par défaut) ; le module 1 est toujours ajouté.
    modules: list[int] = Field(default_factory=list, max_length=13)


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
    # Droits du compte qui lit (le serveur les vérifie de nouveau à chaque action).
    peut_decider: bool
    peut_lever: bool
    peut_retirer: bool
    peut_accuser: bool
    accuse: bool

    @classmethod
    def of(cls, e, service, user, modules_par_numero: dict) -> "EvacuationOut":
        decideur = service.peut_decider(user, e.plan)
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
            peut_decider=decideur and e.etat == "proposee",
            peut_lever=decideur and e.etat == "decidee",
            peut_retirer=e.etat == "proposee" and e.proposee_par_id == user.id and e.plan.actif,
            peut_accuser=service.peut_accuser(user, e),
            accuse=service.accuse_de(user, e) is not None,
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
    # proposer (PCO de la Protection civile) | decider (autorité du plan)
    role: str
    centre_latitude: float | None
    centre_longitude: float | None
    modules: list[ModuleOptionOut]
    zones: list[ZoneOptionOut]
    communes: list[CommuneOptionOut]
