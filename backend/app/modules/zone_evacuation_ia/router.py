"""Routes de la zone d'évacuation proposée (suite 10, tâche 70). Lecture seule : la proposition ne décide rien ; la
décision passe par les routes existantes (acceptation de la demande, déclenchement, évacuation pendant le plan)."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.access.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.zone_evacuation_ia.schemas import PropositionZoneOut
from app.modules.zone_evacuation_ia.service import ZoneEvacuationService

router = APIRouter(prefix="/api/zone-evacuation", tags=["Zone d'évacuation proposée"])


@router.get("/demandes/{demande_id}", response_model=PropositionZoneOut)
def propose_for_request(
    demande_id: int, type_code: str | None = None, db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Acceptation d'une demande de déclenchement : zone proposée autour du lieu du signalement. 409 pendant un exercice
    (IA d'aide muette, lot 1)."""
    return ZoneEvacuationService(db).pour_demande(demande_id, user, type_code)


@router.get("/plans/{plan_id}", response_model=PropositionZoneOut)
def propose_for_plan(plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Évacuation décidée pendant le plan, par l'autorité du plan."""
    return ZoneEvacuationService(db).pour_plan(plan_id, user)


@router.get("/declenchement", response_model=PropositionZoneOut)
def propose_for_trigger(type_code: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Déclenchement direct (sans demande) : centre du territoire de l'autorité."""
    return ZoneEvacuationService(db).pour_declenchement(user, type_code)
