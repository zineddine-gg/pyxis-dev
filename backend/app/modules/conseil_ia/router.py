"""Suite 6, partie B : routes du conseiller. Rien ne déclenche d'action sur le plan : on lit, on classe, on note le
traitement d'une anomalie par l'humain."""
import json
import time
from typing import Literal

import anyio
from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.access.dependencies import _bearer, get_current_user, get_own_account
from app.core.config import get_settings
from app.core.database import get_db, new_session
from app.core.access.permissions import RoleCode
from app.core.exceptions import DomainError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.conseil_ia import anomalies as service_anomalies
from app.modules.conseil_ia import dossier as dossier_situation
from app.modules.conseil_ia.client import ConseilIndisponible
from app.modules.conseil_ia.models import MOTIFS_FAUSSE_ALERTE, REPORTS_MINUTES

conseil_router = APIRouter(prefix="/api/conseil", tags=["Conseiller IA"])
MESSAGE_CITOYEN = "Le conseiller est réservé aux comptes de l'administration."


def compte_pro(user: User = Depends(get_current_user)) -> User:
    """Le conseiller n'est pas ouvert aux citoyens (même pour les listes de choix). Le contrôle fin (rôle, plan,
    territoire, module) est dans les services."""
    if user.role_code == RoleCode.CITOYEN:
        raise PermissionDeniedError(MESSAGE_CITOYEN)
    return user
Langue = Literal["fr", "ar"]


@conseil_router.get("/plans/{plan_id}/dossier")
def lire_dossier(plan_id: int, db: Session = Depends(get_db), user: User = Depends(compte_pro)) -> dict:
    """Le dossier de situation du plan, avec les droits du compte (403/404 comme les écrans du plan)."""
    return dossier_situation.construire(db, user, plan_id).en_dict()


@conseil_router.get("/plans/{plan_id}/anomalies")
def lire_anomalies(plan_id: int, langue: Langue = "fr", db: Session = Depends(get_db),
                   user: User = Depends(compte_pro)) -> dict:
    """Anomalies constatées par les règles (tout de suite) et lecture de l'IA si elle a déjà eu lieu."""
    plan, lignes, portee = service_anomalies.lister_avec_portee(db, user, plan_id)
    return {"plan": plan.id, "exercice": plan.exercice,
            "anomalies": [service_anomalies.en_dict(a, langue, portee) for a in lignes]}


@conseil_router.get("/anomalies/choix")
def choix_traitement(user: User = Depends(compte_pro)) -> dict:
    return {"motifs_fausse_alerte": [{"code": c, "fr": fr, "ar": ar} for c, (fr, ar) in MOTIFS_FAUSSE_ALERTE.items()],
            "reports_minutes": list(REPORTS_MINUTES)}


class TraitementIn(BaseModel):
    etat: Literal["vue", "corrigee", "fausse_alerte", "reportee"]
    motif_code: str | None = None
    precision: str = Field(default="", max_length=500)
    reporter_minutes: int | None = None


@conseil_router.post("/anomalies/{anomalie_id}/traiter")
def traiter_anomalie(anomalie_id: int, donnees: TraitementIn, langue: Langue = "fr", db: Session = Depends(get_db),
                     user: User = Depends(compte_pro)) -> dict:
    a, portee = service_anomalies.traiter(db, user, anomalie_id, donnees.etat, donnees.motif_code,
                                          donnees.precision, donnees.reporter_minutes)
    return service_anomalies.en_dict(a, langue, portee)


@conseil_router.post("/plans/{plan_id}/anomalies/classer")
def classer_anomalies(plan_id: int, langue: Langue = "fr", db: Session = Depends(get_db),
                      user: User = Depends(compte_pro)) -> dict:
    """Deuxième temps : l'IA classe et explique. Service éteint ou trop lent : réponse simple, les règles restent."""
    try:
        return {"disponible": True, **service_anomalies.classer(db, user, plan_id, langue)}
    except ConseilIndisponible as exc:
        return {"disponible": False, "raison": exc.code}


# ------------------------------------------------------------------------------------------ tâche 42 : conseils
from app.modules.conseil_ia import conseiller  # noqa: E402
from app.modules.conseil_ia import avis as service_avis  # noqa: E402
from app.modules.conseil_ia import file as file_conseils  # noqa: E402

CasPlan = Literal["evacuation", "premiere_heure", "oublis", "et_si", "point_situation", "apres_levee"]


class DemandeConseilIn(BaseModel):
    cas: CasPlan
    langue: Langue = "fr"
    hypothese_code: str | None = Field(default=None, max_length=30)
    precision: str = Field(default="", max_length=conseiller.PRECISION_MAX)


class DemandeSimpleIn(BaseModel):
    langue: Langue = "fr"


@conseil_router.get("/choix")
def choix_conseils(langue: Langue = "fr", user: User = Depends(compte_pro)) -> dict:
    return conseiller.choix(langue)


def _reponse_depot(db: Session, user: User, calcul, langue: str) -> dict:
    """Tâche 43 : la réponse arrive tout de suite (202) avec la place dans la file ; les faits et les anomalies des
    règles sont joints pour être affichés sans attendre le conseiller. Les conseils suivent par le flux."""
    reponse = conseiller.en_dict(calcul, user, langue)
    reponse["position"] = file_conseils.position(db, calcul)
    immediat: dict = {}
    if calcul.plan_id is not None:
        try:
            immediat["dossier"] = dossier_situation.construire(db, user, calcul.plan_id).en_dict()
            _, lignes, portee = service_anomalies.lister_avec_portee(db, user, calcul.plan_id)
            immediat["anomalies"] = [service_anomalies.en_dict(a, langue, portee) for a in lignes]
        except DomainError:
            pass
    reponse["immediat"] = immediat
    return reponse


