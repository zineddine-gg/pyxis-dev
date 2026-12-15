"""Route POST /vision/analyser (suite 5, tâche 32).

À brancher dans l'application du service IA par une seule ligne :

    from app.api.vision import router as vision_router
    app.include_router(vision_router)

Réponses :
- 200 : {"analyse": {...}, "modele": "...", "duree_ms": ...} ;
- 422 : image absente, vide, trop grande, d'un autre format que JPEG, PNG ou WebP, ou illisible ;
- 502 : réponse du modèle hors schéma ou contraire aux règles (refusée, jamais devinée) ;
- 503 : Ollama injoignable, modèle absent, ou autre analyse en cours depuis trop longtemps (en-tête Retry-After) ;
- 504 : le modèle n'a pas répondu dans le délai VISION_TIMEOUT.
Le détail de chaque erreur est un code court, jamais le texte du modèle ni le contenu de l'image.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app.vision.client import ClientOllama, ModeleIndisponible, ModeleTropLent
from app.vision.config import lire_reglages
from app.vision.image import TYPES_ACCEPTES, ImageIllisible
from app.vision.schema import ReponseAnalyse
from app.vision.service import ReponseNonConforme, ServiceOccupe, ServiceVision

router = APIRouter(prefix="/vision", tags=["vision"])


@lru_cache(maxsize=1)
def obtenir_service() -> ServiceVision:
    reglages = lire_reglages()
    return ServiceVision(reglages, ClientOllama(reglages))


@router.post("/analyser", response_model=ReponseAnalyse)
def analyser(
    image: Annotated[UploadFile, File()], service: Annotated[ServiceVision, Depends(obtenir_service)]
) -> ReponseAnalyse:
    # Route synchrone : FastAPI l'exécute dans un fil à part, l'attente du modèle ne bloque pas le serveur.
    type_declare = (image.content_type or "").split(";")[0].strip().lower()
    if type_declare not in TYPES_ACCEPTES:
        raise HTTPException(422, detail="format")
    donnees = image.file.read(service.reglages.taille_max_octets + 1)
    try:
        return service.analyser(donnees)
    except ImageIllisible as exc:
        raise HTTPException(422, detail=exc.code) from None
    except ServiceOccupe:
        raise HTTPException(503, detail="occupe", headers={"Retry-After": "30"}) from None
    except ModeleIndisponible as exc:
        raise HTTPException(503, detail=exc.code) from None
    except ModeleTropLent:
        raise HTTPException(504, detail="trop_lent") from None
    except ReponseNonConforme:
        raise HTTPException(502, detail="reponse_non_conforme") from None
