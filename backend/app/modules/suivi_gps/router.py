"""Routes du suivi en direct (suite, tâche 13 ; choix de l'application, voir service.py)."""

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_current_user
from app.core.database import get_db
from app.core.piece_jointe import piece_jointe
from app.modules.auth.models import User
from app.modules.suivi_gps.schemas import AgentsProchesOut, EnvoiIn, EnvoiOut, EtatSuiviOut, SuiviPlanOut
from app.modules.suivi_gps.service import SuiviService

suivi_router = APIRouter(prefix="/api/suivi", tags=["Suivi en direct"])
plan_suivi_router = APIRouter(prefix="/api/plans/{plan_id}/suivi", tags=["Suivi en direct"])


@suivi_router.get("/etat", response_model=EtatSuiviOut)
def etat(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> EtatSuiviOut:
    """En service ou non, plans concernés, accord GPS, dernière position envoyée."""
    return EtatSuiviOut.of(SuiviService(db).etat(user))


@suivi_router.post("/positions", response_model=EnvoiOut)
def envoyer(data: EnvoiIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> EnvoiOut:
    """Une position, ou la file d'attente gardée hors ligne (dans l'ordre de leur heure)."""
    return EnvoiOut(**SuiviService(db).envoyer(user, [p.model_dump() for p in data.positions]))


@suivi_router.get("/agents-proches", response_model=AgentsProchesOut)
def agents_proches(
    latitude: float = Query(ge=-90, le=90),
    longitude: float = Query(ge=-180, le=180),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> AgentsProchesOut:
    """Le PCF choisit les agents d'un renfort : ses agents, du plus proche au plus loin du lieu."""
    return AgentsProchesOut.of(SuiviService(db).agents_proches(user, latitude, longitude))


@plan_suivi_router.get("", response_model=SuiviPlanOut)
def lire(plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> SuiviPlanOut:
    """Dernière position de chaque compte que ce lecteur peut voir sur ce plan."""
    return SuiviPlanOut.of(SuiviService(db).lire(plan_id, user), user.id)


@plan_suivi_router.get("/traces.{format_}")
def traces(plan_id: int, format_: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> Response:
    """Traces complètes du plan en CSV ou GPX (autorité et son représentant ; tant qu'elles existent)."""
    nom, type_, contenu = SuiviService(db).telecharger(plan_id, user, format_)
    return Response(content=contenu, media_type=type_, headers=piece_jointe(nom))
