"""Routes des postes de commandement (L4, EQ02-453) : tente du PCO sur le terrain, poste fixe du PCF (décret 19-59,
art. 31 et 38 ; le détail est un choix de l'application, voir models.py et service.py)."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_current_user
from app.core.database import get_db
from app.modules.auth.models import User
from app.modules.postes_commandement.schemas import (
    AccordIn,
    AccordOut,
    DepartIn,
    DeplacementIn,
    FermetureIn,
    PosteCarteOut,
    PosteFixeIn,
    PosteOut,
    PostesPlanOut,
    PresenceOut,
    TenteIn,
)
from app.modules.postes_commandement.service import PosteCommandementService

plan_postes_router = APIRouter(prefix="/api/plans/{plan_id}/postes", tags=["Postes de commandement"])
postes_router = APIRouter(prefix="/api/postes-commandement", tags=["Postes de commandement"])


def _plan(service: PosteCommandementService, plan_id: int, user: User) -> PostesPlanOut:
    return PostesPlanOut.of(service.lire(plan_id, user))


@plan_postes_router.get("", response_model=PostesPlanOut)
def lire_postes(plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> PostesPlanOut:
    """Tentes et poste fixe du plan, avec leurs PCO présents et l'historique des positions."""
    return _plan(PosteCommandementService(db), plan_id, user)


@plan_postes_router.post("/tentes", response_model=PosteOut, status_code=status.HTTP_201_CREATED)
def installer_tente(
    plan_id: int, data: TenteIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> PosteOut:
    tente = PosteCommandementService(db).installer_tente(
        plan_id, user, data.position.valeurs(), data.emplacement, data.precision
    )
    return PosteOut.of(tente)


@plan_postes_router.post("/rejoindre", response_model=PresenceOut)
def rejoindre_tente_du_plan(
    plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> PresenceOut:
    """Le PCO rejoint la tente de son territoire, ou la seule tente du plan."""
    return PresenceOut.of(PosteCommandementService(db).rejoindre_tente(user, plan_id, par_plan=True))


@plan_postes_router.put("/fixe", response_model=PosteOut)
def poste_fixe(
    plan_id: int, data: PosteFixeIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> PosteOut:
    fixe = PosteCommandementService(db).declarer_poste_fixe(
        plan_id, user, data.position.valeurs(), data.emplacement, data.motif, data.precision
    )
    return PosteOut.of(fixe)


@postes_router.get("", response_model=list[PosteCarteOut])
def postes_carte(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[PosteCarteOut]:
    """Postes ouverts des plans déclenchés que le compte peut lire (carte de la situation)."""
    return [
        PosteCarteOut(
            plan_id=plan.id, plan_libelle=plan.libelle, exercice=bool(plan.exercice), poste=PosteOut.of(poste)
        )
        for plan, poste in PosteCommandementService(db).postes_visibles(user)
    ]


@postes_router.get("/accord-position", response_model=AccordOut)
def lire_accord(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> AccordOut:
    accord = PosteCommandementService(db).accord_actif(user)
    return AccordOut(accord=accord is not None, donne_le=accord.donne_le if accord else None)


@postes_router.put("/accord-position", response_model=AccordOut)
def changer_accord(data: AccordIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> AccordOut:
    """Donner ou retirer son accord pour enregistrer la position GPS de son appareil (révocable, journalisé)."""
    accord = PosteCommandementService(db).changer_accord(user, data.accord)
    return AccordOut(accord=accord is not None, donne_le=accord.donne_le if accord else None)


@postes_router.post("/{poste_id}/deplacer", response_model=PosteOut)
def deplacer_tente(
    poste_id: int, data: DeplacementIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> PosteOut:
    tente = PosteCommandementService(db).deplacer_tente(
        poste_id, user, data.position.valeurs(), data.motif, data.precision
    )
    return PosteOut.of(tente)


@postes_router.post("/{poste_id}/fermer", response_model=PosteOut)
def fermer_tente(
    poste_id: int, data: FermetureIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> PosteOut:
    return PosteOut.of(PosteCommandementService(db).fermer_tente(poste_id, user, data.motif, data.precision))


@postes_router.post("/{poste_id}/rejoindre", response_model=PresenceOut)
def rejoindre_tente(poste_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> PresenceOut:
    return PresenceOut.of(PosteCommandementService(db).rejoindre_tente(user, poste_id))


@postes_router.post("/{poste_id}/quitter", response_model=PresenceOut)
def quitter_tente(
    poste_id: int, data: DepartIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> PresenceOut:
    return PresenceOut.of(PosteCommandementService(db).quitter_tente(poste_id, user, data.motif, data.precision))
