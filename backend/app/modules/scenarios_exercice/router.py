"""Routes API pour les scénarios d'exercice générés par l'IA (IA1 — lié à L6 EQ02-455)."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_current_user, require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.modules.auth.models import User
from app.modules.scenarios_exercice.schemas import (
    GenererScenarioExerciceIn,
    LancerSimulationIn,
    ReponseSimulationIn,
    ScenarioExerciceOut,
    SimulationExerciceOut,
    ValiderScenarioExerciceIn,
)
from app.modules.scenarios_exercice.service import ScenarioExerciceService
from app.modules.scenarios_exercice.simulation import SimulationExerciceService

router = APIRouter(prefix="/api/scenarios-exercice", tags=["Scénarios d'exercice IA"])

_acces = require_permission(Perm.ASSISTANT_DOCUMENTS_GERER)
# Lire une simulation et y répondre : mêmes permissions que l'entrée du menu ; rôle, territoire et module dans le service.
_acces_simulation = require_permission(Perm.PLAN_LIRE, Perm.ASSISTANT_DOCUMENTS_GERER)


@router.post("/generer", response_model=ScenarioExerciceOut, status_code=status.HTTP_201_CREATED)
def generer_scenario(
    demande: GenererScenarioExerciceIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(_acces),
) -> ScenarioExerciceOut:
    """Génère un scénario d'exercice ORSEC minuté en brouillon (validation humaine obligatoire, aucune alerte réelle)."""
    return ScenarioExerciceOut.of(ScenarioExerciceService(db).generer(user, demande))


@router.get("", response_model=list[ScenarioExerciceOut])
def lister_scenarios(
    type_risque: str | None = None,
    statut: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(_acces),
) -> list[ScenarioExerciceOut]:
    return [ScenarioExerciceOut.of(r) for r in ScenarioExerciceService(db).lister(user, type_risque=type_risque, statut=statut)]


# ------------------------------------------------------------------ IA4 : Simulations d'entraînement


@router.get("/simulations", response_model=list[SimulationExerciceOut])
def lister_simulations(
    db: Session = Depends(get_db),
    user: User = Depends(_acces_simulation),
) -> list[SimulationExerciceOut]:
    """Liste les simulations d'exercice de son territoire (aucune notification réelle)."""
    return [SimulationExerciceOut.of(s) for s in SimulationExerciceService(db).lister(user)]


@router.get("/simulations/{simulation_id}", response_model=SimulationExerciceOut)
def detail_simulation(
    simulation_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(_acces_simulation),
) -> SimulationExerciceOut:
    return SimulationExerciceOut.of(SimulationExerciceService(db).detail(user, simulation_id))


@router.post("/{scenario_id}/simuler", response_model=SimulationExerciceOut, status_code=status.HTTP_201_CREATED)
def lancer_simulation(
    scenario_id: int,
    data: LancerSimulationIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(_acces),
) -> SimulationExerciceOut:
    """Lance une simulation d'exercice sur un scénario validé (aucune notification réelle)."""
    return SimulationExerciceOut.of(
        SimulationExerciceService(db).lancer(user, scenario_id, plan_id=data.plan_id, vitesse=data.vitesse)
    )


@router.post("/simulations/{simulation_id}/injecter-suivant", response_model=SimulationExerciceOut)
def injecter_evenement_suivant(
    simulation_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(_acces),
) -> SimulationExerciceOut:
    """Injecte immédiatement le prochain événement du scénario (mode démonstration / accélération)."""
    return SimulationExerciceOut.of(SimulationExerciceService(db).injecter_suivant(user, simulation_id))


@router.post("/simulations/{simulation_id}/evenements/{evenement_id}/repondre", response_model=SimulationExerciceOut)
def repondre_evenement_simulation(
    simulation_id: int,
    evenement_id: int,
    data: ReponseSimulationIn,
    db: Session = Depends(get_db),
    user: User = Depends(_acces_simulation),
) -> SimulationExerciceOut:
    """Enregistre la réponse d'un utilisateur pro à un événement d'exercice injecté."""
    return SimulationExerciceOut.of(
        SimulationExerciceService(db).repondre(user, simulation_id, evenement_id, data.module_code, data.action_realisee)
    )


@router.post("/simulations/{simulation_id}/cloturer", response_model=SimulationExerciceOut)
def cloturer_simulation(
    simulation_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(_acces),
) -> SimulationExerciceOut:
    """Clôture l'exercice et fait noter les réponses par l'IA (délais, modules oubliés, ce qui a manqué)."""
    return SimulationExerciceOut.of(SimulationExerciceService(db).cloturer_et_evaluer(user, simulation_id))


@router.get("/{scenario_id}", response_model=ScenarioExerciceOut)
def detail_scenario(
    scenario_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(_acces),
) -> ScenarioExerciceOut:
    return ScenarioExerciceOut.of(ScenarioExerciceService(db).detail(user, scenario_id))


@router.post("/{scenario_id}/valider", response_model=ScenarioExerciceOut)
def valider_scenario(
    scenario_id: int,
    data: ValiderScenarioExerciceIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(_acces),
) -> ScenarioExerciceOut:
    """Validation humaine explicite (valide ou rejete) d'un scénario d'exercice IA."""
    return ScenarioExerciceOut.of(
        ScenarioExerciceService(db).valider(user, scenario_id, data.approuver, data.commentaire)
    )


@router.delete("/{scenario_id}", status_code=status.HTTP_200_OK)
def supprimer_scenario(
    scenario_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(_acces),
) -> dict:
    return ScenarioExerciceService(db).supprimer(user, scenario_id)
