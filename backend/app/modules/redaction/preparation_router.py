"""Suite 13, tâche 100 : routes de ce qui doit être prêt avant la soumission du plan (voir `preparation`)."""

from datetime import datetime

from fastapi import APIRouter, Depends, File, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.access.dependencies import require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.modules.auth.models import User
from app.modules.redaction.models import PlanOrsec
from app.modules.redaction.preparation import SYNTHESE_MAX, SYNTHESE_MIN, PreparationService, nombre_evenements, zones

router = APIRouter(prefix="/api/plans-orsec", tags=["Rédaction du plan ORSEC"])

_lecture = require_permission(Perm.PLAN_COORDONNER, Perm.FICHE_REDIGER, Perm.PLAN_APPROUVER, Perm.FICHE_LIRE)
_sg = require_permission(Perm.PLAN_COORDONNER)


class PreparationOut(BaseModel):
    zones: int
    evenements: int
    aucune_catastrophe_le: datetime | None
    synthese: str | None
    synthese_le: datetime | None
    # Type du document joint (application/pdf, image/jpeg, image/png), absent sans document.
    piece: str | None
    peut_modifier: bool
    synthese_min: int = SYNTHESE_MIN
    synthese_max: int = SYNTHESE_MAX

    @classmethod
    def of(cls, plan: PlanOrsec, user: User, service: PreparationService) -> "PreparationOut":
        scans = service.redaction.scans
        return cls(
            zones=len(zones(plan)), evenements=nombre_evenements(service.db, plan),
            aucune_catastrophe_le=plan.aucune_catastrophe_le, synthese=plan.synthese_risques,
            synthese_le=plan.synthese_le,
            piece=scans.media_type(plan.synthese_fichier) if scans.path(plan.synthese_fichier) else None,
            peut_modifier=service.peut_modifier(user, plan),
        )


class AucuneCatastropheIn(BaseModel):
    declare: bool


class SyntheseIn(BaseModel):
    # Un peu plus large que la limite : le message clair vient du service.
    texte: str | None = Field(default=None, max_length=SYNTHESE_MAX * 2)


@router.get("/{plan_id}/preparation", response_model=PreparationOut)
def preparation(plan_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> PreparationOut:
    service = PreparationService(db)
    return PreparationOut.of(service.plan(user, plan_id), user, service)


@router.put("/{plan_id}/preparation/aucune-catastrophe", response_model=PreparationOut)
def aucune_catastrophe(plan_id: int, data: AucuneCatastropheIn, db: Session = Depends(get_db),
                       user: User = Depends(_sg)) -> PreparationOut:
    service = PreparationService(db)
    return PreparationOut.of(service.declarer_aucune_catastrophe(user, plan_id, data.declare), user, service)


@router.put("/{plan_id}/preparation/synthese", response_model=PreparationOut)
def synthese(plan_id: int, data: SyntheseIn, db: Session = Depends(get_db), user: User = Depends(_sg)) -> PreparationOut:
    service = PreparationService(db)
    return PreparationOut.of(service.ecrire_synthese(user, plan_id, data.texte), user, service)


@router.post("/{plan_id}/preparation/synthese/piece", response_model=PreparationOut, status_code=status.HTTP_201_CREATED)
def joindre(plan_id: int, fichier: UploadFile = File(...), db: Session = Depends(get_db),
            user: User = Depends(_sg)) -> PreparationOut:
    service = PreparationService(db)
    return PreparationOut.of(service.joindre_synthese(user, plan_id, fichier.file, fichier.content_type), user, service)


@router.delete("/{plan_id}/preparation/synthese/piece", response_model=PreparationOut)
def retirer(plan_id: int, db: Session = Depends(get_db), user: User = Depends(_sg)) -> PreparationOut:
    service = PreparationService(db)
    return PreparationOut.of(service.retirer_piece(user, plan_id), user, service)


@router.get("/{plan_id}/preparation/synthese/piece")
def piece(plan_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> FileResponse:
    """Document joint : mêmes droits que la lecture du plan entier."""
    chemin, media, nom = PreparationService(db).piece(user, plan_id)
    return FileResponse(chemin, media_type=media, filename=nom)
