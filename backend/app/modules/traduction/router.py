"""Traduction locale d'un texte libre (français, arabe, kabyle, anglais) : tout compte connecté, citoyen compris."""

from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.core.access.dependencies import get_current_user
from app.core.securite_http import compter_usage
from app.modules.auth.models import User
from app.modules.traduction import service

router = APIRouter(prefix="/api/traduction", tags=["Traduction"])


class EtatOut(BaseModel):
    disponible: bool
    message: str
    langues: list[str]
    taille_max: int


class TraductionIn(BaseModel):
    texte: str = Field(min_length=1, max_length=service.TAILLE_MAX)
    # « auto » : la langue du texte est reconnue sur le serveur (écriture arabe, lettres ou mots kabyles, mots anglais, sinon français).
    source: Literal["auto", "fr", "ar", "kab", "en"] = "auto"
    cible: Literal["fr", "ar", "kab", "en"]


class TraductionOut(BaseModel):
    texte: str
    source: str
    cible: str


@router.get("/etat", response_model=EtatOut)
def translation_status(_: User = Depends(get_current_user)) -> EtatOut:
    disponible, message = service.etat()
    return EtatOut(disponible=disponible, message=message, langues=list(service.LANGUES), taille_max=service.TAILLE_MAX)


@router.post("", response_model=TraductionOut)
def translate(data: TraductionIn, request: Request, user: User = Depends(get_current_user)) -> TraductionOut:
    compter_usage(request, "traduction", user.id)  # suite 4, tâche 29 : 429 au-delà de la limite du compte
    # Fonction synchrone : FastAPI l'exécute hors de la boucle du serveur (calcul de quelques secondes).
    return TraductionOut(**service.traduire(data.texte, data.source, data.cible))
