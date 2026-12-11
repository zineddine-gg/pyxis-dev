from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.access.dependencies import require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.modules.auth.models import User
from app.modules.territoires.schemas import TerritoireIn, TerritoireOut, TerritoireUpdate, VoisinageIn, VoisinageOut
from app.modules.territoires.service import TerritoireService

router = APIRouter(prefix="/api/territoires", tags=["Territoires"])
voisinages_router = APIRouter(prefix="/api/admin/voisinages", tags=["Administration"])

_admin = require_permission(Perm.REFERENTIEL_GERER)


@router.get("", response_model=list[TerritoireOut])
def list_territoires(
    type: str | None = None,
    parent_id: int | None = None,
    db: Session = Depends(get_db),
) -> list[TerritoireOut]:
    """Route publique : le visiteur choisit sa commune à l'inscription pour recevoir les alertes."""
    return [TerritoireOut.of(t) for t in TerritoireService(db).list(type, parent_id)]


@router.post("", response_model=TerritoireOut, status_code=status.HTTP_201_CREATED)
def create_territoire(data: TerritoireIn, db: Session = Depends(get_db), user: User = Depends(_admin)) -> TerritoireOut:
    return TerritoireOut.of(TerritoireService(db).create(data, user))


@router.patch("/{territoire_id}", response_model=TerritoireOut)
def update_territoire(
    territoire_id: int, data: TerritoireUpdate, db: Session = Depends(get_db), user: User = Depends(_admin)
) -> TerritoireOut:
    return TerritoireOut.of(TerritoireService(db).update(territoire_id, data, user))


@voisinages_router.get("", response_model=list[VoisinageOut])
def list_voisinages(db: Session = Depends(get_db), user: User = Depends(_admin)) -> list[VoisinageOut]:
    return [VoisinageOut.of(v) for v in TerritoireService(db).voisinages(user)]


@voisinages_router.post("", response_model=VoisinageOut, status_code=status.HTTP_201_CREATED)
def add_voisinage(data: VoisinageIn, db: Session = Depends(get_db), user: User = Depends(_admin)) -> VoisinageOut:
    return VoisinageOut.of(TerritoireService(db).add_voisinage(data.territoire_a_id, data.territoire_b_id, user))


@voisinages_router.delete("/{voisinage_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_voisinage(voisinage_id: int, db: Session = Depends(get_db), user: User = Depends(_admin)) -> Response:
    TerritoireService(db).delete_voisinage(voisinage_id, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
