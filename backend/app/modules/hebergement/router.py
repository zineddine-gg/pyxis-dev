"""Routes des sites d'hébergement provisoire (L6, module 7 ; décret 19-59, art. 16 ; loi 24-04, art. 68). Partie
soumise à un ordre de changement (OC) avant fusion : routeur à part, retiré de main.py en une ligne."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.access.dependencies import require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.modules.auth.models import User
from app.modules.hebergement.schemas import (
    HebergementPlanOut, OccupationIn, PositionIn, RetraitIn, SiteIn, SiteOut, SitePlanOut,
)
from app.modules.hebergement.service import HebergementService

router = APIRouter(tags=["hebergement"])

_lecture = require_permission(Perm.HEBERGEMENT_LIRE)
_gerer = require_permission(Perm.HEBERGEMENT_GERER)
_plan = require_permission(Perm.PLAN_LIRE)


@router.get("/api/hebergement/sites", response_model=list[SiteOut])
def list_sites(territoire_id: int | None = None, retires: bool = False, db: Session = Depends(get_db),
               user: User = Depends(_lecture)) -> list[SiteOut]:
    return [SiteOut.of(s) for s in HebergementService(db).lister(user, territoire_id, retires)]


@router.post("/api/hebergement/sites", response_model=SiteOut, status_code=status.HTTP_201_CREATED)
def create_site(data: SiteIn, db: Session = Depends(get_db), user: User = Depends(_gerer)) -> SiteOut:
    return SiteOut.of(HebergementService(db).ajouter(user, data.nom, data.capacite, data.source_document))


@router.post("/api/hebergement/sites/{site_id}/retirer", response_model=SiteOut)
def remove_site(site_id: int, data: RetraitIn, db: Session = Depends(get_db), user: User = Depends(_gerer)) -> SiteOut:
    return SiteOut.of(HebergementService(db).retirer(site_id, user, data.motif))


@router.put("/api/hebergement/sites/{site_id}/position", response_model=SiteOut)
def place_site(site_id: int, data: PositionIn, db: Session = Depends(get_db), user: User = Depends(_gerer)) -> SiteOut:
    return SiteOut.of(HebergementService(db).positionner(site_id, user, data.latitude, data.longitude))


@router.get("/api/plans/{plan_id}/hebergement", response_model=HebergementPlanOut)
def plan_housing(plan_id: int, db: Session = Depends(get_db), user: User = Depends(_plan)) -> HebergementPlanOut:
    plan, lignes = HebergementService(db).du_plan(plan_id, user)
    sites = [SitePlanOut.of(s, o) for s, o in lignes]
    ouverts = [s for s in sites if s.ouvert]
    return HebergementPlanOut(
        plan_id=plan.id, exercice=plan.exercice, sites=sites, sites_ouverts=len(ouverts),
        capacite_ouverte=sum(s.site.capacite for s in ouverts), occupation=sum(s.occupation for s in ouverts),
    )


def _ligne(service: HebergementService, plan_id: int, site_id: int) -> SitePlanOut:
    occupation = service._occupation(plan_id, site_id)
    return SitePlanOut.of(occupation.site, occupation)


@router.post("/api/plans/{plan_id}/hebergement/{site_id}/ouvrir", response_model=SitePlanOut)
def open_site(plan_id: int, site_id: int, db: Session = Depends(get_db), user: User = Depends(_gerer)) -> SitePlanOut:
    service = HebergementService(db)
    service.ouvrir(plan_id, site_id, user)
    return _ligne(service, plan_id, site_id)


@router.put("/api/plans/{plan_id}/hebergement/{site_id}", response_model=SitePlanOut)
def update_occupation(plan_id: int, site_id: int, data: OccupationIn, db: Session = Depends(get_db),
                      user: User = Depends(_gerer)) -> SitePlanOut:
    service = HebergementService(db)
    service.mettre_a_jour(plan_id, site_id, user, data.occupation)
    return _ligne(service, plan_id, site_id)


@router.post("/api/plans/{plan_id}/hebergement/{site_id}/fermer", response_model=SitePlanOut)
def close_site(plan_id: int, site_id: int, db: Session = Depends(get_db), user: User = Depends(_gerer)) -> SitePlanOut:
    service = HebergementService(db)
    service.fermer(plan_id, site_id, user)
    return _ligne(service, plan_id, site_id)
