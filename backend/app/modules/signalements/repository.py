"""Accès aux données des signalements et des routages."""

from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.modules.signalements.models import Routage, Signalement


class SignalementRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, signalement_id: int) -> Signalement | None:
        return self.db.get(Signalement, signalement_id)

    def list(
        self,
        auteur_id: int | None = None,
        statut: str | None = None,
        categorie: str | None = None,
        q: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[Signalement]:
        stmt = select(Signalement)
        if auteur_id is not None:
            stmt = stmt.where(Signalement.auteur_id == auteur_id)
        if statut:
            stmt = stmt.where(Signalement.statut == statut)
        if categorie:
            stmt = stmt.where(Signalement.categorie == categorie)
        if q:
            like = f"%{q.lower()}%"
            stmt = stmt.where(
                or_(
                    func.lower(Signalement.description).like(like),
                    func.lower(Signalement.commune).like(like),
                    func.lower(Signalement.wilaya).like(like),
                )
            )
        stmt = stmt.order_by(Signalement.cree_le.desc(), Signalement.id.desc())
        if limit is not None:
            stmt = stmt.limit(limit).offset(offset)
        return list(self.db.scalars(stmt))

    def visible_ids(self, user_id: int, module_id: int | None, commune_ids: set[int]) -> set[int]:
        """Signalements routés vers la personne, ou vers son module sur son territoire."""
        condition = Routage.destinataire_id == user_id
        if module_id is not None and commune_ids:
            condition = or_(condition, (Routage.module_id == module_id) & Signalement.commune_id.in_(commune_ids))
        # Regroupement : une catastrophe = une carte, celle de son signalement principal.
        rows = self.db.scalars(
            select(Routage.signalement_id).join(Signalement).where(condition, Signalement.principal_id.is_(None))
        )
        return set(rows)

    def by_ids(self, ids: set[int], statut: str | None = None, limit: int | None = None, offset: int = 0) -> list[Signalement]:
        if not ids:
            return []
        stmt = select(Signalement).where(Signalement.id.in_(ids))
        if statut:
            stmt = stmt.where(Signalement.statut == statut)
        stmt = stmt.order_by(Signalement.cree_le.desc(), Signalement.id.desc())
        if limit is not None:
            stmt = stmt.limit(limit).offset(offset)
        return list(self.db.scalars(stmt))

    def add(self, signalement: Signalement) -> Signalement:
        self.db.add(signalement)
        self.db.flush()
        return signalement

    def add_routage(self, routage: Routage) -> Routage:
        self.db.add(routage)
        self.db.flush()
        return routage
