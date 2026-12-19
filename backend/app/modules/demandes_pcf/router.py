"""Routes du lot L4, tâche A : demandes internes du PCO à son PCF, ressources du PCF, messages entre PCF d'un plan.
Les droits sont contrôlés dans les services (403 / 404 / 409)."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_current_user
from app.core.access.permissions import RoleCode
from app.core.database import get_db
from app.core.exceptions import PermissionDeniedError
from app.modules.auth.models import User
from app.modules.demandes_pcf.decisions import DecisionPcfService
from app.modules.demandes_pcf.messages import MessagePcfService
from app.modules.demandes_pcf.schemas import (
    AgentChoixOut,
    DecisionPcfIn,
    DecisionPcfOut,
    DemandeInterneIn,
    EnvoiIn,
    FilPcfOut,
    MessagePcfIn,
    MessagePcfOut,
    MoyenInventaireOut,
    OptionsDemandeInterneOut,
    RefusIn,
    RegistreDecisionsOut,
    RessourcesPcfOut,
)
from app.modules.demandes_pcf.service import DemandeInterneService, RessourcesPcf
from app.modules.interventions.schemas import AgentRef, DemandeInterneOut, DemandeInterneRecueOut, ModuleRef

router = APIRouter(tags=["Demandes au PCF"])


def _ref(u: User) -> AgentRef:
    return AgentRef(id=u.id, nom_complet=u.nom_complet, telephone=u.telephone)


@router.get("/api/demandes-pcf/ressources", response_model=RessourcesPcfOut)
def ressources(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> RessourcesPcfOut:
    """Agents (par leur nom, occupés ou non) et inventaire du module du PCF, sur son territoire."""
    if user.role_code != RoleCode.DIRECTEUR_MODULE or user.module_id is None:
        raise PermissionDeniedError("Réservé au PCF (directeur) d'un module.")
    service = RessourcesPcf(db)
    return RessourcesPcfOut(
        agents=[
            AgentChoixOut(id=a.id, nom_complet=a.nom_complet, telephone=a.telephone,
                          commune=a.territoire.nom if a.territoire else None, disponible=bool(a.disponible),
                          occupe=occupe, occupe_reel=occupe_reel)
            for a, occupe, occupe_reel in service.agents(user)
        ],
        moyens=[MoyenInventaireOut.of(m) for m in service.moyens(user.module_id, service.territoires(user))],
    )


@router.get("/api/interventions/{intervention_id}/demandes-internes/options", response_model=OptionsDemandeInterneOut)
def options(intervention_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> OptionsDemandeInterneOut:
    """Formulaire du PCO : moyens recensés du module (territoire de son PCF), PCF joignable, demande en attente."""
    o = DemandeInterneService(db).options(intervention_id, user)
    return OptionsDemandeInterneOut(
        pcf=[_ref(u) for u in o["pcf"]], moyens=[MoyenInventaireOut.of(m) for m in o["moyens"]],
        en_attente=DemandeInterneOut.of(o["en_attente"]) if o["en_attente"] else None,
    )


@router.post("/api/interventions/{intervention_id}/demandes-internes", response_model=DemandeInterneOut,
             status_code=status.HTTP_201_CREATED)
def demander(
    intervention_id: int, data: DemandeInterneIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> DemandeInterneOut:
    """Le PCO demande à son PCF des agents (un nombre) et des moyens (quantités), avec un motif prédéfini."""
    donnees = data.model_dump()
    return DemandeInterneOut.of(DemandeInterneService(db).demander(intervention_id, user, donnees))


@router.get("/api/demandes-internes/a-traiter", response_model=list[DemandeInterneRecueOut])
def a_traiter(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[DemandeInterneRecueOut]:
    """Demandes de ses PCO qui attendent ce PCF (vide pour les autres comptes)."""
    return [DemandeInterneRecueOut.of(d) for d in DemandeInterneService(db).a_traiter(user)]


@router.post("/api/demandes-internes/{demande_id}/envoyer", response_model=DemandeInterneRecueOut)
def envoyer(demande_id: int, data: EnvoiIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> DemandeInterneRecueOut:
    """Le PCF choisit les agents par leur nom, ajuste les quantités et envoie (agents affectés à l'intervention)."""
    moyens = [m.model_dump() for m in data.moyens]
    return DemandeInterneRecueOut.of(DemandeInterneService(db).envoyer(demande_id, user, data.agents, moyens))


@router.post("/api/demandes-internes/{demande_id}/refuser", response_model=DemandeInterneRecueOut)
def refuser(demande_id: int, data: RefusIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> DemandeInterneRecueOut:
    return DemandeInterneRecueOut.of(DemandeInterneService(db).refuser(demande_id, user, data.motif_code, data.precision))


@router.get("/api/plans/{plan_id}/messages-pcf", response_model=FilPcfOut)
def lire_messages(plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> FilPcfOut:
    """Fil des PCF du plan : PCF des modules mobilisés, autorité du plan et son représentant."""
    service = MessagePcfService(db)
    plan, messages = service.lire(plan_id, user)
    return FilPcfOut(plan_id=plan.id, actif=plan.actif, exercice=bool(plan.exercice),
                     peut_ecrire=service.peut_ecrire(user, plan), messages=[MessagePcfOut.of(m, user) for m in messages])


@router.post("/api/plans/{plan_id}/messages-pcf", response_model=MessagePcfOut, status_code=status.HTTP_201_CREATED)
def envoyer_message(
    plan_id: int, data: MessagePcfIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> MessagePcfOut:
    return MessagePcfOut.of(MessagePcfService(db).envoyer(plan_id, user, data.phrase_code, data.precision), user)


@router.get("/api/plans/{plan_id}/decisions-pcf", response_model=RegistreDecisionsOut)
def lire_decisions(plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> RegistreDecisionsOut:
    """Suite, tâche 8 : registre des décisions des PCF du plan (autorité et PCF : tout ; PCO : son module)."""
    service = DecisionPcfService(db)
    plan, decisions = service.lire(plan_id, user)
    peut = service.peut_decider(user, plan)
    return RegistreDecisionsOut(
        plan_id=plan.id, actif=plan.actif, exercice=bool(plan.exercice), peut_decider=peut,
        modules_possibles=[ModuleRef.of(m) for m in service.modules_possibles(plan)] if peut else [],
        decisions=[DecisionPcfOut.of(d, user) for d in decisions],
    )


@router.post("/api/plans/{plan_id}/decisions-pcf", response_model=DecisionPcfOut, status_code=status.HTTP_201_CREATED)
def decider(
    plan_id: int, data: DecisionPcfIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> DecisionPcfOut:
    """Suite, tâche 8 : le PCF d'un module mobilisé enregistre une décision (motif, précision dictée, modules)."""
    decision = DecisionPcfService(db).decider(plan_id, user, data.motif_code, data.precision, data.modules)
    return DecisionPcfOut.of(decision, user)
