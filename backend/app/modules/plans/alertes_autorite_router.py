"""L3 (11/12, Jira EQ02-452) : routes de la mise en alerte d'un territoire par son autorité (sans plan).

Les droits (autorité du territoire ou son représentant en cours, territoire du lecteur) sont vérifiés par le service.
"""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.access.dependencies import require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.core.piece_jointe import piece_jointe
from app.modules.auth.models import User
from app.modules.plans.alerte_autorite import AlerteAutoriteService, alerte_pdf
from app.modules.plans.schemas import (
    AlerteAutoriteIn, AlerteAutoriteOut, LeveeAlerteIn, OptionsAlerteOut, TypeAlerteOptionOut,
)
from app.modules.territoires.schemas import TerritoireRef

alertes_autorite_router = APIRouter(prefix="/api/alertes-autorite", tags=["Plans ORSEC"])

_lecture = require_permission(Perm.PLAN_LIRE)
_autorite = require_permission(Perm.PLAN_DECLENCHER)


def _out(service: AlerteAutoriteService, user: User, alerte) -> AlerteAutoriteOut:
    return AlerteAutoriteOut.of(alerte, service.peut_lever(user, alerte))


@alertes_autorite_router.get("", response_model=list[AlerteAutoriteOut])
def list_authority_alerts(db: Session = Depends(get_db), user: User = Depends(_lecture)):
    """Alertes en cours sur le territoire du compte (et les territoires qu'il contient ou qui le contiennent)."""
    service = AlerteAutoriteService(db)
    return [_out(service, user, a) for a in service.lister(user)]


@alertes_autorite_router.get("/options", response_model=OptionsAlerteOut)
def authority_alert_options(db: Session = Depends(get_db), user: User = Depends(_autorite)):
    """Formulaire « Mettre en alerte » : territoire de l'autorité, types C1 à C10, motifs prédéfinis."""
    options = AlerteAutoriteService(db).options(user)
    return OptionsAlerteOut(
        territoire=TerritoireRef.of(options["territoire"]),
        types=[TypeAlerteOptionOut(**t) for t in options["types"]],
        motifs=options["motifs"], motifs_levee=options["motifs_levee"],
    )


@alertes_autorite_router.post("", response_model=AlerteAutoriteOut, status_code=status.HTTP_201_CREATED)
def raise_authority_alert(data: AlerteAutoriteIn, db: Session = Depends(get_db), user: User = Depends(_autorite)):
    """Le wali ou le P/APC (ou son représentant) met son territoire en alerte, sans déclencher le plan."""
    service = AlerteAutoriteService(db)
    return _out(service, user, service.mettre(user, data.type_code, data.motif_code, data.precision, data.exercice))


@alertes_autorite_router.get("/{alerte_id}", response_model=AlerteAutoriteOut)
def get_authority_alert(alerte_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)):
    service = AlerteAutoriteService(db)
    return _out(service, user, service.get_for(alerte_id, user))


@alertes_autorite_router.post("/{alerte_id}/lever", response_model=AlerteAutoriteOut)
def lift_authority_alert(
    alerte_id: int, data: LeveeAlerteIn, db: Session = Depends(get_db), user: User = Depends(_autorite)
):
    service = AlerteAutoriteService(db)
    return _out(service, user, service.lever(alerte_id, user, data.motif_code, data.precision))


@alertes_autorite_router.get("/{alerte_id}/pdf")
def authority_alert_pdf(alerte_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> Response:
    """Document de la mise en alerte (à transmettre au ministre par le wali quand il n'a pas de compte)."""
    alerte = AlerteAutoriteService(db).get_for(alerte_id, user)
    return Response(
        content=alerte_pdf(alerte), media_type="application/pdf",
        headers=piece_jointe(f"{alerte.reference}.pdf"),
    )
