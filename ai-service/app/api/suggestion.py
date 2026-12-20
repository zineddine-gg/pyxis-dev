"""Route de suggestion automatique pour les signalements (D10)."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.llm.classifier import classifier_texte

router = APIRouter(prefix="", tags=["Suggestions"])


class DemandeSuggestion(BaseModel):
    description: str = Field(min_length=5, max_length=2000)
    degats: list[str] = Field(default_factory=list)
    nombre_personnes: int = Field(default=0, ge=0)


class ReponseSuggestion(BaseModel):
    categorie: str
    gravite: int
    confiance: float
    explication: str


@router.post("/suggest", response_model=ReponseSuggestion)
def suggest(demande: DemandeSuggestion) -> ReponseSuggestion:
    res = classifier_texte(
        description=demande.description,
        degats=demande.degats,
        nombre_personnes=demande.nombre_personnes,
    )
    return ReponseSuggestion(**res)
