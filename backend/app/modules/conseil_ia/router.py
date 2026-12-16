"""Suite 6, partie B : routes du conseiller. Rien ne déclenche d'action sur le plan : on lit, on classe, on note le
traitement d'une anomalie par l'humain."""
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_current_user
from app.core.database import get_db
from app.modules.auth.models import User
from app.modules.conseil_ia import anomalies as service_anomalies
from app.modules.conseil_ia import dossier as dossier_situation
from app.modules.conseil_ia.client import ConseilIndisponible
from app.modules.conseil_ia.models import MOTIFS_FAUSSE_ALERTE, REPORTS_MINUTES

conseil_router = APIRouter(prefix="/api/conseil", tags=["Conseiller IA"])
Langue = Literal["fr", "ar"]


@conseil_router.get("/plans/{plan_id}/dossier")
def lire_dossier(plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    """Le dossier de situation du plan, avec les droits du compte (403/404 comme les écrans du plan)."""
    return dossier_situation.construire(db, user, plan_id).en_dict()


@conseil_router.get("/plans/{plan_id}/anomalies")
def lire_anomalies(plan_id: int, langue: Langue = "fr", db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)) -> dict:
    """Anomalies constatées par les règles (tout de suite) et lecture de l'IA si elle a déjà eu lieu."""
    plan, lignes = service_anomalies.lister(db, user, plan_id)
    return {"plan": plan.id, "exercice": plan.exercice,
            "anomalies": [service_anomalies.en_dict(a, langue) for a in lignes]}


@conseil_router.get("/anomalies/choix")
def choix_traitement(user: User = Depends(get_current_user)) -> dict:
    return {"motifs_fausse_alerte": [{"code": c, "fr": fr, "ar": ar} for c, (fr, ar) in MOTIFS_FAUSSE_ALERTE.items()],
            "reports_minutes": list(REPORTS_MINUTES)}


class TraitementIn(BaseModel):
    etat: Literal["vue", "corrigee", "fausse_alerte", "reportee"]
    motif_code: str | None = None
    precision: str = Field(default="", max_length=500)
    reporter_minutes: int | None = None


@conseil_router.post("/anomalies/{anomalie_id}/traiter")
def traiter_anomalie(anomalie_id: int, donnees: TraitementIn, langue: Langue = "fr", db: Session = Depends(get_db),
                     user: User = Depends(get_current_user)) -> dict:
    a = service_anomalies.traiter(db, user, anomalie_id, donnees.etat, donnees.motif_code, donnees.precision,
                                  donnees.reporter_minutes)
    return service_anomalies.en_dict(a, langue)


@conseil_router.post("/plans/{plan_id}/anomalies/classer")
def classer_anomalies(plan_id: int, langue: Langue = "fr", db: Session = Depends(get_db),
                      user: User = Depends(get_current_user)) -> dict:
    """Deuxième temps : l'IA classe et explique. Service éteint ou trop lent : réponse simple, les règles restent."""
    try:
        return {"disponible": True, **service_anomalies.classer(db, user, plan_id, langue)}
    except ConseilIndisponible as exc:
        return {"disponible": False, "raison": exc.code}


# ------------------------------------------------------------------------------------------ tâche 42 : conseils
from app.modules.conseil_ia import conseiller  # noqa: E402

CasPlan = Literal["evacuation", "premiere_heure", "oublis", "et_si", "point_situation", "apres_levee"]


class DemandeConseilIn(BaseModel):
    cas: CasPlan
    langue: Langue = "fr"
    hypothese_code: str | None = Field(default=None, max_length=30)
    precision: str = Field(default="", max_length=conseiller.PRECISION_MAX)


class DemandeSimpleIn(BaseModel):
    langue: Langue = "fr"


@conseil_router.get("/choix")
def choix_conseils(langue: Langue = "fr", user: User = Depends(get_current_user)) -> dict:
    return conseiller.choix(langue)


@conseil_router.post("/plans/{plan_id}/conseils", status_code=201)
def demander_conseils(plan_id: int, donnees: DemandeConseilIn, db: Session = Depends(get_db),
                      user: User = Depends(get_current_user)) -> dict:
    calcul = conseiller.demander(db, user, donnees.cas, plan_id=plan_id, langue=donnees.langue,
                                 hypothese_code=donnees.hypothese_code, precision=donnees.precision)
    return conseiller.en_dict(calcul, user)


@conseil_router.post("/plans-orsec/{plan_orsec_id}/conseils", status_code=201)
def conseils_plan_orsec(plan_orsec_id: int, donnees: DemandeSimpleIn, db: Session = Depends(get_db),
                        user: User = Depends(get_current_user)) -> dict:
    calcul = conseiller.demander(db, user, "plan_orsec", plan_orsec_id=plan_orsec_id, langue=donnees.langue)
    return conseiller.en_dict(calcul, user)


@conseil_router.post("/plans/{plan_id}/apres-exercice", status_code=201)
def relire_exercice(plan_id: int, donnees: DemandeSimpleIn, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)) -> dict:
    """Route à part : juge le contenu d'un exercice terminé (pas /scenarios/evaluer-simulation, qui reste tel quel)."""
    calcul = conseiller.demander(db, user, "apres_exercice", plan_id=plan_id, langue=donnees.langue)
    return conseiller.en_dict(calcul, user)


@conseil_router.get("/calculs/{calcul_id}")
def lire_calcul(calcul_id: int, langue: Langue | None = None, db: Session = Depends(get_db),
                user: User = Depends(get_current_user)) -> dict:
    return conseiller.en_dict(conseiller.lire(db, user, calcul_id), user, langue)
