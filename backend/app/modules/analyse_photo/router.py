"""Routes de l'analyse des photos (suite 5, tâche 33).

- `GET  /api/signalements/{id}/analyse-photo` : l'analyse et son croisement avec l'application ;
- `POST /api/signalements/{id}/analyse-photo/relancer` : relance d'une analyse impossible (PCO du module 1) ;
- `PUT  /api/signalements/{id}/analyse-photo/avis` : avis de la Protection civile (PCO du module 1) ;
- `GET  /api/analyses-photo/referentiel` : avis et motifs (fr et ar) ;
- `GET  /api/analyses-photo/statistiques` : comptes pour mesurer l'IA (administrateur).
Désactivée (ANALYSE_PHOTO_ACTIVE faux) : 404 partout, l'écran n'affiche rien.
"""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_current_user
from app.core.access.permissions import RoleCode
from app.core.database import get_db
from app.core.exceptions import NotFoundError, PermissionDeniedError
from app.modules.analyse_photo import referentiels as ref
from app.modules.analyse_photo.service import AnalysePhotoService, active
from app.modules.auth.models import User

router = APIRouter(prefix="/api/signalements", tags=["Analyse des photos"])
admin_router = APIRouter(prefix="/api/analyses-photo", tags=["Analyse des photos"])


class AvisOut(BaseModel):
    avis: str
    motif: str | None
    precision: str | None
    le: datetime | None


class AnalysePhotoOut(BaseModel):
    signalement_id: int
    etat: str
    resultat: dict | None
    croisement: dict | None
    modele: str | None
    duree_ms: int | None
    essais: int
    erreur: str | None
    cree_le: datetime
    termine_le: datetime | None
    avis: AvisOut | None
    peut_relancer: bool
    peut_donner_avis: bool
    # Suite 7, tâche 49 : le PCO de la Protection civile peut corriger le type ; types proposés d'après l'écart.
    peut_corriger_type: bool = False
    types_proposes: list[str] = []
    # Rappel affiché avec le bloc : l'IA aide, la Protection civile décide.
    mention_fr: str = "Aide à la vérification : à confirmer par la Protection civile"
    mention_ar: str = "مساعدة على التحقق: يجب أن تؤكدها الحماية المدنية"


class AvisIn(BaseModel):
    avis: Literal["juste", "en_partie_juste", "fausse"]
    motif: str | None = None
    precision: str | None = Field(default=None, max_length=ref.PRECISION_MAX)


class Libelle(BaseModel):
    code: str
    fr: str
    ar: str


class ReferentielAnalyseOut(BaseModel):
    avis: list[Libelle]
    motifs: list[Libelle]


def get_service(db: Session = Depends(get_db)) -> AnalysePhotoService:
    return AnalysePhotoService(db)


@router.get("/{signalement_id}/analyse-photo", response_model=AnalysePhotoOut)
def lire(
    signalement_id: int,
    service: AnalysePhotoService = Depends(get_service),
    user: User = Depends(get_current_user),
) -> dict:
    return service.lire(signalement_id, user)


@router.post("/{signalement_id}/analyse-photo/relancer", response_model=AnalysePhotoOut)
def relancer(
    signalement_id: int,
    service: AnalysePhotoService = Depends(get_service),
    user: User = Depends(get_current_user),
) -> dict:
    return service.relancer(signalement_id, user)


@router.put("/{signalement_id}/analyse-photo/avis", response_model=AnalysePhotoOut)
def donner_avis(
    signalement_id: int,
    corps: AvisIn,
    service: AnalysePhotoService = Depends(get_service),
    user: User = Depends(get_current_user),
) -> dict:
    return service.donner_avis(signalement_id, user, corps.avis, corps.motif, corps.precision)


@admin_router.get("/referentiel", response_model=ReferentielAnalyseOut)
def referentiel(user: User = Depends(get_current_user)) -> ReferentielAnalyseOut:
    if not active() or user.role_code == RoleCode.CITOYEN:
        raise NotFoundError("Analyse introuvable.")
    return ReferentielAnalyseOut(
        avis=[Libelle(code=c, fr=fr, ar=ar) for c, (fr, ar) in ref.LIBELLES_AVIS.items()],
        motifs=[Libelle(code=c, fr=fr, ar=ar) for c, (fr, ar) in ref.MOTIFS_AVIS.items()],
    )


@admin_router.get("/statistiques")
def statistiques(
    service: AnalysePhotoService = Depends(get_service), user: User = Depends(get_current_user)
) -> dict:
    if not active():
        raise NotFoundError("Analyse introuvable.")
    if user.role_code != RoleCode.ADMIN:
        raise PermissionDeniedError("Réservé à l'administrateur.")
    return service.statistiques()
