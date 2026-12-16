"""Suite 6, tâche 39 : questions proposées à l'ouverture de l'assistant (route à part, le routeur de l'équipe ne
change pas)."""
from typing import Literal

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_current_user, require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.modules.assistant_ia.base.suggestions import suggestions
from app.modules.auth.models import User

assistant_base_router = APIRouter(prefix="/api/assistant/base", tags=["Assistant ORSEC"])


@assistant_base_router.get("/suggestions")
def lire_suggestions(
    langue: Literal["fr", "ar"] = "fr",
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(require_permission(Perm.ASSISTANT_INTERROGER)),
) -> dict:
    return suggestions(db, user, langue)
