"""L5 : routes du suivi des mesures de relèvement d'un plan (droits contrôlés par ReleveService)."""

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_current_user
from app.core.database import get_db
from app.modules.auth.models import User
from app.modules.releve.service import ReleveService

router = APIRouter(prefix="/api/plans", tags=["Relèvement"])


class SuiviModuleOut(BaseModel):
    numero: int
    nom: str
    nom_arabe: str = ""
    mobilise: bool
    peut_avancer: bool = False
    etat: str
    etat_libelle: str
    commentaire: str | None
    maj_le: str | None
    peut_modifier: bool


class MesureOut(BaseModel):
    code: str
    libelle: str
    faits: int
    total: int
    modules: list[SuiviModuleOut]


class ReleveOut(BaseModel):
    plan_id: int
    reference: str
    libelle: str
    actif: bool
    phase: str
    en_releve: bool
    mesures: list[MesureOut]


class SuiviIn(BaseModel):
    etat: Literal["non_commence", "en_cours", "fait"]
    commentaire: str | None = Field(default=None, max_length=1000)


@router.get("/{plan_id}/releve", response_model=ReleveOut)
def lire(plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> ReleveOut:
    return ReleveOut(**ReleveService(db).lire(plan_id, user))


@router.put("/{plan_id}/releve/{mesure}", response_model=ReleveOut)
def modifier(plan_id: int, mesure: str, body: SuiviIn, db: Session = Depends(get_db),
             user: User = Depends(get_current_user)) -> ReleveOut:
    return ReleveOut(**ReleveService(db).modifier(plan_id, user, mesure, body.etat, body.commentaire))
