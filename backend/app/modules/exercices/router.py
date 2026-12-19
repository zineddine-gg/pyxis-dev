"""Routes du programme annuel des exercices (L6, décret 19-59, art. 47) : l'autorité programme, lance (plan déclenché
en exercice) ou annule ; le secrétaire général lit. Correction du 11/12 (art. 47, « en concertation avec la protection
civile ») : le PCF du module 1 du territoire donne son avis, puis l'autorité arrête l'exercice avant de le lancer.
Droits et territoire contrôlés par le service."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_current_user, require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.modules.auth.models import User
from app.modules.exercices.schemas import (
    AnnulationIn, AvisIn, EtapeExerciceOut, ExerciceIn, ExerciceOut, LancementIn, SignalementExerciceOut,
)
from app.modules.signalements.schemas import SignalementIn
from app.modules.exercices.service import ExerciceService

router = APIRouter(prefix="/api/exercices", tags=["exercices"])

# Le PCF du module 1 lit aussi le programme de son territoire (le service refuse les autres directeurs de module).
_lecture = require_permission(Perm.EXERCICE_LIRE, Perm.EXERCICE_AVIS)
_programmer = require_permission(Perm.EXERCICE_PROGRAMMER)
_avis = require_permission(Perm.EXERCICE_AVIS)
# Lot 1 : le pilote est le secrétaire général (lecture) ou l'autorité (programmation), selon le réglage ; le service
# vérifie qu'il est bien le pilote de cet exercice.
_pilotage = require_permission(Perm.EXERCICE_LIRE, Perm.EXERCICE_PROGRAMMER)


@router.get("", response_model=list[ExerciceOut])
def list_exercices(annee: int | None = None, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> list[ExerciceOut]:
    return [ExerciceOut.of(e, user) for e in ExerciceService(db).lister(user, annee)]


@router.post("", response_model=ExerciceOut, status_code=status.HTTP_201_CREATED)
def create_exercice(data: ExerciceIn, db: Session = Depends(get_db), user: User = Depends(_programmer)) -> ExerciceOut:
    return ExerciceOut.of(ExerciceService(db).programmer(user, data.date_prevue, data.type_code), user)


@router.get("/{exercice_id}", response_model=ExerciceOut)
def exercice_detail(exercice_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> ExerciceOut:
    return ExerciceOut.of(ExerciceService(db).get_for(exercice_id, user), user)


@router.post("/{exercice_id}/annuler", response_model=ExerciceOut)
def cancel_exercice(exercice_id: int, data: AnnulationIn, db: Session = Depends(get_db),
                    user: User = Depends(_programmer)) -> ExerciceOut:
    return ExerciceOut.of(ExerciceService(db).annuler(exercice_id, user, data.motif, data.precision), user)


@router.post("/{exercice_id}/avis", response_model=ExerciceOut)
def give_opinion(exercice_id: int, data: AvisIn, db: Session = Depends(get_db), user: User = Depends(_avis)) -> ExerciceOut:
    """PCF de la Protection civile (module 1) du territoire de l'exercice : avis favorable, ou avec réserves précisées."""
    return ExerciceOut.of(ExerciceService(db).donner_avis(exercice_id, user, data.avis, data.precision), user)


@router.post("/{exercice_id}/avis/relancer", response_model=ExerciceOut)
def ask_opinion_again(exercice_id: int, db: Session = Depends(get_db), user: User = Depends(_programmer)) -> ExerciceOut:
    """L'autorité redemande l'avis du PCF de la Protection civile tant qu'il manque (choix de l'application : exercices
    programmés avant la correction, ou PCF désigné après la programmation)."""
    return ExerciceOut.of(ExerciceService(db).relancer_avis(exercice_id, user), user)


@router.post("/{exercice_id}/arreter", response_model=ExerciceOut)
def adopt_exercice(exercice_id: int, db: Session = Depends(get_db), user: User = Depends(_programmer)) -> ExerciceOut:
    """L'autorité arrête l'exercice au programme, après l'avis de la Protection civile ; seul un exercice arrêté se lance."""
    return ExerciceOut.of(ExerciceService(db).arreter(exercice_id, user), user)


@router.post("/{exercice_id}/lancer", response_model=ExerciceOut)
def launch_exercice(exercice_id: int, data: LancementIn, db: Session = Depends(get_db),
                    user: User = Depends(_pilotage)) -> ExerciceOut:
    """Lot 1 (18/12) : le pilote (secrétaire général par défaut, réglage de l'administrateur) lance l'exercice, sans
    plan ; le plan d'exercice viendra du vrai circuit, à partir du signalement de départ."""
    return ExerciceOut.of(ExerciceService(db).lancer(exercice_id, user, data.gravite), user)


@router.post("/{exercice_id}/signalements", response_model=SignalementExerciceOut,
             status_code=status.HTTP_201_CREATED)
def exercise_report(exercice_id: int, data: SignalementIn, db: Session = Depends(get_db),
                    user: User = Depends(_pilotage)) -> SignalementExerciceOut:
    """Lot 1 : le pilote envoie un signalement d'exercice (marqué exercice), routé à la Protection civile comme un vrai
    signalement."""
    return SignalementExerciceOut.of(ExerciceService(db).creer_signalement(exercice_id, user, data))


@router.get("/{exercice_id}/signalements", response_model=list[SignalementExerciceOut])
def exercise_reports(exercice_id: int, db: Session = Depends(get_db),
                     user: User = Depends(_pilotage)) -> list[SignalementExerciceOut]:
    """Lot 1 : le pilote suit les signalements qu'il a envoyés (état, sans le détail du jeu des joueurs)."""
    return [SignalementExerciceOut.of(s) for s in ExerciceService(db).signalements(exercice_id, user)]


@router.get("/{exercice_id}/chronologie", response_model=list[EtapeExerciceOut])
def exercise_timeline(exercice_id: int, db: Session = Depends(get_db),
                      user: User = Depends(_pilotage)) -> list[EtapeExerciceOut]:
    """Lot 1 : journal horodaté de l'exercice, pour le pilote (base de la note du lot 4 ; aucune note ici)."""
    return [EtapeExerciceOut.of(j) for j in ExerciceService(db).chronologie(exercice_id, user)]


@router.post("/{exercice_id}/terminer", response_model=ExerciceOut)
def end_exercice(exercice_id: int, db: Session = Depends(get_db), user: User = Depends(_pilotage)) -> ExerciceOut:
    """Lot 1 : le pilote termine l'exercice (après la levée de son plan d'exercice, s'il a été déclenché)."""
    return ExerciceOut.of(ExerciceService(db).terminer(exercice_id, user), user)


@router.post("/{exercice_id}/interrompre", response_model=ExerciceOut)
def interrupt_exercice(exercice_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> ExerciceOut:
    """Relecture des lots 0-1 (règle du 14/12, choix de l'application) : l'autorité du territoire de l'exercice (ou son
    représentant en cours), invitée à l'arrêter parce que le réel passe d'abord, l'interrompt. Le service vérifie le
    droit (autorité du territoire) et l'état (plan d'exercice levé d'abord)."""
    return ExerciceOut.of(ExerciceService(db).interrompre(exercice_id, user), user)
