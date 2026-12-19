"""Schémas de la suite 9, tâche 67b : réseaux, distribution, santé (en chiffres), dégâts."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.outils_metier.models import CHAMP_MAX, PRECISION_MAX
from app.modules.outils_metier.models_terrain import (
    CONSIGNES_EAU,
    RESEAUX,
    Degat,
    EtatReseau,
    EvacuationSanitaire,
    PlacesHopital,
    PointDistribution,
    RapportDegats,
)

ReseauCode = Literal["electricite", "gaz", "eau", "telecom"]
EtatReseauCode = Literal["normal", "perturbe", "coupe"]
QualiteEau = Literal["potable", "a_bouillir", "non_potable"]
NatureDistribution = Literal["eau", "vivres", "non_alimentaire"]
CategorieDegat = Literal["habitations", "batiments_publics", "routes_ouvrages", "reseaux", "agriculture", "commerces"]
GraviteDegat = Literal["legers", "moyens", "graves", "detruit"]


def _consigne(qualite: str | None) -> dict[str, str]:
    return CONSIGNES_EAU.get(qualite or "", {"fr": "", "ar": ""})


# ---------------------------------------------------------------- réseaux


class ReseauIn(BaseModel):
    reseau: ReseauCode
    secteur: str = Field(min_length=1, max_length=CHAMP_MAX)
    etat: EtatReseauCode
    qualite: QualiteEau | None = None
    foyers_touches: int | None = Field(default=None, ge=0)


class EtatReseauIn(BaseModel):
    etat: EtatReseauCode
    qualite: QualiteEau | None = None
    foyers_touches: int | None = Field(default=None, ge=0)


class ReseauOut(BaseModel):
    id: int
    plan_id: int
    exercice: bool
    module_numero: int
    reseau: str
    secteur: str
    etat: str
    qualite: str | None
    foyers_touches: int | None
    consigne_fr: str
    consigne_ar: str
    maj_le: datetime
    maj_fonction: str

    @classmethod
    def of(cls, r: EtatReseau) -> "ReseauOut":
        c = _consigne(r.qualite)
        return cls(id=r.id, plan_id=r.plan_id, exercice=r.exercice, module_numero=r.module.numero, reseau=r.reseau,
                   secteur=r.secteur, etat=r.etat, qualite=r.qualite, foyers_touches=r.foyers_touches,
                   consigne_fr=c["fr"], consigne_ar=c["ar"], maj_le=r.maj_le, maj_fonction=r.maj_fonction)


class ReseauxPlanOut(BaseModel):
    plan_id: int
    exercice: bool
    # Réseaux dont ce compte tient l'état (vide s'il ne fait que lire).
    reseaux_ecriture: list[str]
    consignes_eau: dict[str, dict[str, str]]
    reseaux: list[ReseauOut]


def reseaux_du_module(numero: int | None) -> list[str]:
    return [code for code, r in RESEAUX.items() if r["module"] == numero]


# ---------------------------------------------------------------- distribution


class DistributionIn(BaseModel):
    nom: str = Field(min_length=1, max_length=CHAMP_MAX)
    nature: NatureDistribution
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class EtatDistributionIn(BaseModel):
    ouvert: bool
    personnes_servies: int = Field(ge=0)


class DistributionOut(BaseModel):
    id: int
    plan_id: int
    exercice: bool
    module_numero: int
    nom: str
    nature: str
    latitude: float
    longitude: float
    ouvert: bool
    personnes_servies: int
    maj_le: datetime
    maj_fonction: str

    @classmethod
    def of(cls, p: PointDistribution) -> "DistributionOut":
        return cls(id=p.id, plan_id=p.plan_id, exercice=p.exercice, module_numero=p.module.numero, nom=p.nom,
                   nature=p.nature, latitude=p.latitude, longitude=p.longitude, ouvert=p.ouvert,
                   personnes_servies=p.personnes_servies, maj_le=p.maj_le, maj_fonction=p.maj_fonction)


class DistributionsPlanOut(BaseModel):
    plan_id: int
    exercice: bool
    module_numero: int | None
    # Natures que ce compte peut ouvrir (module 5 : toutes ; module 9 : l'eau).
    natures_ecriture: list[str]
    points: list[DistributionOut]


# ---------------------------------------------------------------- santé (en chiffres)


class HopitalIn(BaseModel):
    etablissement: str = Field(min_length=1, max_length=CHAMP_MAX)
    lits_total: int = Field(ge=0)
    lits_libres: int = Field(ge=0)


class PlacesIn(BaseModel):
    lits_total: int = Field(ge=0)
    lits_libres: int = Field(ge=0)


class EvacuationSanitaireIn(BaseModel):
    hopital_id: int
    depart: str = Field(min_length=1, max_length=CHAMP_MAX)
    blesses: int = Field(ge=1)


class HopitalOut(BaseModel):
    id: int
    etablissement: str
    lits_total: int
    lits_libres: int
    maj_le: datetime
    maj_fonction: str

    @classmethod
    def of(cls, h: PlacesHopital) -> "HopitalOut":
        return cls(id=h.id, etablissement=h.etablissement, lits_total=h.lits_total, lits_libres=h.lits_libres,
                   maj_le=h.maj_le, maj_fonction=h.maj_fonction)


class EvacuationSanitaireOut(BaseModel):
    id: int
    reference: str
    hopital_id: int
    etablissement: str
    depart: str
    blesses: int
    etat: str
    cree_le: datetime
    arrive_le: datetime | None

    @classmethod
    def of(cls, e: EvacuationSanitaire) -> "EvacuationSanitaireOut":
        return cls(id=e.id, reference=e.reference, hopital_id=e.hopital_id, etablissement=e.hopital.etablissement,
                   depart=e.depart, blesses=e.blesses, etat=e.etat, cree_le=e.cree_le, arrive_le=e.arrive_le)


class SantePlanOut(BaseModel):
    plan_id: int
    exercice: bool
    peut_ecrire: bool
    lits_total: int
    lits_libres: int
    blesses_en_route: int
    hopitaux: list[HopitalOut]
    evacuations: list[EvacuationSanitaireOut]


# ---------------------------------------------------------------- dégâts


class DegatIn(BaseModel):
    lieu: str = Field(min_length=1, max_length=CHAMP_MAX)
    categorie: CategorieDegat
    gravite: GraviteDegat
    nombre: int = Field(ge=1)
    cout_estime: int | None = Field(default=None, ge=0)


class CorrectionDegatIn(BaseModel):
    gravite: GraviteDegat
    nombre: int = Field(ge=1)
    cout_estime: int | None = Field(default=None, ge=0)


class RapportDegatsIn(BaseModel):
    observation: str = Field(default="", max_length=PRECISION_MAX)


class DegatOut(BaseModel):
    id: int
    lieu: str
    categorie: str
    gravite: str
    nombre: int
    cout_estime: int | None
    maj_le: datetime
    maj_fonction: str

    @classmethod
    def of(cls, d: Degat) -> "DegatOut":
        return cls(id=d.id, lieu=d.lieu, categorie=d.categorie, gravite=d.gravite, nombre=d.nombre,
                   cout_estime=d.cout_estime, maj_le=d.maj_le, maj_fonction=d.maj_fonction)


class RapportDegatsOut(BaseModel):
    id: int
    reference: str
    totaux: dict
    observation: str
    remis_le: datetime
    remis_fonction: str

    @classmethod
    def of(cls, r: RapportDegats) -> "RapportDegatsOut":
        return cls(id=r.id, reference=r.reference, totaux=r.totaux or {}, observation=r.observation or "",
                   remis_le=r.remis_le, remis_fonction=r.remis_fonction)


class DegatsPlanOut(BaseModel):
    plan_id: int
    exercice: bool
    peut_ecrire: bool
    totaux: dict
    lignes: list[DegatOut]
    rapports: list[RapportDegatsOut]


# ---------------------------------------------------------------- citoyen


class EauCitoyenOut(BaseModel):
    id: int
    secteur: str
    qualite: str
    consigne_fr: str
    consigne_ar: str

    @classmethod
    def of(cls, r: EtatReseau) -> "EauCitoyenOut":
        c = _consigne(r.qualite)
        return cls(id=r.id, secteur=r.secteur, qualite=r.qualite or "", consigne_fr=c["fr"], consigne_ar=c["ar"])


class DistributionCitoyenOut(BaseModel):
    id: int
    nom: str
    nature: str
    latitude: float
    longitude: float

    @classmethod
    def of(cls, p: PointDistribution) -> "DistributionCitoyenOut":
        return cls(id=p.id, nom=p.nom, nature=p.nature, latitude=p.latitude, longitude=p.longitude)
