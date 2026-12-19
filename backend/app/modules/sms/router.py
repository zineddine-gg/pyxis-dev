"""Accusés des SMS renvoyés par le téléphone passerelle (ZSMS).

Pas de compte CADM : le téléphone signe chaque accusé avec la clé de signature réglée des deux côtés
(SMS_GATE_CLE_SIGNATURE), contrôlée ici. Sans ce réglage, ou avec une signature fausse ou trop ancienne, l'accusé est
refusé. Les réponses n'ont pas de texte : seul le téléphone les lit.
"""

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.sms import service

router = APIRouter(prefix="/api/sms", tags=["SMS"])

TAILLE_MAX = 16_384


@router.post("/etat", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
async def recevoir_etat(requete: Request, db: Session = Depends(get_db)) -> Response:
    # Accusés non réglés, trop gros, signature absente, fausse ou trop ancienne : 401, comme toute route sans accès.
    corps = await requete.body()
    if not service.accuses_actifs() or len(corps) > TAILLE_MAX or not service.signature_valide(
        corps, requete.headers.get("X-Signature"), requete.headers.get("X-Timestamp")
    ):
        return Response(status_code=status.HTTP_401_UNAUTHORIZED)
    if service.recevoir_accuse(db, corps) == "illisible":
        return Response(status_code=status.HTTP_400_BAD_REQUEST)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
