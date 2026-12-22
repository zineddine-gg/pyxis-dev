"""Schémas des postes de commandement (L4, EQ02-453) : tentes des PCO et poste fixe du PCF."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.journal.fonctions import fonction
from app.modules.postes_commandement.lieux import lieux_fixes
from app.modules.postes_commandement.models import (
    PRECISION_MAX,
    PosteCommandement,
    PositionPoste,
    PresenceTente,
)
from app.modules.postes_commandement.service import libelle_emplacement, libelle_motif

EmplacementTente = Literal["pres_sinistre", "acces_routier", "place_publique", "terrain_degage", "autre"]
EmplacementFixe = Literal["siege_autorite", "siege_protection_civile", "daira", "centre_culturel"]
MotifDeplacement = Literal["evolution_sinistre", "securite", "acces", "rapprochement", "autre"]
MotifFermeture = Literal["intervention_terminee", "regroupement", "autre"]
MotifDepart = Literal["mission_terminee", "retour_module", "autre"]


class PositionIn(BaseModel):
    """GPS de l'appareil (avec l'accord du compte) ou point choisi sur la carte."""

    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    source: Literal["gps", "carte"]
    # Précision annoncée par le GPS (mètres) ; ignorée pour un point choisi sur la carte.
    precision_m: int | None = Field(default=None, ge=0, le=100_000)

    def valeurs(self) -> dict:
        return self.model_dump()


class TenteIn(BaseModel):
    position: PositionIn
    emplacement: EmplacementTente
    precision: str = Field(default="", max_length=PRECISION_MAX)


class DeplacementIn(BaseModel):
    position: PositionIn
    motif: MotifDeplacement
    precision: str = Field(default="", max_length=PRECISION_MAX)


class FermetureIn(BaseModel):
    motif: MotifFermeture
    precision: str = Field(default="", max_length=PRECISION_MAX)


class DepartIn(BaseModel):
    motif: MotifDepart
    precision: str = Field(default="", max_length=PRECISION_MAX)


class PosteFixeIn(BaseModel):
    """Lieu choisi dans la liste du territoire (`lieux_fixes`) ; changement de place : `motif` en plus. La position est
    celle du lieu : elle n'est jamais envoyée par l'écran."""

    emplacement: EmplacementFixe
    motif: MotifDeplacement | None = None
    precision: str = Field(default="", max_length=PRECISION_MAX)


class AccordIn(BaseModel):
    accord: bool


class AccordOut(BaseModel):
    accord: bool
    donne_le: datetime | None = None


class PositionOut(BaseModel):
    latitude: float
    longitude: float
    source: str
    precision_m: int | None
    motif_code: str
    motif: str
    auteur: str  # fonction de l'auteur au moment de la lecture (jamais un nom seul)
    cree_le: datetime

    @classmethod
    def of(cls, p: PositionPoste) -> PositionOut:
        return cls(
            latitude=p.latitude, longitude=p.longitude, source=p.source, precision_m=p.precision_m,
            motif_code=p.motif_code, motif=p.motif or libelle_motif(p.motif_code), auteur=fonction(p.auteur),
            cree_le=p.cree_le,
        )


class PresenceOut(BaseModel):
    id: int
    pco_id: int
    nom: str
    fonction: str
    module_numero: int
    module_nom: str
    territoire_nom: str
    arrivee_le: datetime
    depart_le: datetime | None
    motif_depart_code: str | None
    motif_depart: str | None
    # Direction du PCO : « directeur » (Protection civile), « delegation » (son suppléant, sans lui), sinon vide.
    role_pco: Literal["directeur", "delegation"] | None = None

    @classmethod
    def of(cls, p: PresenceTente) -> PresenceOut:
        return cls(
            id=p.id, pco_id=p.pco_id, nom=p.pco.nom_complet, fonction=fonction(p.pco), module_numero=p.module.numero,
            module_nom=p.module.nom, territoire_nom=p.territoire.nom, arrivee_le=p.arrivee_le, depart_le=p.depart_le,
            motif_depart_code=p.motif_depart_code, motif_depart=p.motif_depart,
            role_pco=p.poste.direction_pco().get(p.id),
        )


class ActionsTenteOut(BaseModel):
    gerer: bool = False
    rejoindre: bool = False
    quitter: bool = False


class PosteOut(BaseModel):
    id: int
    plan_id: int
    nature: Literal["tente", "fixe"]
    territoire_id: int
    territoire_nom: str
    module_numero: int | None
    latitude: float
    longitude: float
    source: str
    precision_m: int | None
    emplacement_code: str
    emplacement: str
    emplacement_precision: str
    installe_par: str
    installe_le: datetime
    deplace_le: datetime | None
    ouvert: bool
    ferme_le: datetime | None
    motif_fermeture_code: str | None
    motif_fermeture: str | None
    presences: list[PresenceOut]
    # Du plus récent au plus ancien : la première ligne est la position actuelle.
    historique: list[PositionOut]
    actions: ActionsTenteOut = Field(default_factory=ActionsTenteOut)

    @classmethod
    def of(cls, p: PosteCommandement, actions: dict | None = None) -> PosteOut:
        return cls(
            id=p.id, plan_id=p.plan_id, nature=p.nature, territoire_id=p.territoire_id, territoire_nom=p.territoire.nom,
            module_numero=p.module.numero if p.module is not None else None, latitude=p.latitude,
            longitude=p.longitude, source=p.source, precision_m=p.precision_m, emplacement_code=p.emplacement_code,
            emplacement=libelle_emplacement(p), emplacement_precision=p.emplacement_precision or "",
            installe_par=fonction(p.installe_par), installe_le=p.installe_le, deplace_le=p.deplace_le,
            ouvert=p.ouvert, ferme_le=p.ferme_le, motif_fermeture_code=p.motif_fermeture_code,
            motif_fermeture=p.motif_fermeture,
            presences=[PresenceOut.of(x) for x in sorted(p.presences, key=lambda x: (x.depart_le is not None, x.id))],
            historique=[PositionOut.of(x) for x in sorted(p.positions, key=lambda x: x.id, reverse=True)],
            actions=ActionsTenteOut(**(actions or {})),
        )


class PcfOut(BaseModel):
    """PCF attendu au poste fixe : directeur compétent d'un module mobilisé."""

    module_numero: int
    module_nom: str
    nom: str
    fonction: str


