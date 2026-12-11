from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.access.dependencies import require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.core.pagination import Page
from app.modules.auth.models import User
from app.modules.journal.service import JournalService

router = APIRouter(prefix="/api/journal", tags=["Journal"])


class JournalOut(BaseModel):
    id: int
    date: datetime
    acteur: str | None
    action: str
    objet_type: str
    objet_id: int | None
    details: dict


@router.get("", response_model=list[JournalOut])
def list_journal(
    action: str | None = None,
    objet_type: str | None = None,
    page: Page = Depends(),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission(Perm.JOURNAL_LIRE)),
) -> list[JournalOut]:
    return [
        JournalOut(
            id=j.id,
            date=j.date,
            acteur=j.acteur.nom_complet if j.acteur else "Plateforme",
            action=j.action,
            objet_type=j.objet_type,
            objet_id=j.objet_id,
            details=j.details or {},
        )
        for j in JournalService(db).list(action, objet_type, page.limit, page.offset)
    ]
