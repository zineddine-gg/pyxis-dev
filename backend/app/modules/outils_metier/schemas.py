"""Schémas des outils métier (Suite 9, tâche 67a)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.plans.engagement import PRECISION_MAX
from app.modules.hebergement.models import OccupationSite, SiteHebergement
from app.modules.outils_metier.models import (
    CHAMP_MAX,
    CONSIGNES_AXE,
    MODELES_COMMUNIQUE,
    MOTIFS_ANNULATION_ROTATION,
    MOTIFS_REFUS_COMMUNIQUE,
    PERSONNES_MAX,
    POINTS_AXE_MAX,
    VEHICULES_MAX,
    Communique,
    EtatAxe,
    EvacuationSite,
    RotationTransport,
)
from app.modules.outils_metier.schemas_terrain import DistributionCitoyenOut, EauCitoyenOut

ModeleCommunique = Literal["evacuation", "site_ouvert", "route_fermee", "numero_utile", "retour_normale", "dementi"]
EtatAxeCode = Literal["ferme", "devie", "degage"]
ConsigneAxe = Literal["eviter_axe", "suivre_deviation", "laisser_passage_secours", "circulation_retablie"]


class CommuniqueIn(BaseModel):
    modele_code: ModeleCommunique
    champs: dict[str, str] = Field(default_factory=dict)
    sms: bool = False


class MotifIn(BaseModel):
    motif_code: str = Field(min_length=1, max_length=30)
    precision: str = Field(default="", max_length=PRECISION_MAX)


class CommuniqueOut(BaseModel):
    id: int
    reference: str
    plan_id: int
    exercice: bool
    modele_code: str
    champs: dict[str, str]
    texte_fr: str
    texte_ar: str
    sms: bool
    etat: str
    redacteur_fonction: str
    cree_le: datetime
    decide_le: datetime | None
    motif_code: str | None
    motif_libelle: str | None
    motif_precision: str
    nb_citoyens: int

    @classmethod
    def of(cls, c: Communique) -> "CommuniqueOut":
        return cls(
            id=c.id, reference=c.reference, plan_id=c.plan_id, exercice=c.exercice, modele_code=c.modele_code,
            champs=c.champs or {}, texte_fr=c.texte_fr, texte_ar=c.texte_ar, sms=c.sms, etat=c.etat,
            redacteur_fonction=c.redacteur_fonction, cree_le=c.cree_le, decide_le=c.decide_le, motif_code=c.motif_code,
            motif_libelle=MOTIFS_REFUS_COMMUNIQUE.get(c.motif_code) if c.motif_code else None,
            motif_precision=c.motif_precision or "", nb_citoyens=c.nb_citoyens,
        )


class ModeleOut(BaseModel):
    code: str
    champs: list[str]
    fr: str
    ar: str


class CommuniquesPlanOut(BaseModel):
    plan_id: int
    exercice: bool
    peut_rediger: bool
    peut_valider: bool
    modeles: list[ModeleOut]
    motifs_refus: dict[str, str]
    communiques: list[CommuniqueOut]


def modeles() -> list[ModeleOut]:
    return [ModeleOut(code=k, champs=v["champs"], fr=v["fr"], ar=v["ar"]) for k, v in MODELES_COMMUNIQUE.items()]


# ---------------------------------------------------------------- axes


class AxeIn(BaseModel):
    nom: str = Field(min_length=1, max_length=CHAMP_MAX)
    points: list[list[float]] = Field(min_length=2, max_length=POINTS_AXE_MAX)
    etat: EtatAxeCode
    deviation: str = Field(default="", max_length=CHAMP_MAX)
    consigne_code: ConsigneAxe


class EtatAxeIn(BaseModel):
    etat: EtatAxeCode
    deviation: str = Field(default="", max_length=CHAMP_MAX)
    consigne_code: ConsigneAxe


class AxeOut(BaseModel):
    id: int
    plan_id: int
    exercice: bool
    module_numero: int
    nom: str
    points: list[list[float]]
    etat: str
    deviation: str
    consigne_code: str
    consigne_fr: str
    consigne_ar: str
    maj_le: datetime
    maj_fonction: str

    @classmethod
    def of(cls, a: EtatAxe) -> "AxeOut":
        consigne = CONSIGNES_AXE.get(a.consigne_code, {"fr": "", "ar": ""})
        return cls(
            id=a.id, plan_id=a.plan_id, exercice=a.exercice, module_numero=a.module.numero, nom=a.nom,
            points=a.points or [], etat=a.etat, deviation=a.deviation or "", consigne_code=a.consigne_code,
            consigne_fr=consigne["fr"], consigne_ar=consigne["ar"], maj_le=a.maj_le, maj_fonction=a.maj_fonction,
        )


class AxesPlanOut(BaseModel):
    plan_id: int
    exercice: bool
    peut_ecrire: bool
    module_numero: int | None
    consignes: dict[str, dict[str, str]]
    consignes_par_etat: dict[str, list[str]]
    axes: list[AxeOut]


# ---------------------------------------------------------------- rotations


class RotationIn(BaseModel):
    site_id: int
    evacuation_id: int | None = None
    depart: str = Field(min_length=1, max_length=CHAMP_MAX)
    personnes: int = Field(ge=1, le=PERSONNES_MAX)
    vehicules: int = Field(ge=1, le=VEHICULES_MAX)


class RotationOut(BaseModel):
    id: int
    reference: str
    plan_id: int
    exercice: bool
    site_id: int
    evacuation_id: int | None
    depart: str
    personnes: int
    vehicules: int
    etat: str
    cree_le: datetime
    parti_le: datetime | None
    arrive_le: datetime | None
    annule_le: datetime | None
    motif_code: str | None
    motif_libelle: str | None

    @classmethod
    def of(cls, r: RotationTransport) -> "RotationOut":
        return cls(
            id=r.id, reference=r.reference, plan_id=r.plan_id, exercice=r.exercice, site_id=r.site_id,
            evacuation_id=r.evacuation_id, depart=r.depart, personnes=r.personnes, vehicules=r.vehicules, etat=r.etat,
            cree_le=r.cree_le, parti_le=r.parti_le, arrive_le=r.arrive_le, annule_le=r.annule_le,
            motif_code=r.motif_code,
            motif_libelle=MOTIFS_ANNULATION_ROTATION.get(r.motif_code) if r.motif_code else None,
        )


class RotationsPlanOut(BaseModel):
    plan_id: int
    exercice: bool
    peut_ecrire: bool
    motifs_annulation: dict[str, str]
    rotations: list[RotationOut]


# ---------------------------------------------------------------- évacuation → site


class LienEvacuationIn(BaseModel):
    evacuation_id: int
    personnes_prevues: int = Field(ge=0, le=100_000)


class LienEvacuationOut(BaseModel):
    id: int
    evacuation_id: int
    evacuation_reference: str
    zone_libelle: str
    site_id: int
    personnes_prevues: int
    lie_le: datetime

    @classmethod
    def of(cls, lien: EvacuationSite, evacuation) -> "LienEvacuationOut":
        return cls(
            id=lien.id, evacuation_id=lien.evacuation_id,
            evacuation_reference=evacuation.reference if evacuation else "",
            zone_libelle=evacuation.zone_libelle if evacuation else "", site_id=lien.site_id,
            personnes_prevues=lien.personnes_prevues, lie_le=lien.lie_le,
        )


# ---------------------------------------------------------------- citoyen


class SiteCitoyenOut(BaseModel):
    id: int
    nom: str
    latitude: float | None
    longitude: float | None
    places_libres: int

    @classmethod
    def of(cls, s: SiteHebergement, o: OccupationSite) -> "SiteCitoyenOut":
        return cls(id=s.id, nom=s.nom, latitude=s.latitude, longitude=s.longitude,
                   places_libres=max(0, s.capacite - o.occupation))


class CommuniqueCitoyenOut(BaseModel):
    id: int
    reference: str
    texte_fr: str
    texte_ar: str
    envoye_le: datetime | None


class AxeCitoyenOut(BaseModel):
    id: int
    nom: str
    points: list[list[float]]
    etat: str
    deviation: str
    consigne_fr: str
    consigne_ar: str


class OutilsCitoyenOut(BaseModel):
    communiques: list[CommuniqueCitoyenOut]
    sites: list[SiteCitoyenOut]
    axes: list[AxeCitoyenOut]
    # Tâche 67b : secteurs où l'eau du robinet n'est pas potable (consigne) et points de distribution ouverts.
    eau: list[EauCitoyenOut] = []
    distributions: list[DistributionCitoyenOut] = []


# ---------------------------------------------------------------- droits (onglets du plan)


class DroitOutil(BaseModel):
    lire: bool
    ecrire: bool


class DroitsOutilsOut(BaseModel):
    plan_id: int
    communiques: DroitOutil
    valider_communiques: bool
    axes: DroitOutil
    rotations: DroitOutil
    evacuations_sites: DroitOutil
    # Tâche 67b.
    reseaux: DroitOutil
    distributions: DroitOutil
    sante: DroitOutil
    degats: DroitOutil
