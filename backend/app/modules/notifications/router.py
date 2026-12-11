"""Livraison des notifications : le front interroge cet endpoint toutes les 10 secondes. Chacun lit ses propres
notifications, même un compte sans rôle : celui qui perd son rôle à la bascule doit pouvoir lire pourquoi (OC-10)."""

from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_own_account
from app.core.database import get_db
from app.core.pagination import Page
from app.modules.auth.models import User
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
