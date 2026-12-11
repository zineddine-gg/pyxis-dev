"""Routes des évacuations (OC-12 C2, D28). Les droits (rôle et territoire) sont vérifiés par le service."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_current_user
from app.core.database import get_db
from app.modules.auth.models import User
from app.modules.evacuations.schemas import (
    CommuneOptionOut,
    DecisionIn,
    EvacuationIn,
    EvacuationOut,
    LeveeIn,
    ModuleOptionOut,
    OptionsEvacuationOut,
    RefusIn,
    ZoneOptionOut,
)
from app.modules.evacuations.service import EvacuationService
from app.modules.organismes.repository import ModuleRepository
from app.modules.plans.schemas import PlanRef

plan_evacuations_router = APIRouter(prefix="/api/plans", tags=["Évacuations"])
evacuations_router = APIRouter(prefix="/api/evacuations", tags=["Évacuations"])


def _out(service: EvacuationService, user: User, evacuations) -> list[EvacuationOut]:
    modules = {m.numero: m for m in ModuleRepository(service.db).list()}
    return [EvacuationOut.of(e, service, user, modules) for e in evacuations]


def _un(service: EvacuationService, user: User, evacuation) -> EvacuationOut:
    return _out(service, user, [evacuation])[0]


@plan_evacuations_router.get("/{plan_id}/evacuations", response_model=list[EvacuationOut])
def plan_evacuations(plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Évacuations du plan lisibles par le compte (l'autorité et la Protection civile : toutes ; un module prévenu :
    les évacuations décidées qui le concernent)."""
    service = EvacuationService(db)
    return _out(service, user, service.lister_plan(plan_id, user))


@plan_evacuations_router.get("/{plan_id}/evacuations/options", response_model=OptionsEvacuationOut)
def evacuation_options(plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Formulaire : modules (par défaut cochés), zones du référentiel du territoire du plan, communes."""
    service = EvacuationService(db)
    options = service.options(plan_id, user)
    plan = options["plan"]
    ids_communes = {c.id for c in options["communes"]}
    return OptionsEvacuationOut(
        plan=PlanRef.of(plan), role=options["role"],
        centre_latitude=plan.territoire.latitude, centre_longitude=plan.territoire.longitude,
        modules=[ModuleOptionOut(**m) for m in options["modules"]],
        zones=[
            ZoneOptionOut(
                id=z.id, libelle=z.libelle, type_code=z.type_code, niveau=z.niveau, territoire=z.territoire.nom,
                territoire_id=z.territoire_id, territoire_type=z.territoire.type,
                # Zone de wilaya : communes du plan qu'elle concerne (seules choisissables) ; zone de commune : aucune
                # (la commune évacuée est la sienne).
                communes=sorted(service.surveillance.communes_de_la_zone(z) & ids_communes)
                if z.territoire.type == "wilaya" else [],
                latitude=z.latitude, longitude=z.longitude, rayon_m=z.rayon_m,
                territoire_latitude=z.territoire.latitude, territoire_longitude=z.territoire.longitude,
                etat_surveillance=z.etat_surveillance or "normale",
            )
            for z in options["zones"]
        ],
        communes=[CommuneOptionOut(id=c.id, nom=c.nom, latitude=c.latitude, longitude=c.longitude)
                  for c in options["communes"]],
    )


@plan_evacuations_router.post(
    "/{plan_id}/evacuations", response_model=EvacuationOut, status_code=status.HTTP_201_CREATED
)
def create_evacuation(
    plan_id: int, data: EvacuationIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    """Le PCO de la Protection civile propose une évacuation ; l'autorité du plan la décide directement."""
    service = EvacuationService(db)
    return _un(service, user, service.creer(plan_id, user, data.model_dump()))


@evacuations_router.get("", response_model=list[EvacuationOut])
def list_evacuations(en_cours: bool = True, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Évacuations lisibles par le compte sur les plans de son territoire ; en cours (proposées ou décidées) par
    défaut."""
    service = EvacuationService(db)
    return _out(service, user, service.lister(user, en_cours))


@evacuations_router.get("/{evacuation_id}", response_model=EvacuationOut)
def get_evacuation(evacuation_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    service = EvacuationService(db)
    return _un(service, user, service.detail(evacuation_id, user))


@evacuations_router.post("/{evacuation_id}/decider", response_model=EvacuationOut)
def decide_evacuation(
    evacuation_id: int, data: DecisionIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    service = EvacuationService(db)
    return _un(service, user, service.decider(evacuation_id, user, data.model_dump()))


@evacuations_router.post("/{evacuation_id}/refuser", response_model=EvacuationOut)
def refuse_evacuation(
    evacuation_id: int, data: RefusIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    service = EvacuationService(db)
    return _un(service, user, service.refuser(evacuation_id, user, data.motif_code, data.precision))


@evacuations_router.post("/{evacuation_id}/lever", response_model=EvacuationOut)
def lift_evacuation(
    evacuation_id: int, data: LeveeIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    service = EvacuationService(db)
    return _un(service, user, service.lever(evacuation_id, user, data.motif_code, data.precision))


@evacuations_router.post("/{evacuation_id}/retirer", response_model=EvacuationOut)
def withdraw_evacuation(evacuation_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    service = EvacuationService(db)
    return _un(service, user, service.retirer(evacuation_id, user))


@evacuations_router.post("/{evacuation_id}/accuser-reception", response_model=EvacuationOut)
def acknowledge_evacuation(
    evacuation_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    service = EvacuationService(db)
    return _un(service, user, service.accuser(evacuation_id, user))
