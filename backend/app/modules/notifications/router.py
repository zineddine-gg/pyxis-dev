"""Livraison des notifications : le front interroge cet endpoint toutes les 10 secondes, sauf quand le flux en temps
réel (`/flux`, suite tâche 7) est ouvert. Chacun lit ses propres notifications, même un compte sans rôle : celui qui
perd son rôle à la bascule doit pouvoir lire pourquoi (OC-10)."""

from datetime import datetime

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, ConfigDict, computed_field
from sqlalchemy.orm import Session

from app.core import database
from app.core.access.dependencies import _bearer, get_own_account
from app.core.database import get_db
from app.core.pagination import Page
from app.core.traduction import traduire_ar
from app.modules.auth.models import User
from app.modules.notifications import flux
from app.modules.notifications.service import NotificationService

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    evenement: str
    message: str
    objet_type: str | None
    objet_id: int | None
    cree_le: datetime
    lu_le: datetime | None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def message_ar(self) -> str | None:
        """Version arabe calculée à la lecture (suite 2, tâche 15) : la base garde le texte français, les anciennes
        notifications sont donc traduites elles aussi, sans migration. None si le texte n'a pas de version arabe."""
        return traduire_ar(self.message)


class CompteurOut(BaseModel):
    non_lues: int


@router.get("", response_model=list[NotificationOut])
def list_notifications(
    non_lues: bool = False,
    page: Page = Depends(),
    db: Session = Depends(get_db),
    user: User = Depends(get_own_account),
) -> list[NotificationOut]:
    return [
        NotificationOut.model_validate(n)
        for n in NotificationService(db).list(user, non_lues, page.limit, page.offset)
    ]


@router.get("/compteur", response_model=CompteurOut)
def counter(db: Session = Depends(get_db), user: User = Depends(get_own_account)) -> CompteurOut:
    return CompteurOut(non_lues=NotificationService(db).count_unread(user))


@router.post("/lues", response_model=CompteurOut)
def mark_all_read(db: Session = Depends(get_db), user: User = Depends(get_own_account)) -> CompteurOut:
    NotificationService(db).mark_all_read(user)
    return CompteurOut(non_lues=0)


@router.post("/{notification_id}/lu", response_model=NotificationOut)
def mark_read(notification_id: int, db: Session = Depends(get_db), user: User = Depends(get_own_account)) -> NotificationOut:
    return NotificationOut.model_validate(NotificationService(db).mark_read(user, notification_id))


def _compte_du_flux(credentials: HTTPAuthorizationCredentials | None) -> tuple[int, int]:
    """Mêmes contrôles que `get_own_account` (401 sans jeton valide ou pour un compte désactivé), avec une session
    fermée tout de suite : le flux dure plusieurs minutes et ne garde pas de connexion à la base."""
    with database.new_session() as db:
        user = get_own_account(credentials, db)
        flux.verifier_place(user.id)
        return user.id, user.version_jeton or 0  # suite 4, tâche 29 : le flux se ferme si la version change


@router.get("/flux", response_class=StreamingResponse)
async def stream(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> StreamingResponse:
    """Suite tâche 7 : flux en temps réel (Server-Sent Events) du compteur des notifications du compte connecté.
    Le jeton passe dans l'en-tête Authorization, jamais dans l'adresse."""
    user_id, version = await run_in_threadpool(_compte_du_flux, credentials)
    return StreamingResponse(
        flux.evenements(request, user_id, version),
        media_type="text/event-stream",
        # Pas de mise en cache ni de tampon des proxys (nginx : X-Accel-Buffering), sinon les événements arrivent groupés.
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
