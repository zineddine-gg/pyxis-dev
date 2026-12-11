from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.access.dependencies import require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.core.pagination import Page
from app.modules.auth.models import User
from app.modules.moyens.schemas import MoyenIn, MoyenOut, MoyenUpdate
from app.modules.moyens.service import MoyenService

router = APIRouter(prefix="/api/moyens", tags=["Moyens matériels"])


@router.get("", response_model=list[MoyenOut])
def list_moyens(
    etat: str | None = None,
    page: Page = Depends(),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.MOYEN_GERER, Perm.MOYEN_LIRE_TOUS)),
) -> list[MoyenOut]:
    return [MoyenOut.of(m) for m in MoyenService(db).list_for(user, etat, page.limit, page.offset)]


@router.post("", response_model=MoyenOut, status_code=status.HTTP_201_CREATED)
def create_moyen(
    data: MoyenIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.MOYEN_GERER)),
) -> MoyenOut:
    return MoyenOut.of(MoyenService(db).create(data, user))


@router.patch("/{moyen_id}", response_model=MoyenOut)
def update_moyen(
    moyen_id: int,
    data: MoyenUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.MOYEN_GERER)),
) -> MoyenOut:
    return MoyenOut.of(MoyenService(db).update(moyen_id, data, user))
