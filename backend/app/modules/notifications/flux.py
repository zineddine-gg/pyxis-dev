"""Suite, tâche 7 : notifications en temps réel par Server-Sent Events (`GET /api/notifications/flux`).

Suite 2, tâche 14 (décision de l'utilisateur du 14/12) : le même flux annonce aussi (événement `suivi`, un numéro
seulement) qu'une position du suivi en direct est arrivée sur un plan déclenché de ses territoires ; la carte du suivi
se recharge alors par sa route, l'interrogation toutes les 15 secondes restant le secours quand le flux est coupé.

Suite 5, tâche 34 : quand l'analyse des photos est activée, le même flux annonce aussi (événement `analyse_photo`, un
numéro seulement) qu'une analyse d'un signalement de ses territoires a changé d'état ; la fiche du signalement relit
alors l'analyse par sa route, avec ses droits.

Le flux prévient le navigateur dès qu'une notification arrive ; le front relit alors le compteur et la liste par les
routes existantes. L'interrogation toutes les 10 secondes reste en place : elle reprend dès que le flux est coupé.

Droits (les mêmes que pour lire ses notifications) : le compte connecté, quel que soit son rôle (`get_own_account`) ;
le flux ne parle que des notifications de ce compte.

Choix de l'application (aucun texte ne règle ce point) :
- le flux ne transporte que le nombre de notifications non lues et le numéro de la dernière, jamais leur texte : le
  texte reste lu par `GET /api/notifications`, avec ses droits ;
- le serveur relit la base toutes les `INTERVALLE_S` secondes avec une session courte, une seule fois par processus
  pour tous les flux ouverts (suite 4, tâche 30 : `LecteurCommun`) : une notification créée par
  n'importe quel processus (API, worker Celery) est vue, sans service de messages en plus ;
- le flux se ferme après `DUREE_MAX_S` secondes et le navigateur le rouvre : le jeton est alors vérifié de nouveau ;
  il se ferme aussi dès que le compte est désactivé, ou que la version de ses jetons change (suite 4, tâche 29) ;
- une ligne de maintien est envoyée toutes les `MAINTIEN_S` secondes pour que les proxys ne coupent pas le flux ;
- au plus `MAX_FLUX_PAR_COMPTE` flux ouverts en même temps par compte et par processus (409 au-delà).
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
import weakref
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

logger = logging.getLogger(__name__)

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


def etats_des_comptes(user_ids, db=None) -> dict[int, tuple[int, int] | None]:
    """(non lues, numéro de la dernière notification) de chaque compte, ou None pour un compte qui n'existe plus ou
    est désactivé. Suite 4, tâche 30 : une seule lecture pour tous les comptes dont un flux est ouvert dans ce
    processus. Session courte quand aucune n'est donnée : aucune connexion n'est gardée pendant la vie du flux."""
    if db is None:
        with database.new_session() as session:
            return etats_des_comptes(user_ids, session)
    ids = set(user_ids)
    if not ids:
        return {}
    actifs = set(db.scalars(select(User.id).where(User.id.in_(ids), User.actif.is_(True))))
    etats: dict[int, tuple[int, int] | None] = {i: None for i in ids}
    for i in actifs:
        etats[i] = (0, 0)
    if actifs:
        lignes = db.execute(
            select(
                Notification.destinataire_id,
                func.count(Notification.id).filter(Notification.lu_le.is_(None)),
                func.max(Notification.id),
            )
            .where(Notification.destinataire_id.in_(actifs))
            .group_by(Notification.destinataire_id)
        ).all()
        for destinataire, non_lues, dernier in lignes:
            etats[destinataire] = (non_lues or 0, dernier or 0)
    return etats


def versions_des_comptes(user_ids, db=None) -> dict[int, int]:
    """Suite 4, tâche 29 : version des jetons de chaque compte (mot de passe changé ou réinitialisé, compte banni).
    Lue dans le même tour que les états (suite 4, tâche 31). Un compte qui n'existe plus n'a pas de version."""
    if db is None:
        with database.new_session() as session:
            return versions_des_comptes(user_ids, session)
    ids = set(user_ids)
    if not ids:
        return {}
    return {i: v or 0 for i, v in db.execute(select(User.id, User.version_jeton).where(User.id.in_(ids))).all()}


def etat_du_compte(user_id: int, version: int | None = None) -> tuple[int, int] | None:
    """État d'un seul compte (même calcul que `etats_des_comptes`). Suite 4, tâche 29 : None aussi quand la version
    des jetons a changé depuis l'ouverture du flux."""
    with database.new_session() as db:
        etat = etats_des_comptes([user_id], db)[user_id]
        if etat is not None and version is not None and versions_des_comptes([user_id], db).get(user_id, 0) != version:
            return None
        return etat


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


