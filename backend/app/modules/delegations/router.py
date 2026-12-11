"""Routes des délégations : le wali ou le président de l'APC désigne son représentant pour la conduite de la crise
(décret 19-59, art. 29 et 36), pour une durée de 30 jours au plus, et peut y mettre fin à tout moment."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_current_user
from app.core.database import get_db
from app.modules.auth.models import User
from app.modules.delegations.schemas import CompteDelegableOut, DelegationIn, DelegationOut
from app.modules.delegations.service import DelegationService

router = APIRouter(prefix="/api/delegations", tags=["delegations"])


@router.get("", response_model=list[DelegationOut])
def list_delegations(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[DelegationOut]:
    """Autorité : les délégations de son territoire ; autre compte : celles dont il est le représentant."""
    return [DelegationOut.of(d) for d in DelegationService(db).lister(user)]


@router.get("/candidats", response_model=list[CompteDelegableOut])
def delegation_candidates(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[CompteDelegableOut]:
    """Comptes de son territoire que l'autorité peut désigner (pas de saisie libre d'un nom)."""
    return [
        CompteDelegableOut(
            id=u.id, nom_complet=u.nom_complet, role_code=u.role_code, role_libelle=u.role.libelle,
            module_numero=u.module.numero if u.module else None,
        )
        for u in DelegationService(db).candidats(user)
    ]


@router.post("", response_model=DelegationOut, status_code=status.HTTP_201_CREATED)
def create_delegation(data: DelegationIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> DelegationOut:
    delegation = DelegationService(db).creer(user, data.delegue_id, data.debut, data.fin, data.motif, data.precision)
    return DelegationOut.of(delegation)


@router.post("/{delegation_id}/revoquer", response_model=DelegationOut)
def revoke_delegation(delegation_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> DelegationOut:
    return DelegationOut.of(DelegationService(db).revoquer(delegation_id, user))
