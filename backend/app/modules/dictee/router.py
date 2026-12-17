"""Dictée vocale : état du service et transcription d'un enregistrement (60 s au plus) ou d'un morceau de la dictée
en direct (sprint 6)."""

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from app.core.access.dependencies import get_current_user
from app.core.config import get_settings
from app.core.securite_http import compter_usage
from app.modules.auth.models import User
from app.modules.dictee import service

router = APIRouter(prefix="/api/dictee", tags=["Dictée vocale"])


class EtatOut(BaseModel):
    disponible: bool
    message: str
    duree_max_secondes: int
    # Langues de dictée ; « arabe_renforce » : un modèle plus précis que « base » (turbo, sinon small) transcrit
    # l'arabe, le français et l'anglais (sprint 4, D4). « kab » n'y figure que si le modèle kabyle est installé
    # (indiqué aussi par « kabyle »).
    langues: list[str] = ["fr", "ar", "en"]
    arabe_renforce: bool = False
    # Dictée en kabyle disponible (modèle local indépendant de Whisper).
    kabyle: bool = False
    # Tâche 62 : dictée en darija algérienne disponible (« arq » dans langues), modèle Whisper affiné installé.
    darija: bool = False
    # Modèles Whisper utilisés (noms des dossiers), si la dictée est disponible : transcription
    # (« whisper-large-v3-turbo » s'il est installé) et reconnaissance de la langue (« whisper-small »).
    modele_transcription: str | None = None
    modele_detection: str | None = None


class TranscriptionOut(BaseModel):
    texte: str
    langue: str
    duree: float


@router.get("/etat", response_model=EtatOut)
def dictation_status(_: User = Depends(get_current_user)) -> EtatOut:
    disponible, message = service.etat()
    kabyle = service.kabyle.disponible()
    darija = service.darija_disponible()
    if kabyle and not disponible:
        message = "Dictée disponible en kabyle seulement (le modèle arabe/français n'est pas installé)."
    modeles = service.modeles() if disponible else {}
    return EtatOut(
        disponible=disponible, message=message, duree_max_secondes=get_settings().dictee_duree_max_secondes,
        langues=sorted(service.LANGUES) + ([service.DARIJA] if darija else []) + ([service.KABYLE] if kabyle else []),
        arabe_renforce=disponible and service.arabe_renforce(), kabyle=kabyle, darija=darija,
        modele_transcription=modeles.get(service.TRANSCRIPTION), modele_detection=modeles.get(service.DETECTION),
    )


@router.post("", response_model=TranscriptionOut)
async def dictate(
    request: Request,
    audio: UploadFile = File(...),
    duree: float | None = Form(default=None),
    # fr, ar, en, auto (le serveur reconnaît l'arabe, le français ou l'anglais), kab (kabyle, choisi explicitement) ou
    # arq (darija algérienne, choisie explicitement ; repli sur l'arabe sans son modèle, réponse « ar »).
    # Dictée en direct : le navigateur impose aux morceaux suivants la langue reconnue sur le premier.
    langue: str = Form(default="auto"),
    # Facultatif : fin du texte déjà dicté (morceaux précédents), pour la continuité ; nettoyé et borné par le service.
    contexte: str | None = Form(default=None),
    user: User = Depends(get_current_user),
) -> TranscriptionOut:
    compter_usage(request, "dictee", user.id)  # suite 4, tâche 29 : 429 au-delà de la limite du compte
    limite = get_settings().dictee_taille_max_mo * 1024 * 1024
    contenu = await audio.read(limite + 1)
    # Calcul long (plusieurs secondes) : hors de la boucle du serveur, qui continue de répondre aux autres.
    return TranscriptionOut(**await run_in_threadpool(service.transcrire, contenu, duree, langue, contexte))
