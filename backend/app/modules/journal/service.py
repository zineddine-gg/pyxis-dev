"""Écriture et lecture du journal. Chaque opération métier y inscrit sa décision."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.auth.models import User
from app.modules.journal.fonctions import fonction_a_recopier
from app.modules.journal.models import Journal


def journaliser(
    db: Session,
    acteur: User | None,
    action: str,
    objet_type: str,
    objet_id: int | None,
    **details: object,
) -> Journal:
    # OC-13 C4 (D40) : fonction de l'auteur au moment de l'action, pour la main courante du plan.
    if "fonction" not in details:
        details["fonction"] = fonction_a_recopier(action, acteur)
    entry = Journal(
        acteur_id=acteur.id if acteur else None,
        action=action,
        objet_type=objet_type,
        objet_id=objet_id,
        details={k: v for k, v in details.items() if v is not None},
    )
    db.add(entry)
    db.flush()
    return entry


class JournalService:
    def __init__(self, db: Session):
        self.db = db

    def list(
        self, action: str | None = None, objet_type: str | None = None, limit: int = 200, offset: int = 0
    ) -> list[Journal]:
        stmt = select(Journal)
        if action:
            stmt = stmt.where(Journal.action == action)
        if objet_type:
            stmt = stmt.where(Journal.objet_type == objet_type)
        return list(self.db.scalars(stmt.order_by(Journal.id.desc()).limit(limit).offset(offset)))
