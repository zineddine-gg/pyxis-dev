"""Routes du conseiller (suite 6, tâche 42), sous /conseil. Nouvelles routes uniquement : /ask, /scenarios/exercice,
/anomalies/evacuation et /scenarios/evaluer-simulation ne sont pas touchées.

À brancher dans l'application du service IA par une seule ligne :

    from app.api.conseil import router as conseil_router
    app.include_router(conseil_router)

- POST /conseil/conseiller : conseils d'un des 7 cas (évacuation, première heure, oublis, et si, point de situation,
  plan ORSEC du semestre, après levée) ;
- POST /conseil/anomalies : classement des anomalies constatées par les règles (tâche 41) ;
- POST /conseil/apres-exercice : relecture du contenu d'un exercice terminé (route à part).
Réponses d'erreur : 502 réponse hors schéma, 503 occupé ou Ollama injoignable (Retry-After), 504 trop lent. Le détail est
un code court, jamais le texte du modèle.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from app.conseil.client import ClientOllama, ModeleIndisponible, ModeleTropLent
from app.conseil.config import lire_reglages
from app.conseil.schema import DemandeAnomalies, DemandeApresExercice, DemandeConseil, ReponseConseils
from app.conseil.service import ReponseNonConforme, ServiceConseil, ServiceOccupe

router = APIRouter(prefix="/conseil", tags=["conseil"])


@lru_cache(maxsize=1)
def obtenir_service() -> ServiceConseil:
    reglages = lire_reglages()
    return ServiceConseil(reglages, ClientOllama(reglages))


def _executer(appel: Callable[[], Any]) -> Any:
    try:
        return appel()
    except ServiceOccupe:
        raise HTTPException(503, detail="occupe", headers={"Retry-After": "30"}) from None
    except ModeleIndisponible as exc:
        raise HTTPException(503, detail=exc.code) from None
    except ModeleTropLent:
        raise HTTPException(504, detail="trop_lent") from None
    except ReponseNonConforme:
        raise HTTPException(502, detail="reponse_non_conforme") from None


@router.post("/conseiller", response_model=ReponseConseils)
def conseiller(demande: DemandeConseil, service: Annotated[ServiceConseil, Depends(obtenir_service)]):
    return _executer(lambda: service.conseiller(demande))


@router.post("/anomalies")
def anomalies(demande: DemandeAnomalies, service: Annotated[ServiceConseil, Depends(obtenir_service)]) -> dict:
    return _executer(lambda: service.anomalies(demande))


@router.post("/apres-exercice")
def apres_exercice(demande: DemandeApresExercice, service: Annotated[ServiceConseil, Depends(obtenir_service)]) -> dict:
    return _executer(lambda: service.apres_exercice(demande))
