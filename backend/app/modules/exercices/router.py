"""Routes du programme annuel des exercices (L6, décret 19-59, art. 47) : l'autorité programme, lance (plan déclenché
en exercice) ou annule ; le secrétaire général lit. Correction du 11/12 (art. 47, « en concertation avec la protection
civile ») : le PCF du module 1 du territoire donne son avis, puis l'autorité arrête l'exercice avant de le lancer.
Droits et territoire contrôlés par le service."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.access.dependencies import require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.modules.auth.models import User
from app.modules.exercices import attendus as referentiel
from app.modules.exercices.schemas import (
    AnnulationIn,
    AttenduOut,
    AvisIn,
    DerouleOut,
    ExerciceIn,
    ExerciceOut,
    LancementIn,
)
from app.modules.exercices.service import ExerciceService
from app.modules.plans.service import ParametresService

router = APIRouter(prefix="/api/exercices", tags=["exercices"])

# Le PCF du module 1 lit aussi le programme de son territoire (le service refuse les autres directeurs de module).
_lecture = require_permission(Perm.EXERCICE_LIRE, Perm.EXERCICE_AVIS)
_programmer = require_permission(Perm.EXERCICE_PROGRAMMER)
_avis = require_permission(Perm.EXERCICE_AVIS)
# Suite 9, tâche 64 : le référentiel des actions attendues se lit par l'autorité et le secrétaire général (programme des
# exercices), par tous les PCF (directeurs de module) et par l'administrateur, qui règle les délais. Lecture seule : ce
# ne sont pas des données d'un territoire.
_attendus = require_permission(Perm.EXERCICE_LIRE, Perm.EXERCICE_AVIS, Perm.REFERENTIEL_GERER)


@router.get("", response_model=list[ExerciceOut])
def list_exercices(annee: int | None = None, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> list[ExerciceOut]:
    return [ExerciceOut.of(e) for e in ExerciceService(db).lister(user, annee)]


@router.post("", response_model=ExerciceOut, status_code=status.HTTP_201_CREATED)
def create_exercice(data: ExerciceIn, db: Session = Depends(get_db), user: User = Depends(_programmer)) -> ExerciceOut:
    return ExerciceOut.of(ExerciceService(db).programmer(user, data.date_prevue, data.type_code))


def _minutes(db: Session) -> dict[str, int]:
    params = ParametresService(db).get()
    noms = list(referentiel.DELAIS_NOUVEAUX) + list(referentiel.DELAIS_EXISTANTS)
    return {nom: getattr(params, nom) for nom in noms if getattr(params, nom, None) is not None}


def _type_connu(type_code: str) -> str:
    if type_code not in referentiel.table_des_types():
        raise NotFoundError("Type de catastrophe inconnu.")
    return type_code


# Déclarées avant « /{exercice_id} » : sinon « attendus » serait lu comme un numéro d'exercice.
@router.get("/attendus", response_model=list[AttenduOut])
def list_expected_actions(
    type_code: str | None = None,
    module: int | None = Query(default=None, ge=1, le=13),
    phase: str | None = Query(default=None, pattern="^(urgence|rehabilitation)$"),
    db: Session = Depends(get_db),
    _: User = Depends(_attendus),
) -> list[AttenduOut]:
    """Actions attendues pendant un plan, par type, module et phase (décret 19-59, canevas ORSEC 2022, fiche 07د)."""
    if type_code is not None:
        _type_connu(type_code)
    minutes = _minutes(db)
    return [AttenduOut.of(a, minutes) for a in referentiel.attendus(type_code, module, phase)]


@router.get("/attendus/deroule/{type_code}", response_model=DerouleOut)
def expected_scenario(type_code: str, db: Session = Depends(get_db), _: User = Depends(_attendus)) -> DerouleOut:
    """Déroulé type du signalement à la levée : complet pour C1, C2 et C4, plus court pour les autres types."""
    _type_connu(type_code)
    minutes = _minutes(db)
    etapes = [AttenduOut.of(referentiel.par_code(e.code), minutes) for e in referentiel.deroule(type_code)]
    return DerouleOut(
        type_code=type_code,
        complet=type_code in referentiel.TYPES_DEROULE_COMPLET,
        modules_urgence=referentiel.modules_du_type(type_code, referentiel.URGENCE),
        modules_releve=referentiel.modules_du_type(type_code, referentiel.RELEVEMENT),
        etapes=etapes,
    )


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