@conseil_router.post("/plans/{plan_id}/conseils", status_code=202)
def demander_conseils(plan_id: int, donnees: DemandeConseilIn, db: Session = Depends(get_db),
                      user: User = Depends(compte_pro)) -> dict:
    calcul = file_conseils.deposer(db, user, donnees.cas, plan_id=plan_id, langue=donnees.langue,
                                   hypothese_code=donnees.hypothese_code, precision=donnees.precision)
    return _reponse_depot(db, user, calcul, donnees.langue)


@conseil_router.post("/plans-orsec/{plan_orsec_id}/conseils", status_code=202)
def conseils_plan_orsec(plan_orsec_id: int, donnees: DemandeSimpleIn, db: Session = Depends(get_db),
                        user: User = Depends(compte_pro)) -> dict:
    calcul = file_conseils.deposer(db, user, "plan_orsec", plan_orsec_id=plan_orsec_id, langue=donnees.langue)
    return _reponse_depot(db, user, calcul, donnees.langue)


@conseil_router.post("/plans/{plan_id}/apres-exercice", status_code=202)
def relire_exercice(plan_id: int, donnees: DemandeSimpleIn, db: Session = Depends(get_db),
                    user: User = Depends(compte_pro)) -> dict:
    """Route à part : juge le contenu d'un exercice terminé (pas /scenarios/evaluer-simulation, qui reste tel quel)."""
    calcul = file_conseils.deposer(db, user, "apres_exercice", plan_id=plan_id, langue=donnees.langue)
    return _reponse_depot(db, user, calcul, donnees.langue)


@conseil_router.get("/calculs/{calcul_id}")
def lire_calcul(calcul_id: int, langue: Langue | None = None, db: Session = Depends(get_db),
                user: User = Depends(compte_pro)) -> dict:
    """Le calcul, sa place dans la file et, une fois fini, si la situation a changé depuis (proposer de recalculer)."""
    calcul = conseiller.lire(db, user, calcul_id)
    reponse = conseiller.en_dict(calcul, user, langue)
    reponse["position"] = file_conseils.position(db, calcul)
    reponse["situation_changee"] = file_conseils.situation_changee(db, user, calcul)
    reponse["avis"] = service_avis.du_calcul(db, calcul)
    return reponse


@conseil_router.post("/calculs/{calcul_id}/arreter")
def arreter_calcul(calcul_id: int, langue: Langue | None = None, db: Session = Depends(get_db),
                   user: User = Depends(compte_pro)) -> dict:
    """Bouton Arrêter : le calcul en attente s'arrête tout de suite, un calcul en cours à l'étape suivante."""
    return conseiller.en_dict(file_conseils.arreter(db, user, calcul_id), user, langue)


def _compte_du_flux(credentials: HTTPAuthorizationCredentials | None, calcul_id: int) -> int:
    """Mêmes contrôles que les autres routes (401, 404 pour le calcul d'un autre compte), session fermée tout de suite :
    le flux peut durer plusieurs minutes sans garder de connexion à la base."""
    with new_session() as db:
        user = compte_pro(get_current_user(get_own_account(credentials, db)))
        conseiller.lire(db, user, calcul_id)
        return user.id


async def _evenements(request: Request, calcul_id: int, user_id: int):
    yield "retry: 3000\n\n"
    precedent = None
    debut = time.monotonic()
    duree_max = get_settings().conseil_ia_delai_secondes * 3 + 120
    while True:
        etat = await anyio.to_thread.run_sync(file_conseils.etat_pour_flux, calcul_id, user_id)
        if etat is None:
            yield "event: fin\ndata: {\"raison\": \"introuvable\"}\n\n"
            return
        if etat != precedent:
            yield f"event: etat\ndata: {json.dumps(etat, ensure_ascii=False)}\n\n"
            precedent = etat
        if etat["etat"] not in file_conseils.ACTIFS:
            yield "event: fin\ndata: {\"raison\": \"termine\"}\n\n"
            return
        if time.monotonic() - debut > duree_max or await request.is_disconnected():
            return
        await anyio.sleep(1)


@conseil_router.get("/calculs/{calcul_id}/flux", response_class=StreamingResponse)
async def flux_calcul(calcul_id: int, request: Request,
                      credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> StreamingResponse:
    """Flux (Server-Sent Events) de l'étape du calcul : `etat` à chaque changement, `fin` quand il est terminé. Le
    jeton passe dans l'en-tête Authorization, jamais dans l'adresse. La page relit ensuite /calculs/{id}."""
    user_id = await run_in_threadpool(_compte_du_flux, credentials, calcul_id)
    return StreamingResponse(_evenements(request, calcul_id, user_id), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ------------------------------------------------------------------------------------------ tâche 44 : avis
class AvisIn(BaseModel):
    numero: str = Field(pattern=r"^(C\d{1,2}|O\dC\d{1,2})$")
    utile: bool
    motif_code: str | None = Field(default=None, max_length=20)
    precision: str = Field(default="", max_length=service_avis.PRECISION_MAX)


@conseil_router.post("/calculs/{calcul_id}/avis")
def donner_avis(calcul_id: int, donnees: AvisIn, db: Session = Depends(get_db),
                user: User = Depends(compte_pro)) -> dict:
    """Utile / Pas utile (motif dans la liste). Anonyme dans les statistiques et le journal."""
    service_avis.donner(db, user, calcul_id, donnees.numero, donnees.utile, donnees.motif_code, donnees.precision)
    return {"enregistre": True}


@conseil_router.get("/avis/statistiques")
def statistiques_avis(langue: Langue = "fr", db: Session = Depends(get_db), user: User = Depends(compte_pro)) -> dict:
    return service_avis.statistiques(db, user, langue)
