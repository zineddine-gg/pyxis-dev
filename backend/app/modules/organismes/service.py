"""Paramétrage par l'administrateur : organismes, modules et consignes des catégories (RG11).

La table « type → modules » n'est plus modifiable (OC-11) : ses valeurs sont fixes, dans app/seed.py."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.database import atomic
from app.core.exceptions import ConflictError, NotFoundError
from app.modules.auth.models import User
from app.modules.journal.service import journaliser
from app.modules.organismes.models import Module, ModuleParType, Organisme, TypeCatastrophe
from app.modules.organismes.repository import ModuleRepository, OrganismeRepository
from app.modules.organismes.schemas import (
    EvenementOut,
    ModuleUpdate,
    OrganismeIn,
    OrganismeUpdate,
    TypeOut,
    TypeUpdate,
)
from app.modules.signalements.referentiels import EVENEMENTS
from app.modules.territoires.repository import TerritoireRepository


def type_out(t: TypeCatastrophe) -> TypeOut:
    return TypeOut(
        code=t.code,
        libelle=t.libelle,
        consignes=t.consignes,
        evenements=[EvenementOut(code=c, libelle=lib) for c, (lib, cat) in EVENEMENTS.items() if cat == t.code],
    )


class OrganismeService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = OrganismeRepository(db)
        self.modules = ModuleRepository(db)
        self.territoires = TerritoireRepository(db)

    def list(self, actif: bool | None, module_id: int | None = None) -> list[Organisme]:
        return self.repo.list(actif, module_id)

    def get(self, organisme_id: int) -> Organisme:
        organisme = self.repo.get(organisme_id)
        if organisme is None:
            raise NotFoundError("Organisme introuvable.")
        return organisme

    def _module(self, module_id: int) -> Module:
        module = self.modules.get(module_id)
        if module is None:
            raise NotFoundError("Module introuvable.")
        return module

    def _check_territoire(self, territoire_id: int | None) -> None:
        if territoire_id is not None and self.territoires.get(territoire_id) is None:
            raise NotFoundError("Territoire introuvable.")

    def create(self, data: OrganismeIn, acteur: User) -> Organisme:
        module = self._module(data.module_id)
        self._check_territoire(data.territoire_id)
        if self.repo.get_by_nom(data.nom):
            raise ConflictError("Un organisme porte déjà ce nom.")
        with atomic(self.db):
            organisme = self.repo.add(
                Organisme(
                    nom=data.nom.strip(),
                    sigle=data.sigle.strip(),
                    module=module.nom,
                    module_id=module.id,
                    territoire_id=data.territoire_id,
                    actif=True,
                )
            )
            journaliser(self.db, acteur, "ORGANISME_CREE", "organisme", organisme.id, nom=organisme.nom)
        return organisme

    def update(self, organisme_id: int, data: OrganismeUpdate, acteur: User) -> Organisme:
        organisme = self.get(organisme_id)
        changes = data.model_dump(exclude_unset=True)
        if "nom" in changes and changes["nom"].lower() != organisme.nom.lower() and self.repo.get_by_nom(changes["nom"]):
            raise ConflictError("Un organisme porte déjà ce nom.")
        if changes.get("module_id") is not None:
            organisme.module = self._module(changes["module_id"]).nom
        self._check_territoire(changes.get("territoire_id"))
        with atomic(self.db):
            for key, value in changes.items():
                setattr(organisme, key, value)
            journaliser(self.db, acteur, "ORGANISME_MODIFIE", "organisme", organisme.id, changements=changes)
        self.db.refresh(organisme)
        return organisme


class ModuleService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = ModuleRepository(db)

    def list(self) -> list[Module]:
        return self.repo.list()

    def update(self, module_id: int, data: ModuleUpdate, acteur: User) -> Module:
        module = self.repo.get(module_id)
        if module is None:
            raise NotFoundError("Module introuvable.")
        changes = data.model_dump(exclude_unset=True, exclude_none=True)
        with atomic(self.db):
            for key, value in changes.items():
                setattr(module, key, value.strip())
            journaliser(self.db, acteur, "MODULE_MODIFIE", "module", module.id, changements=changes)
        return module

    def types(self) -> list[TypeOut]:
        return [type_out(t) for t in self.repo.list_types()]

    def table_modules(self) -> list[ModuleParType]:
        """Table « type → modules » (fiche 02) : urgence et relèvement, par catégorie."""
        return self.repo.table_modules()

    def update_type(self, code: str, data: TypeUpdate, acteur: User) -> TypeOut:
        type_ = self.repo.get_type(code)
        if type_ is None:
            raise NotFoundError("Catégorie inconnue.")
        changes = data.model_dump(exclude_unset=True, exclude_none=True)
        with atomic(self.db):
            for key, value in changes.items():
                setattr(type_, key, value.strip())
            journaliser(self.db, acteur, "TYPE_MODIFIE", "type", None, code=code, champs=sorted(changes))
        return type_out(type_)
