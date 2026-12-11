"""Routes du plan d'intervention inondation : référentiel (tout compte), information publique, suivi des démarches."""

from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_current_user, require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.modules.auth.models import User
from app.modules.inondation.service import InondationService

router = APIRouter(prefix="/api/inondation", tags=["Plan inondation"])

_lecture = require_permission(Perm.PLAN_LIRE, Perm.AGENT_TACHES, Perm.ZONE_RISQUE_LIRE)


class ActionOut(BaseModel):
    code: str
    libelle: str
    fait: bool
    fait_par: str | None
    fait_le: datetime | None


class PhaseSuiviOut(BaseModel):
    code: str
    faites: int
    total: int
    peut_cocher: bool
    actions: list[ActionOut]


class ModuleSuiviOut(BaseModel):
    numero: int
    nom: str
    fiche: str
    mobilise: bool
    faites: int
    total: int
    est_mon_module: bool
    phases: list[PhaseSuiviOut]


class SuiviOut(BaseModel):
    plan_id: int
    reference: str
    libelle: str
    actif: bool
    phase: str
    exercice: bool
    declenche_le: datetime
    modules: list[ModuleSuiviOut]


class PlanRefOut(BaseModel):
    id: int
    reference: str
    libelle: str
    phase: str
    exercice: bool
    declenche_le: datetime


class CocherIn(BaseModel):
    module: int = Field(ge=1, le=13)
    code: str = Field(min_length=3, max_length=24)
    fait: bool = True


@router.get("/referentiel")
def referentiel(db: Session = Depends(get_db), _: User = Depends(_lecture)) -> dict:
    """Le plan de la DPC : déclencheurs, phases et actions, modules engagés, sites d'hébergement."""
    return InondationService(db).referentiel()


@router.get("/public")
def public(db: Session = Depends(get_db)) -> dict:
    """Information de la population (route publique) : sites d'hébergement, secours, voies inondées."""
    return InondationService(db).public()


@router.get("/plans", response_model=list[PlanRefOut])
def plans(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[PlanRefOut]:
    """Plans « Inondations » actifs visibles par le compte (pour ouvrir le suivi des démarches)."""
    return [PlanRefOut(id=p.id, reference=p.reference, libelle=p.libelle, phase=p.phase, exercice=p.exercice,
                       declenche_le=p.declenche_le) for p in InondationService(db).plans_inondation(user)]


@router.get("/plans/{plan_id}", response_model=SuiviOut)
def suivi(plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> SuiviOut:
    return SuiviOut(**InondationService(db).suivi(user, plan_id))


@router.post("/plans/{plan_id}/actions", response_model=SuiviOut)
def cocher(plan_id: int, body: CocherIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> SuiviOut:
    return SuiviOut(**InondationService(db).cocher(user, plan_id, body.module, body.code, body.fait))