def dernier_suivi(territoire_ids: set[int], db=None) -> int:
    """Numéro de la dernière position reçue sur un plan déclenché de ces territoires (jamais la position elle-même :
    la carte relit les positions par sa route, avec ses droits)."""
    from app.modules.plans.models import Plan
    from app.modules.suivi_gps.models import PositionSuivi

    if db is None:
        with database.new_session() as session:
            return dernier_suivi(territoire_ids, session)
    return db.scalar(
        select(func.max(PositionSuivi.id)).join(Plan, Plan.id == PositionSuivi.plan_id)
        .where(Plan.territoire_id.in_(territoire_ids), Plan.etat == "declenche")
    ) or 0


def derniere_analyse(territoire_ids: set[int], db=None) -> int:
    """Suite 5, tâche 34 : numéro du dernier changement d'une analyse de photo d'un signalement de ces territoires
    (millisecondes de sa date de mise à jour ; jamais l'analyse elle-même). 0 quand l'analyse est désactivée."""
    from app.core.config import get_settings
    from app.modules.analyse_photo.models import AnalysePhoto
    from app.modules.signalements.models import Signalement

    if not get_settings().analyse_photo_active:
        return 0
    if db is None:
        with database.new_session() as session:
            return derniere_analyse(territoire_ids, session)
    derniere = db.scalar(
        select(func.max(AnalysePhoto.maj_le))
        .join(Signalement, Signalement.id == AnalysePhoto.signalement_id)
        .where(Signalement.commune_id.in_(territoire_ids))
    )
    return int(derniere.timestamp() * 1000) if derniere is not None else 0


def _evenement(nom: str, donnees: dict) -> str:
    return f"event: {nom}\ndata: {json.dumps(donnees)}\n\n"


def lire_tour(
    user_ids, suivis
) -> tuple[dict[int, tuple[int, int] | None], dict[frozenset[int], int], dict[int, int], dict[frozenset[int], int]]:
    """Un tour de lecture : l'état de chaque compte, la dernière position de chaque groupe de territoires et la
    version des jetons de chaque compte (suite 4, tâche 29), dans une seule session courte."""
    with database.new_session() as db:
        etats = etats_des_comptes(user_ids, db)
        positions = {cle: dernier_suivi(set(cle), db) for cle in suivis}
        versions = versions_des_comptes(user_ids, db)
        # Suite 5, tâche 34 : dernier changement d'une analyse de photo, par groupe de territoires.
        analyses = {cle: derniere_analyse(set(cle), db) for cle in suivis}
    return etats, positions, versions, analyses


class LecteurCommun:
    """Suite 4, tâche 30 (TESTS_DE_CHARGE.md, § 7, point 3) : une seule lecture de la base toutes les `INTERVALLE_S`
    secondes pour tous les flux ouverts du processus, au lieu d'une par flux. Chaque flux s'abonne, attend la fin du
    tour suivant et lit le résultat qui le concerne. La tâche de lecture s'arrête quand plus aucun flux n'est abonné.
    Choix de l'application ; le contenu et le rythme des événements ne changent pas."""

    def __init__(self) -> None:
        self.comptes: dict[int, int] = {}
        self.suivis: dict[frozenset[int], int] = {}
        self.etats: dict[int, tuple[int, int] | None] = {}
        self.positions: dict[frozenset[int], int] = {}
        self.versions: dict[int, int] = {}
        self.analyses: dict[frozenset[int], int] = {}
        self.lectures = 0
        self._signal = asyncio.Event()
        self._tache: asyncio.Task | None = None

    def abonner(self, user_id: int, suivi: frozenset[int] | None) -> None:
        self.comptes[user_id] = self.comptes.get(user_id, 0) + 1
        if suivi:
            self.suivis[suivi] = self.suivis.get(suivi, 0) + 1
        if self._tache is None or self._tache.done():
            self._tache = asyncio.get_running_loop().create_task(self._boucle())

    def desabonner(self, user_id: int, suivi: frozenset[int] | None) -> None:
        for table, cle in ((self.comptes, user_id), (self.suivis, suivi)):
            if cle is None or cle not in table:
                continue
            table[cle] -= 1
            if table[cle] <= 0:
                del table[cle]

    async def attendre_tour(self) -> None:
        """Rend la main à la fin du prochain tour de lecture."""
        await self._signal.wait()

    async def _boucle(self) -> None:
        while self.comptes:
            await asyncio.sleep(INTERVALLE_S)
            if not self.comptes:
                break
            try:
                etats, positions, versions, analyses = await anyio.to_thread.run_sync(
                    lire_tour, list(self.comptes), list(self.suivis)
                )
                self.etats, self.positions, self.versions, self.analyses = etats, positions, versions, analyses
                self.lectures += 1
            except Exception:  # base indisponible un instant : les flux gardent le dernier état et réessaient
                logger.exception("Lecture commune des flux temps réel impossible")
            signal, self._signal = self._signal, asyncio.Event()
            signal.set()


