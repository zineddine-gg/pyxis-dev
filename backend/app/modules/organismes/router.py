"""Routes : organismes, référentiel des formulaires et paramétrage des modules par l'administrateur."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_current_user, require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.modules.auth.models import User
from app.modules.auth.numeros import indicatifs_fixe
from app.modules.organismes.schemas import (
    ModuleOut,
    ModuleParTypeOut,
    ModuleUpdate,
    OrganismeIn,
    OrganismeOut,
    OrganismeUpdate,
    ReferentielOut,
    TypeOut,
    TypeUpdate,
)
from app.modules.organismes.service import ModuleService, OrganismeService

router = APIRouter(prefix="/api/organismes", tags=["Organismes"])
referentiel_router = APIRouter(prefix="/api/referentiel", tags=["Référentiel"])
admin_router = APIRouter(prefix="/api/admin", tags=["Administration"])

_admin = require_permission(Perm.REFERENTIEL_GERER)


@router.get("", response_model=list[OrganismeOut])
def list_organismes(
    actif: bool | None = None,
    module_id: int | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[OrganismeOut]:
    return [OrganismeOut.of(o) for o in OrganismeService(db).list(actif, module_id)]


@router.post("", response_model=OrganismeOut, status_code=status.HTTP_201_CREATED)
def create_organisme(data: OrganismeIn, db: Session = Depends(get_db), user: User = Depends(_admin)) -> OrganismeOut:
    return OrganismeOut.of(OrganismeService(db).create(data, user))


@router.patch("/{organisme_id}", response_model=OrganismeOut)
def update_organisme(
    organisme_id: int, data: OrganismeUpdate, db: Session = Depends(get_db), user: User = Depends(_admin)
) -> OrganismeOut:
    return OrganismeOut.of(OrganismeService(db).update(organisme_id, data, user))


@referentiel_router.get("", response_model=ReferentielOut)
def referentiel(db: Session = Depends(get_db), _: User = Depends(get_current_user)) -> ReferentielOut:
    service = ModuleService(db)
    return ReferentielOut(modules=[ModuleOut.of(m) for m in service.list()], types=service.types(),
                          modules_par_type=[ModuleParTypeOut.of(m) for m in service.table_modules()],
                          indicatifs_fixe=indicatifs_fixe())


@admin_router.get("/modules", response_model=list[ModuleOut])
def list_modules(db: Session = Depends(get_db), _: User = Depends(_admin)) -> list[ModuleOut]:
    return [ModuleOut.of(m) for m in ModuleService(db).list()]


@admin_router.patch("/modules/{module_id}", response_model=ModuleOut)
def update_module(module_id: int, data: ModuleUpdate, db: Session = Depends(get_db), user: User = Depends(_admin)) -> ModuleOut:
    return ModuleOut.of(ModuleService(db).update(module_id, data, user))


@admin_router.get("/types", response_model=list[TypeOut])
def list_types(db: Session = Depends(get_db), _: User = Depends(_admin)) -> list[TypeOut]:
    return ModuleService(db).types()


@admin_router.patch("/types/{code}", response_model=TypeOut)
def update_type(code: str, data: TypeUpdate, db: Session = Depends(get_db), user: User = Depends(_admin)) -> TypeOut:
    return ModuleService(db).update_type(code, data, user)
