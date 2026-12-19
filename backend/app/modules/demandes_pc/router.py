"""Routes de la suite 9, tâche 66 : préparation des modules mobilisés et demandes précises de la Protection civile.
Les droits sont contrôlés dans les services (403 / 404 / 409)."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_current_user
from app.core.database import get_db
from app.modules.auth.models import User
from app.modules.demandes_pc.schemas import (
    ActionPossibleOut,
    AgentPreparationOut,
    AnnulationDemandePcIn,
    CompteRenduDemandePcIn,
    DeclarationOut,
    DemandePcIn,
    DemandePcOut,
    DemandesPcPlanOut,
    EngagementDemandePcIn,
    ModuleDemandableOut,
    PreparationIn,
    PreparationModuleOut,
    PreparationPlanOut,
    RefusDemandePcIn,
)
from app.modules.demandes_pc.service import DemandePcService, PreparationService
from app.modules.interventions.schemas import ModuleRef

router = APIRouter(tags=["Préparation des modules et demandes de la Protection civile"])


def _preparation(service: PreparationService, plan_id: int, user: User) -> PreparationPlanOut:
    plan, lignes = service.lire(plan_id, user)
    return PreparationPlanOut(
        plan_id=plan.id, actif=plan.actif, exercice=bool(plan.exercice), peut_declarer=service.peut_declarer(user, plan),
        modules=[
            PreparationModuleOut(
                module=ModuleRef.of(ligne["module"]), agents_total=ligne["agents_total"],
                agents_disponibles=ligne["agents_disponibles"],
                agents=[AgentPreparationOut(**a) for a in ligne["agents"]] if ligne["agents"] is not None else None,
                vehicules_prets=ligne["vehicules_prets"], moyens_prets=ligne["moyens_prets"],
                declaration=DeclarationOut.of(ligne["declaration"]) if ligne["declaration"] else None,
            )
            for ligne in lignes
        ],
    )


@router.get("/api/plans/{plan_id}/preparation", response_model=PreparationPlanOut)
def lire_preparation(plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> PreparationPlanOut:
    """Agents disponibles, moyens prêts et déclaration de chaque module mobilisé (autorité et Protection civile : tous ;
    PCF d'un module : le sien, avec les noms de ses agents)."""
    return _preparation(PreparationService(db), plan_id, user)


@router.post("/api/plans/{plan_id}/preparation", response_model=PreparationPlanOut, status_code=status.HTTP_201_CREATED)
def declarer_preparation(
    plan_id: int, data: PreparationIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> PreparationPlanOut:
    """Le PCF d'un module mobilisé déclare son module prêt, ou pas prêt avec un motif prédéfini."""
    service = PreparationService(db)
    service.declarer(plan_id, user, data.etat, data.motif_code, data.precision)
    return _preparation(service, plan_id, user)


@router.get("/api/plans/{plan_id}/demandes-pc", response_model=DemandesPcPlanOut)
def lire_demandes(plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> DemandesPcPlanOut:
    """Demandes de la Protection civile aux modules du plan, et liste fermée des actions possibles par module."""
    service = DemandePcService(db)
    plan, demandes = service.lire(plan_id, user)
    peut = service.peut_demander(user, plan)
    return DemandesPcPlanOut(
        plan_id=plan.id, actif=plan.actif, exercice=bool(plan.exercice), peut_demander=peut,
        modules=[
            ModuleDemandableOut(module=ModuleRef.of(m), actions=[ActionPossibleOut(code=a.code, fr=a.fr, ar=a.ar)
                                                                 for a in actions])
            for m, actions in (service.modules_demandables(plan) if peut else [])
        ],
        demandes=[DemandePcOut.of(d, service.droits(user, plan, d)) for d in demandes],
    )


def _out(service: DemandePcService, demande, user: User) -> DemandePcOut:
    plan = service.acces.plan(demande.plan_id, user)
    return DemandePcOut.of(demande, service.droits(user, plan, demande))


@router.post("/api/plans/{plan_id}/demandes-pc", response_model=DemandePcOut, status_code=status.HTTP_201_CREATED)
def demander(plan_id: int, data: DemandePcIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> DemandePcOut:
    """La Protection civile demande à un module mobilisé une action de sa liste fermée."""
    service = DemandePcService(db)
    demande = service.demander(plan_id, user, data.module, data.action_code, data.intervention_id, data.precision)
    return _out(service, demande, user)


@router.post("/api/demandes-pc/{demande_id}/transmettre", response_model=DemandePcOut)
def transmettre(demande_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> DemandePcOut:
    service = DemandePcService(db)
    return _out(service, service.transmettre(demande_id, user), user)


@router.post("/api/demandes-pc/{demande_id}/refuser", response_model=DemandePcOut)
def refuser(demande_id: int, data: RefusDemandePcIn, db: Session = Depends(get_db),
            user: User = Depends(get_current_user)) -> DemandePcOut:
    service = DemandePcService(db)
    return _out(service, service.refuser(demande_id, user, data.motif_code, data.precision), user)


@router.post("/api/demandes-pc/{demande_id}/engager", response_model=DemandePcOut)
def engager(demande_id: int, data: EngagementDemandePcIn, db: Session = Depends(get_db),
            user: User = Depends(get_current_user)) -> DemandePcOut:
    """Le PCF du module demandé choisit ses agents par leur nom."""
    service = DemandePcService(db)
    return _out(service, service.engager(demande_id, user, data.agents), user)


@router.post("/api/demandes-pc/{demande_id}/compte-rendu", response_model=DemandePcOut)
def rendre_compte(demande_id: int, data: CompteRenduDemandePcIn, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)) -> DemandePcOut:
    """Le PCF du module demandé rend compte : faite, ou impossible avec un motif prédéfini."""
    service = DemandePcService(db)
    return _out(service, service.rendre_compte(demande_id, user, data.resultat, data.motif_code, data.precision), user)


@router.post("/api/demandes-pc/{demande_id}/annuler", response_model=DemandePcOut)
def annuler(demande_id: int, data: AnnulationDemandePcIn, db: Session = Depends(get_db),
            user: User = Depends(get_current_user)) -> DemandePcOut:
    service = DemandePcService(db)
    return _out(service, service.annuler(demande_id, user, data.motif_code, data.precision), user)