_lecteurs: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()


def lecteur() -> LecteurCommun:
    """Le lecteur commun de la boucle d'événements en cours (une par processus avec uvicorn)."""
    boucle = asyncio.get_running_loop()
    if boucle not in _lecteurs:
        _lecteurs[boucle] = LecteurCommun()
    return _lecteurs[boucle]


async def evenements(request: Request, user_id: int, version: int | None = None) -> AsyncIterator[str]:
    """Le flux d'un compte : un événement `notifications` à l'ouverture puis à chaque changement, `fin` quand le
    compte n'est plus actif ou que la place manque."""
    if not _prendre(user_id):
        yield _evenement("fin", {"raison": "trop_de_flux"})
        return
    commun = lecteur()
    suivi: frozenset[int] | None = None
    abonne = False
    try:
        yield f"retry: {REOUVERTURE_MS}\n\n"
        debut = dernier_envoi = time.monotonic()
        precedent: tuple[int, int] | None = None
        territoires = await anyio.to_thread.run_sync(territoires_du_suivi, user_id)
        suivi = frozenset(territoires) if territoires else None
        suivi_precedent: int | None = None
        analyse_precedente: int | None = None
        # À l'ouverture : une lecture pour ce flux seul (le premier événement part tout de suite), puis les tours communs.
        etats, positions, versions, analyses = await anyio.to_thread.run_sync(
            lire_tour, [user_id], [suivi] if suivi else []
        )
        commun.abonner(user_id, suivi)
        abonne = True
        while True:
            maintenant = time.monotonic()
            if user_id in etats:
                etat = etats[user_id]
                # Suite 4, tâche 29 : la version des jetons a changé depuis l'ouverture (mot de passe, bannissement).
                if etat is None or (version is not None and versions.get(user_id, version) != version):
                    yield _evenement("fin", {"raison": "compte_inactif"})
                    return
                if etat != precedent:
                    precedent = etat
                    dernier_envoi = maintenant
                    yield _evenement("notifications", {"non_lues": etat[0], "dernier_id": etat[1]})
            if suivi and suivi in positions:
                position = positions[suivi]
                if position != suivi_precedent:
                    # Pas d'événement à l'ouverture : la carte vient d'être chargée par sa route.
                    if suivi_precedent is not None:
                        dernier_envoi = maintenant
                        yield _evenement("suivi", {"dernier_id": position})
                    suivi_precedent = position
            if suivi and suivi in analyses:
                analyse = analyses[suivi]
                if analyse != analyse_precedente:
                    # Pas d'événement à l'ouverture : la fiche vient de lire l'analyse par sa route.
                    if analyse_precedente is not None:
                        dernier_envoi = maintenant
                        yield _evenement("analyse_photo", {"version": analyse})
                    analyse_precedente = analyse
            if dernier_envoi != maintenant and maintenant - dernier_envoi >= MAINTIEN_S:
                dernier_envoi = maintenant
                yield ": maintien\n\n"
            if maintenant - debut >= DUREE_MAX_S or await request.is_disconnected():
                return
            await commun.attendre_tour()
            etats, positions, versions, analyses = commun.etats, commun.positions, commun.versions, commun.analyses
    finally:
        if abonne:
            commun.desabonner(user_id, suivi)
        _rendre(user_id)
