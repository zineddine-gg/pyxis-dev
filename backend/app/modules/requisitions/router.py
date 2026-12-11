"""Routes du registre des réquisitions (L4, EQ02-454 ; décret 19-59, art. 42 ; loi 24-04, art. 70)."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_current_user
from app.core.database import get_db
from app.modules.auth.models import User
from app.modules.requisitions.schemas import RegistreOut, RequisitionIn, RequisitionOut, RestitutionIn
from app.modules.requisitions.service import RequisitionService

plan_requisitions_router = APIRouter(prefix="/api/plans/{plan_id}/requisitions", tags=["Réquisitions"])
requisitions_router = APIRouter(prefix="/api/requisitions", tags=["Réquisitions"])


@plan_requisitions_router.get("", response_model=RegistreOut)
def registre(plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> RegistreOut:
    """Registre du plan : autorité (et son représentant) et PCF des modules mobilisés."""
    plan, lignes, peut_gerer = RequisitionService(db).lire(plan_id, user)
    return RegistreOut(plan_id=plan.id, actif=plan.actif, exercice=bool(plan.exercice), peut_gerer=peut_gerer,
                       requisitions=[RequisitionOut.of(r) for r in lignes])


@plan_requisitions_router.post("", response_model=RequisitionOut, status_code=status.HTTP_201_CREATED)
def enregistrer(
    plan_id: int, data: RequisitionIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> RequisitionOut:
    return RequisitionOut.of(RequisitionService(db).enregistrer(plan_id, user, data.model_dump()))


@requisitions_router.post("/{requisition_id}/restituer", response_model=RequisitionOut)
def restituer(
    requisition_id: int, data: RestitutionIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> RequisitionOut:
    return RequisitionOut.of(RequisitionService(db).restituer(requisition_id, user, data.model_dump()))
