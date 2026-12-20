"""Route de propositions de mesures pour un signalement (EQ02-385, D33)."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.llm.actions import proposer_actions
from app.llm.client import LLMError
from app.schemas.scenario import DemandeActions, ReponseActions

router = APIRouter(tags=["Actions"])


@router.post("/actions", response_model=ReponseActions)
def actions(demande: DemandeActions, db: Session = Depends(get_db)) -> ReponseActions:
    """Propose jusqu'à trois mesures ORSEC sourcées, ou une abstention explicite."""
    try:
        return proposer_actions(db, demande)
    except LLMError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
