"""Routes HTTP du tableau de bord KPI."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.access.dependencies import require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.modules.auth.models import User
from app.modules.kpi.service import kpi_tableau_debord

router = APIRouter(prefix="/api/kpi", tags=["KPI"])


@router.get("/tableau-de-bord", response_model=dict)
def tableau_de_bord(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission(Perm.KPI_LIRE)),
) -> dict:
    """Tableau de bord des KPI : signalements, gravité, temps de réponse, modules."""

    return kpi_tableau_debord(request, db, current_user)
