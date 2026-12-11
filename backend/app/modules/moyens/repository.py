from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.moyens.models import Moyen
from app.modules.organismes.models import Organisme


class MoyenRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, moyen_id: int) -> Moyen | None:
        return self.db.get(Moyen, moyen_id)

    def list(
        self,
        territoire_ids: set[int] | None = None,
        module_id: int | None = None,
        etat: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[Moyen]:
        stmt = select(Moyen).join(Organisme, Moyen.organisme_id == Organisme.id)
        if territoire_ids is not None:
            if not territoire_ids:
                return []
            stmt = stmt.where(Moyen.territoire_id.in_(territoire_ids))
        if module_id is not None:
            stmt = stmt.where(Organisme.module_id == module_id)
        if etat:
            stmt = stmt.where(Moyen.etat == etat)
        stmt = stmt.order_by(Organisme.module_id, Moyen.type, Moyen.designation)
        if limit is not None:
            stmt = stmt.limit(limit).offset(offset)
        return list(self.db.scalars(stmt))

    def organisme_du_module(self, module_id: int) -> Organisme | None:
        """Organisme par défaut d'un module (le premier actif), pour les moyens saisis par le PCO."""
        return self.db.scalar(
            select(Organisme).where(Organisme.module_id == module_id, Organisme.actif.is_(True)).order_by(Organisme.id)
        )

    def add(self, moyen: Moyen) -> Moyen:
        self.db.add(moyen)
        self.db.commit()
        self.db.refresh(moyen)
        return moyen

    def save(self, moyen: Moyen) -> Moyen:
        self.db.commit()
        self.db.refresh(moyen)
        return moyen
