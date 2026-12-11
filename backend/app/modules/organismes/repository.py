from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.organismes.models import Module, ModuleParType, Organisme, TypeCatastrophe


class OrganismeRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, organisme_id: int) -> Organisme | None:
        return self.db.get(Organisme, organisme_id)

    def get_by_nom(self, nom: str) -> Organisme | None:
        return self.db.scalar(select(Organisme).where(func.lower(Organisme.nom) == nom.lower()))

    def list(self, actif: bool | None = None, module_id: int | None = None) -> list[Organisme]:
        stmt = select(Organisme)
        if actif is not None:
            stmt = stmt.where(Organisme.actif == actif)
        if module_id is not None:
            stmt = stmt.where(Organisme.module_id == module_id)
        return list(self.db.scalars(stmt.order_by(Organisme.module_id, Organisme.nom)))

    def add(self, organisme: Organisme) -> Organisme:
        self.db.add(organisme)
        self.db.flush()
        return organisme


class ModuleRepository:
    """Modules, catégories et table « type → modules »."""

    def __init__(self, db: Session):
        self.db = db

    def get(self, module_id: int) -> Module | None:
        return self.db.get(Module, module_id)

    def by_numero(self, numero: int) -> Module | None:
        return self.db.scalar(select(Module).where(Module.numero == numero))

    def list(self) -> list[Module]:
        return list(self.db.scalars(select(Module).order_by(Module.numero)))

    def get_type(self, code: str) -> TypeCatastrophe | None:
        return self.db.get(TypeCatastrophe, code)

    def list_types(self) -> list[TypeCatastrophe]:
        types = list(self.db.scalars(select(TypeCatastrophe)))
        return sorted(types, key=lambda t: int(t.code[1:]))

    def modules_for(self, type_code: str, etape: str) -> list[Module]:
        rows = self.db.scalars(
            select(ModuleParType).where(ModuleParType.type_code == type_code, ModuleParType.etape == etape)
        )
        return sorted((r.module for r in rows), key=lambda m: m.numero)

    def table_modules(self) -> list[ModuleParType]:
        return list(self.db.scalars(select(ModuleParType).order_by(ModuleParType.type_code, ModuleParType.etape)))
