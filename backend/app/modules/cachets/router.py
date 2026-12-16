"""Routes du cachet et de la signature scannés (suite 7, tâche 51). Les droits sont dans service.py."""

from datetime import datetime

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_current_user
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.modules.auth.models import User
from app.modules.cachets.models import ACTES, SORTES
from app.modules.cachets.service import CachetService

router = APIRouter(prefix="/api/cachets", tags=["Cachet et signature"])


def _connu(valeur: str, admis: tuple[str, ...]) -> str:
    # Valeur inconnue dans le chemin : 404 comme une ressource absente (pas de 422 qui la décrit).
    if valeur not in admis:
        raise NotFoundError("Image introuvable.")
    return valeur


class MesImagesOut(BaseModel):
    # « autorite », « representant » ou None (le compte ne peut pas déposer).
    qualite: str | None
    cachet: datetime | None
    signature: datetime | None


@router.get("/moi", response_model=MesImagesOut)
def mes_images(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MesImagesOut:
    return MesImagesOut(**CachetService(db).etat(user))


@router.post("/moi/{sorte}", response_model=MesImagesOut)
def deposer(sorte: str, fichier: UploadFile | None = File(None), db: Session = Depends(get_db),
            user: User = Depends(get_current_user)) -> MesImagesOut:
    """Dépose ou remplace son cachet ou sa signature (PNG ou JPEG, 1 Mo au plus, image ré-encodée)."""
    return MesImagesOut(**CachetService(db).deposer(user, _connu(sorte, SORTES), fichier.file if fichier else None,
                                                     fichier.content_type if fichier else None))


@router.delete("/moi/{sorte}", response_model=MesImagesOut)
def retirer(sorte: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MesImagesOut:
    return MesImagesOut(**CachetService(db).retirer(user, _connu(sorte, SORTES)))


@router.get("/moi/{sorte}/image")
def mon_image(sorte: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> FileResponse:
    chemin, media = CachetService(db).image_du_compte(user, _connu(sorte, SORTES))
    return FileResponse(chemin, media_type=media, headers={"Cache-Control": "no-store"})


@router.get("/plans/{plan_id}/{acte}/{sorte}")
def image_du_plan(plan_id: int, acte: str, sorte: str, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)) -> FileResponse:
    """Copie figée au moment de l'acte : mêmes droits que la lecture du plan entier, jamais le citoyen."""
    chemin, media = CachetService(db).image_du_plan(user, plan_id, _connu(acte, ACTES), _connu(sorte, SORTES))
    return FileResponse(chemin, media_type=media, headers={"Cache-Control": "no-store"})
