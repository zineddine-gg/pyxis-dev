from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.access.dependencies import require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.core.pagination import Page
from app.modules.auth.models import User
from app.modules.moyens.controle import aujourd_hui_algerie, delai_mois
from app.modules.moyens.schemas import ControleIn, MoyenIn, MoyenOut, MoyenUpdate
from app.modules.moyens.service import MoyenService

router = APIRouter(prefix="/api/moyens", tags=["Moyens matériels"])


@router.get("", response_model=list[MoyenOut])
def list_moyens(
    etat: str | None = None,
    page: Page = Depends(),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.MOYEN_GERER, Perm.MOYEN_LIRE_TOUS)),
) -> list[MoyenOut]:
    mois, aujourd_hui = delai_mois(db), aujourd_hui_algerie()
    return [MoyenOut.of(m, mois, aujourd_hui) for m in MoyenService(db).list_for(user, etat, page.limit, page.offset)]


@router.post("", response_model=MoyenOut, status_code=status.HTTP_201_CREATED)
def create_moyen(
    data: MoyenIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.MOYEN_GERER)),
) -> MoyenOut:
    return MoyenOut.of(MoyenService(db).create(data, user), delai_mois(db))


@router.patch("/{moyen_id}", response_model=MoyenOut)
def update_moyen(
    moyen_id: int,
    data: MoyenUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.MOYEN_GERER)),
) -> MoyenOut:
    return MoyenOut.of(MoyenService(db).update(moyen_id, data, user), delai_mois(db))


@router.post("/{moyen_id}/controle", response_model=MoyenOut)
def controler_moyen(
    moyen_id: int,
    data: ControleIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.MOYEN_GERER)),
) -> MoyenOut:
    """L4 (tâche C) : date du dernier contrôle du moyen (décret 19-59, art. 46 al. 3), par le PCO ou le directeur."""
    return MoyenOut.of(MoyenService(db).controler(moyen_id, user, data.controle_le, data.etat), delai_mois(db))
