"""Suite 6, partie B : routes du conseiller. Lecture seule ici (dossier de situation) ; rien ne déclenche d'action."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_current_user
from app.core.database import get_db
from app.modules.auth.models import User
from app.modules.conseil_ia import dossier as dossier_situation

conseil_router = APIRouter(prefix="/api/conseil", tags=["Conseiller IA"])


@conseil_router.get("/plans/{plan_id}/dossier")
def lire_dossier(plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    """Le dossier de situation du plan, avec les droits du compte (403/404 comme les écrans du plan)."""
    return dossier_situation.construire(db, user, plan_id).en_dict()
