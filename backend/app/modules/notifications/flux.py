"""Suite, tâche 7 : notifications en temps réel par Server-Sent Events (`GET /api/notifications/flux`).

Suite 2, tâche 14 (décision de l'utilisateur du 14/12) : le même flux annonce aussi (événement `suivi`, un numéro
seulement) qu'une position du suivi en direct est arrivée sur un plan déclenché de ses territoires ; la carte du suivi
se recharge alors par sa route, l'interrogation toutes les 15 secondes restant le secours quand le flux est coupé.

Le flux prévient le navigateur dès qu'une notification arrive ; le front relit alors le compteur et la liste par les
routes existantes. L'interrogation toutes les 10 secondes reste en place : elle reprend dès que le flux est coupé.

Droits (les mêmes que pour lire ses notifications) : le compte connecté, quel que soit son rôle (`get_own_account`) ;
le flux ne parle que des notifications de ce compte.

Choix de l'application (aucun texte ne règle ce point) :
- le flux ne transporte que le nombre de notifications non lues et le numéro de la dernière, jamais leur texte : le
  texte reste lu par `GET /api/notifications`, avec ses droits ;
- le serveur relit la base toutes les `INTERVALLE_S` secondes avec une session courte : une notification créée par
  n'importe quel processus (API, worker Celery) est vue, sans service de messages en plus ;
- le flux se ferme après `DUREE_MAX_S` secondes et le navigateur le rouvre : le jeton est alors vérifié de nouveau ;
  il se ferme aussi dès que le compte est désactivé ;
- une ligne de maintien est envoyée toutes les `MAINTIEN_S` secondes pour que les proxys ne coupent pas le flux ;
- au plus `MAX_FLUX_PAR_COMPTE` flux ouverts en même temps par compte et par processus (409 au-delà).
"""

from __future__ import annotations

import asyncio
import json
import threading
import time
from collections.abc import AsyncIterator

import anyio
from fastapi import Request
from sqlalchemy import func, select

from app.core import database
from app.core.exceptions import ConflictError
from app.modules.auth.models import User
from app.modules.notifications.models import Notification

INTERVALLE_S = 2.0
MAINTIEN_S = 15.0
DUREE_MAX_S = 300.0
MAX_FLUX_PAR_COMPTE = 5
# Délai que le navigateur attend avant de rouvrir un flux fermé (champ `retry` du protocole SSE).
REOUVERTURE_MS = 5000

_ouverts: dict[int, int] = {}
_verrou = threading.Lock()


def flux_ouverts(user_id: int) -> int:
    with _verrou:
        return _ouverts.get(user_id, 0)


def _prendre(user_id: int) -> bool:
    with _verrou:
        if _ouverts.get(user_id, 0) >= MAX_FLUX_PAR_COMPTE:
            return False
        _ouverts[user_id] = _ouverts.get(user_id, 0) + 1
        return True


def _rendre(user_id: int) -> None:
    with _verrou:
        reste = _ouverts.get(user_id, 0) - 1
        if reste > 0:
            _ouverts[user_id] = reste
        else:
            _ouverts.pop(user_id, None)


def verifier_place(user_id: int) -> None:
    """Refus avant d'ouvrir la réponse (409), pour que le navigateur n'insiste pas en boucle."""
    if flux_ouverts(user_id) >= MAX_FLUX_PAR_COMPTE:
        raise ConflictError("Trop de connexions en temps réel ouvertes pour ce compte : fermez un onglet.")


