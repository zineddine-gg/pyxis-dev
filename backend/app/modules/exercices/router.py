"""Routes du programme annuel des exercices (L6, décret 19-59, art. 47) : l'autorité programme, lance (plan déclenché
en exercice) ou annule ; le secrétaire général lit. Droits et territoire contrôlés par le service."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.access.dependencies import require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.modules.auth.models import User
from app.modules.exercices.schemas import AnnulationIn, ExerciceIn, ExerciceOut, LancementIn
from app.modules.exercices.service import ExerciceService

router = APIRouter(prefix="/api/exercices", tags=["exercices"])

_lecture = require_permission(Perm.EXERCICE_LIRE)
_programmer = require_permission(Perm.EXERCICE_PROGRAMMER)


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


@router.post("/{exercice_id}/lancer", response_model=ExerciceOut)
def launch_exercice(exercice_id: int, data: LancementIn, db: Session = Depends(get_db),
                    user: User = Depends(_programmer)) -> ExerciceOut:
    """Déclenche le plan du territoire en exercice. Le représentant en cours de l'autorité ne le peut pas ici
    (choix de l'application : il déclenche par la console du plan)."""
    return ExerciceOut.of(ExerciceService(db).lancer(exercice_id, user, data.gravite))
