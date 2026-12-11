"""Routes du programme annuel des exercices (L6, décret 19-59, art. 47) : l'autorité programme, lance (plan déclenché
en exercice) ou annule ; le secrétaire général lit. Correction du 11/12 (art. 47, « en concertation avec la protection
civile ») : le PCF du module 1 du territoire donne son avis, puis l'autorité arrête l'exercice avant de le lancer.
Droits et territoire contrôlés par le service."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.access.dependencies import require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.modules.auth.models import User
from app.modules.exercices.schemas import AnnulationIn, AvisIn, ExerciceIn, ExerciceOut, LancementIn
from app.modules.exercices.service import ExerciceService

router = APIRouter(prefix="/api/exercices", tags=["exercices"])

# Le PCF du module 1 lit aussi le programme de son territoire (le service refuse les autres directeurs de module).
_lecture = require_permission(Perm.EXERCICE_LIRE, Perm.EXERCICE_AVIS)
_programmer = require_permission(Perm.EXERCICE_PROGRAMMER)
_avis = require_permission(Perm.EXERCICE_AVIS)


@router.get("", response_model=list[ExerciceOut])
def list_exercices(annee: int | None = None, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> list[ExerciceOut]:
    return [ExerciceOut.of(e) for e in ExerciceService(db).lister(user, annee)]


@router.post("", response_model=ExerciceOut, status_code=status.HTTP_201_CREATED)
def create_exercice(data: ExerciceIn, db: Session = Depends(get_db), user: User = Depends(_programmer)) -> ExerciceOut:
    return ExerciceOut.of(ExerciceService(db).programmer(user, data.date_prevue, data.type_code))


@router.get("/{exercice_id}", response_model=ExerciceOut)
def exercice_detail(exercice_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> ExerciceOut:
    return ExerciceOut.of(ExerciceService(db).get_for(exercice_id, user))


@router.post("/{exercice_id}/annuler", response_model=ExerciceOut)
def cancel_exercice(exercice_id: int, data: AnnulationIn, db: Session = Depends(get_db),
                    user: User = Depends(_programmer)) -> ExerciceOut:
    return ExerciceOut.of(ExerciceService(db).annuler(exercice_id, user, data.motif, data.precision))


@router.post("/{exercice_id}/avis", response_model=ExerciceOut)
def give_opinion(exercice_id: int, data: AvisIn, db: Session = Depends(get_db), user: User = Depends(_avis)) -> ExerciceOut:
    """PCF de la Protection civile (module 1) du territoire de l'exercice : avis favorable, ou avec réserves précisées."""
    return ExerciceOut.of(ExerciceService(db).donner_avis(exercice_id, user, data.avis, data.precision))


@router.post("/{exercice_id}/avis/relancer", response_model=ExerciceOut)
def ask_opinion_again(exercice_id: int, db: Session = Depends(get_db), user: User = Depends(_programmer)) -> ExerciceOut:
    """L'autorité redemande l'avis du PCF de la Protection civile tant qu'il manque (choix de l'application : exercices
    programmés avant la correction, ou PCF désigné après la programmation)."""
    return ExerciceOut.of(ExerciceService(db).relancer_avis(exercice_id, user))


@router.post("/{exercice_id}/arreter", response_model=ExerciceOut)
def adopt_exercice(exercice_id: int, db: Session = Depends(get_db), user: User = Depends(_programmer)) -> ExerciceOut:
    """L'autorité arrête l'exercice au programme, après l'avis de la Protection civile ; seul un exercice arrêté se lance."""
    return ExerciceOut.of(ExerciceService(db).arreter(exercice_id, user))


@router.post("/{exercice_id}/lancer", response_model=ExerciceOut)
def launch_exercice(exercice_id: int, data: LancementIn, db: Session = Depends(get_db),
                    user: User = Depends(_programmer)) -> ExerciceOut:
    """Déclenche le plan du territoire en exercice. Le représentant en cours de l'autorité ne le peut pas ici
    (choix de l'application : il déclenche par la console du plan)."""
    return ExerciceOut.of(ExerciceService(db).lancer(exercice_id, user, data.gravite))
