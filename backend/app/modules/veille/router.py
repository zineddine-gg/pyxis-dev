"""Routes de la cellule de veille de la wilaya (L6, décret 19-59, art. 21) : la cellule émet et lève les bulletins ;
les autorités, secrétaires généraux, PCO et PCF des territoires concernés les lisent."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.access.dependencies import require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.modules.auth.models import User
from app.modules.veille.schemas import BulletinIn, BulletinOut, LeveeIn
from app.modules.veille.service import VeilleService

router = APIRouter(prefix="/api/veille", tags=["veille"])

_lecture = require_permission(Perm.VEILLE_LIRE)
_emettre = require_permission(Perm.VEILLE_EMETTRE)


def _out(service: VeilleService, bulletin) -> BulletinOut:
    return BulletinOut.of(bulletin, service.zones_citees(bulletin))


@router.get("/bulletins", response_model=list[BulletinOut])
def list_bulletins(en_cours: bool = False, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> list[BulletinOut]:
    service = VeilleService(db)
    return [_out(service, b) for b in service.lister(user, en_cours)]


@router.get("/choix")
def bulletin_choices(db: Session = Depends(get_db), user: User = Depends(_emettre)) -> dict:
    """Communes et zones à risque de la wilaya que la cellule peut citer, et les durées proposées."""
    return VeilleService(db).choix(user)


@router.post("/bulletins", response_model=BulletinOut, status_code=status.HTTP_201_CREATED)
def create_bulletin(data: BulletinIn, db: Session = Depends(get_db), user: User = Depends(_emettre)) -> BulletinOut:
    service = VeilleService(db)
    bulletin = service.emettre(
        user, data.type_code, data.niveau, data.source, data.precision, data.commune_ids, data.zone_ids,
        data.duree_heures, data.debut, zones_surveillance=data.zones_surveillance,
    )
    return _out(service, bulletin)


@router.get("/bulletins/{bulletin_id}", response_model=BulletinOut)
def bulletin_detail(bulletin_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> BulletinOut:
    service = VeilleService(db)
    return _out(service, service.get_for(bulletin_id, user))


@router.post("/bulletins/{bulletin_id}/lever", response_model=BulletinOut)
def lift_bulletin(bulletin_id: int, data: LeveeIn, db: Session = Depends(get_db), user: User = Depends(_emettre)) -> BulletinOut:
    service = VeilleService(db)
    return _out(service, service.lever(bulletin_id, user, data.motif, data.precision))
