"""Schémas du suivi en direct (suite, tâche 13)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.postes_commandement.schemas import PositionIn
from app.modules.suivi_gps.service import POSITIONS_MAX


class PositionSuiviIn(PositionIn):
    """Position de l'appareil (GPS, avec l'accord du compte) ou point choisi sur la carte, avec son heure."""

    releve_le: datetime | None = None


class EnvoiIn(BaseModel):
    positions: list[PositionSuiviIn] = Field(min_length=1, max_length=POSITIONS_MAX)


class EnvoiOut(BaseModel):
    enregistrees: int
    ignorees: int
    refusees: int
    plans: list[int]


class PlanServiceOut(BaseModel):
    id: int
    libelle: str
    exercice: bool


class EtatSuiviOut(BaseModel):
    suivi_possible: bool
    en_service: bool
    plans: list[PlanServiceOut]
    accord: bool
    derniere_position_le: datetime | None

    @classmethod
    def of(cls, etat: dict) -> EtatSuiviOut:
        return cls(
            **{k: v for k, v in etat.items() if k != "plans"},
            plans=[PlanServiceOut(id=p.id, libelle=p.libelle, exercice=bool(p.exercice)) for p in etat["plans"]],
        )


class PositionVisibleOut(BaseModel):
    compte_id: int
    nom: str
    fonction: Literal["pco", "pcf", "agent"]
    module_numero: int | None
    module_nom: str | None
    latitude: float
    longitude: float
    source: str
    precision_m: int | None
    releve_le: datetime
    moi: bool

    @classmethod
    def of(cls, p, user_id: int) -> PositionVisibleOut:
        return cls(
            compte_id=p.compte_id, nom=p.compte.nom_complet, fonction=p.fonction,
            module_numero=p.module.numero if p.module else None, module_nom=p.module.nom if p.module else None,
            latitude=p.latitude, longitude=p.longitude, source=p.source, precision_m=p.precision_m,
            releve_le=p.releve_le, moi=p.compte_id == user_id,
        )


class SuiviPlanOut(BaseModel):
    plan_id: int
    actif: bool
    exercice: bool
    portee: Literal["autorite", "pcf", "pco"]
    positions: list[PositionVisibleOut]
    peut_telecharger: bool
    traces_supprimees_le: datetime | None
    rafraichissement_secondes: int
    lu_le: datetime

    @classmethod
    def of(cls, lecture: dict, user_id: int) -> SuiviPlanOut:
        plan = lecture["plan"]
        return cls(
            plan_id=plan.id, actif=plan.actif, exercice=bool(plan.exercice), portee=lecture["portee"],
            positions=[PositionVisibleOut.of(p, user_id) for p in lecture["positions"]],
            peut_telecharger=lecture["peut_telecharger"], traces_supprimees_le=lecture["traces_supprimees_le"],
            rafraichissement_secondes=lecture["rafraichissement_secondes"], lu_le=lecture["lu_le"],
        )


class AgentProcheOut(BaseModel):
    id: int
    nom_complet: str
    disponible: bool
    occupe: bool
    occupe_reel: bool = False
    distance_km: float | None
    position_le: datetime | None


class AgentsProchesOut(BaseModel):
    agents: list[AgentProcheOut]

    @classmethod
    def of(cls, lignes: list[dict]) -> AgentsProchesOut:
        return cls(
            agents=[
                AgentProcheOut(
                    id=x["agent"].id, nom_complet=x["agent"].nom_complet, disponible=bool(x["agent"].disponible),
                    occupe=x["occupe"], occupe_reel=x.get("occupe_reel", x["occupe"]), distance_km=x["distance_km"],
                    position_le=x["position"].releve_le if x["position"] else None,
                )
                for x in lignes
            ],
        )