def etat_du_compte(user_id: int, version: int | None = None) -> tuple[int, int] | None:
    """(non lues, numéro de la dernière notification) du compte, ou None si le compte n'existe plus ou est désactivé.
    Suite 4, tâche 29 : None aussi quand la version des jetons a changé depuis l'ouverture du flux (mot de passe changé
    ou réinitialisé, compte banni). Session courte : aucune connexion à la base n'est gardée pendant la vie du flux."""
    with database.new_session() as db:
        compte = db.execute(select(User.actif, User.version_jeton).where(User.id == user_id)).first()
        if compte is None or not compte.actif:
            return None
        if version is not None and (compte.version_jeton or 0) != version:
            return None
        non_lues = db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.destinataire_id == user_id, Notification.lu_le.is_(None))
        ) or 0
        dernier = db.scalar(select(func.max(Notification.id)).where(Notification.destinataire_id == user_id)) or 0
        return non_lues, dernier


def territoires_du_suivi(user_id: int) -> set[int] | None:
    """Suite 2, tâche 14 (décision de l'utilisateur du 14/12 : la carte du suivi utilise ce flux) : territoires dont
    les plans peuvent montrer une carte du suivi à ce compte (les siens, ceux qu'il couvre et les niveaux supérieurs).
    None pour un citoyen ou un agent, qui ne lisent pas la carte. Calculé une fois à l'ouverture du flux."""
    from app.core.access.permissions import RoleCode
    from app.modules.territoires.scope import territoires_concernes

    with database.new_session() as db:
        user = db.get(User, user_id)
        if user is None or user.role_code in (RoleCode.CITOYEN, RoleCode.AGENT_MODULE):
            return None
        return territoires_concernes(db, user) or None


def dernier_suivi(territoire_ids: set[int]) -> int:
    """Numéro de la dernière position reçue sur un plan déclenché de ces territoires (jamais la position elle-même :
    la carte relit les positions par sa route, avec ses droits)."""
    from app.modules.plans.models import Plan
    from app.modules.suivi_gps.models import PositionSuivi

    with database.new_session() as db:
        return db.scalar(
            select(func.max(PositionSuivi.id)).join(Plan, Plan.id == PositionSuivi.plan_id)
            .where(Plan.territoire_id.in_(territoire_ids), Plan.etat == "declenche")
        ) or 0


def _evenement(nom: str, donnees: dict) -> str:
    return f"event: {nom}\ndata: {json.dumps(donnees)}\n\n"


async def evenements(request: Request, user_id: int, version: int | None = None) -> AsyncIterator[str]:
    """Le flux d'un compte : un événement `notifications` à l'ouverture puis à chaque changement, `fin` quand le
    compte n'est plus actif ou que la place manque."""
    if not _prendre(user_id):
        yield _evenement("fin", {"raison": "trop_de_flux"})
        return
    try:
        yield f"retry: {REOUVERTURE_MS}\n\n"
        debut = dernier_envoi = time.monotonic()
        precedent: tuple[int, int] | None = None
        suivi = await anyio.to_thread.run_sync(territoires_du_suivi, user_id)
        suivi_precedent: int | None = None
        while True:
            etat = await anyio.to_thread.run_sync(etat_du_compte, user_id, version)
            maintenant = time.monotonic()
            if etat is None:
                yield _evenement("fin", {"raison": "compte_inactif"})
                return
            if etat != precedent:
                precedent = etat
                dernier_envoi = maintenant
                yield _evenement("notifications", {"non_lues": etat[0], "dernier_id": etat[1]})
            if suivi:
                position = await anyio.to_thread.run_sync(dernier_suivi, suivi)
                if position != suivi_precedent:
                    # Pas d'événement à l'ouverture : la carte vient d'être chargée par sa route.
                    if suivi_precedent is not None:
                        dernier_envoi = maintenant
                        yield _evenement("suivi", {"dernier_id": position})
                    suivi_precedent = position
            if dernier_envoi != maintenant and maintenant - dernier_envoi >= MAINTIEN_S:
                dernier_envoi = maintenant
                yield ": maintien\n\n"
            if maintenant - debut >= DUREE_MAX_S or await request.is_disconnected():
                return
            await asyncio.sleep(INTERVALLE_S)
    finally:
        _rendre(user_id)
