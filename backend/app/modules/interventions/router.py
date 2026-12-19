"""Routes des interventions, des affectations et des tâches des agents."""

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.access.dependencies import require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.core.pagination import Page
from app.modules.auth.models import User
from app.modules.interventions.schemas import (
    AffectationUpdate,
    AlerteTerrainIn,
    AgentModuleOut,
    AgentsIn,
    ClotureIn,
    InterventionIn,
    InterventionOut,
    MotifIn,
    PlanCouvrantOut,
    TacheOut,
    TerritoireNom,
)
from app.modules.interventions.service import InterventionService
from app.modules.plans.schemas import DemandeOut

router = APIRouter(prefix="/api/interventions", tags=["Interventions"])
affectations_router = APIRouter(tags=["Agents"])

_gerer = require_permission(Perm.INTERVENTION_GERER)


class HorsControleOut(BaseModel):
    intervention: InterventionOut
    # Demande au président de l'APC : seulement si aucun PCF n'a pu être prévenu.
    demande: DemandeOut | None
    pcf: list[str] = []


class DemandePlanOut(BaseModel):
    intervention: InterventionOut
    demande: DemandeOut


@router.get("", response_model=list[InterventionOut])
def list_interventions(
    actives: bool = False,
    page: Page = Depends(),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.INTERVENTION_LIRE)),
) -> list[InterventionOut]:
    return [
        InterventionOut.of(i)
        for i in InterventionService(db).list_for(user, actives, page.limit, page.offset)
    ]


@router.post("", response_model=InterventionOut, status_code=status.HTTP_201_CREATED)
def launch(data: InterventionIn, db: Session = Depends(get_db), user: User = Depends(_gerer)) -> InterventionOut:
    """Lance l'intervention et affecte des agents disponibles du module et de la commune."""
    return InterventionOut.of(InterventionService(db).lancer(data.signalement_id, user, data.agents))


@router.get("/{intervention_id}", response_model=InterventionOut)
def intervention_detail(
    intervention_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.INTERVENTION_LIRE)),
) -> InterventionOut:
    service = InterventionService(db)
    intervention = service.get_for(intervention_id, user)
    out = InterventionOut.of(intervention)
    plan = service.plan_couvrant(intervention)
    if plan is not None:
        out.plan_couvrant = PlanCouvrantOut(
            id=plan.id, libelle=plan.libelle, niveau=plan.niveau, territoire=TerritoireNom(nom=plan.territoire.nom)
        )
    return out


@router.post("/{intervention_id}/agents", response_model=InterventionOut)
def assign(intervention_id: int, data: AgentsIn, db: Session = Depends(get_db), user: User = Depends(_gerer)) -> InterventionOut:
    return InterventionOut.of(InterventionService(db).affecter(intervention_id, user, data.agents))


@router.post("/{intervention_id}/hors-controle", response_model=HorsControleOut)
def out_of_control(
    intervention_id: int,
    data: MotifIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.HORS_CONTROLE_DECLARER)),
) -> HorsControleOut:
    """Le PCO déclare la situation hors de contrôle : le PCF est prévenu et saisira le président de l'APC."""
    intervention, demande, pcf = InterventionService(db).declarer_hors_controle(intervention_id, user, data.motif)
    return HorsControleOut(
        intervention=InterventionOut.of(intervention),
        demande=DemandeOut.of(demande) if demande else None,
        pcf=[u.nom_complet for u in pcf],
    )


@router.post("/{intervention_id}/demande-plan", response_model=DemandePlanOut)
def request_plan(
    intervention_id: int,
    data: MotifIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.PLAN_DEMANDER)),
) -> DemandePlanOut:
    """Le PCF demande au président de l'APC de déclencher le plan ORSEC communal."""
    intervention, demande = InterventionService(db).demander_plan(intervention_id, user, data.motif)
    return DemandePlanOut(intervention=InterventionOut.of(intervention), demande=DemandeOut.of(demande))


@router.post("/{intervention_id}/escalade", response_model=InterventionOut)
def request_escalation(
    intervention_id: int,
    data: MotifIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.PLAN_DEMANDER)),
) -> InterventionOut:
    """Plan communal déjà déclenché : le PCF demande au président de l'APC de saisir le wali (plan de wilaya)."""
    return InterventionOut.of(InterventionService(db).demander_escalade(intervention_id, user, data.motif))


@router.post("/{intervention_id}/cloturer", response_model=InterventionOut)
def close(
    intervention_id: int, data: ClotureIn | None = None, db: Session = Depends(get_db), user: User = Depends(_gerer)
) -> InterventionOut:
    """Situation maîtrisée ; la Protection civile peut joindre son avis sur les missions de ses renforts."""
    avis = {a.mission_id: a.utile for a in data.avis} if data else {}
    return InterventionOut.of(InterventionService(db).cloturer(intervention_id, user, avis, data.commentaire if data else None))


@affectations_router.get("/api/module/agents", response_model=list[AgentModuleOut])
def module_agents(
    page: Page = Depends(),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.INTERVENTION_LIRE)),
) -> list[AgentModuleOut]:
    """Agents de son module sur son territoire, avec leur disponibilité (choix des agents, effectifs)."""
    return [
        AgentModuleOut(
            id=a.id,
            nom_complet=a.nom_complet,
            telephone=a.telephone,
            commune=a.territoire.nom if a.territoire else None,
            disponible=bool(a.disponible),
            taches_en_cours=count,
            taches_reelles=reelles,
        )
        for a, count, reelles in InterventionService(db).agents_du_module(user, page.limit, page.offset)
    ]


@affectations_router.get("/api/agents/moi/taches", response_model=list[TacheOut])
def my_tasks(
    page: Page = Depends(),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.AGENT_TACHES)),
) -> list[TacheOut]:
    return [TacheOut.of(a) for a in InterventionService(db).taches(user, page.limit, page.offset)]


@affectations_router.patch("/api/affectations/{affectation_id}", response_model=TacheOut)
def update_task(
    affectation_id: int,
    data: AffectationUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.AGENT_TACHES)),
) -> TacheOut:
    return TacheOut.of(InterventionService(db).maj_affectation(affectation_id, user, data.etat, data.compte_rendu, data.envoi()))


@affectations_router.post("/api/affectations/{affectation_id}/alerte", response_model=TacheOut)
def alert_pco(
    affectation_id: int,
    data: AlerteTerrainIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.AGENT_TACHES)),
) -> TacheOut:
    """L'agent sur place prévient son PCO : situation hors de contrôle ou très grave (le message radio)."""
    return TacheOut.of(InterventionService(db).alerter_pco(affectation_id, user, data.niveau, data.message, data.envoi()))