class LieuFixeOut(BaseModel):
    """Lieu prédéfini du poste fixe. `source` : « lieu » (position connue) ou « centre » (centre du territoire)."""

    code: str
    latitude: float
    longitude: float
    source: str


class PostesPlanOut(BaseModel):
    plan_id: int
    plan_libelle: str
    actif: bool
    tentes: list[PosteOut]
    poste_fixe: PosteOut | None
    lieux_fixes: list[LieuFixeOut]
    pcf: list[PcfOut]
    peut_installer: bool
    peut_poste_fixe: bool
    dans_tente: int | None
    accord_position: bool

    @classmethod
    def of(cls, d: dict) -> PostesPlanOut:
        plan = d["plan"]
        return cls(
            plan_id=plan.id, plan_libelle=plan.libelle, actif=plan.actif,
            tentes=[PosteOut.of(t, d["actions"].get(t.id)) for t in d["tentes"]],
            poste_fixe=PosteOut.of(d["poste_fixe"]) if d["poste_fixe"] is not None else None,
            lieux_fixes=[
                LieuFixeOut(code=x.code, latitude=x.latitude, longitude=x.longitude, source=x.source)
                for x in lieux_fixes(plan.territoire)
            ],
            pcf=[PcfOut(module_numero=m.numero, module_nom=m.nom, nom=u.nom_complet, fonction=fonction(u))
                 for m, u in d["pcf"]],
            peut_installer=d["peut_installer"], peut_poste_fixe=d["peut_poste_fixe"], dans_tente=d["dans_tente"],
            accord_position=d["accord_position"],
        )


class PosteCarteOut(BaseModel):
    """Poste ouvert d'un plan déclenché, pour la carte de la situation."""

    plan_id: int
    plan_libelle: str
    # Plan d'exercice : la carte de la situation le marque pour ne pas le confondre avec une vraie crise.
    exercice: bool = False
    poste: PosteOut
