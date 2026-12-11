"""Envois différés de l'agent (BF22, D7) : sans doublon, refus motivé, heure réelle gardée.

Chaque action de l'agent (état d'une tâche, compte rendu, alerte au PCO, réponse à un appel) peut porter :
- `action_id` : identifiant unique créé par le téléphone ; un envoi rejoué ne refait rien et reçoit la même réponse ;
- `fait_le` : heure de l'action selon le téléphone (seulement pour une action faite hors ligne) ;
- `envoye_le` : heure de l'envoi selon le téléphone, pour corriger le décalage de son horloge.

L'horloge du téléphone n'est jamais une raison de refuser : l'heure réelle est corrigée de son décalage, puis bornée
entre l'affectation (ou l'appel) et la réception. Seule une action vieille de plus de 48 heures est refusée.

Les services métier appellent `executer` : l'action et la trace de son identifiant sont validées ensemble ; un refus
(intervention close, plan levé…) est gardé avec son motif pour être renvoyé à l'identique.

La trace de chaque envoi est la table `envoi_differe` (modèle EnvoiDiffere et migration 0013 du sprint 4) : identifiant
de l'action, agent, intervention, type, heure réelle et heure de réception, statut (INTEGRE ou REFUSE), motif du refus
et marque des doublons reçus.
"""

import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from typing import TypeVar

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, DomainError
from app.modules.auth.models import User
from app.modules.interventions.models import EnvoiDiffere, StatutSynchronisation, TypeActionHorsLigne

T = TypeVar("T")

ACTION_ID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
# Au-delà, l'action est trop ancienne pour être prise en compte sans vérification humaine.
ANCIENNETE_MAX = timedelta(hours=48)
# Délai entre l'action et son envoi au-delà duquel l'action est dite « faite hors ligne ».
DELAI_DIFFERE = timedelta(minutes=1)
# Type d'action enregistré (énumération du modèle EnvoiDiffere), selon l'objet de l'action.
TYPE_ACTION = {
    "tache": TypeActionHorsLigne.CHANGEMENT_ETAT_TACHE.value,
    "mission": TypeActionHorsLigne.CHANGEMENT_ETAT_TACHE.value,
    "alerte": TypeActionHorsLigne.ALERTE_URGENCE_PCO.value,
    "appel": TypeActionHorsLigne.REPONSE_APPEL_PCO.value,
}
# Heure de l'Algérie (UTC+1, sans heure d'été) pour les motifs lus par l'agent.
HEURE_LOCALE = timezone(timedelta(hours=1))


def _now() -> datetime:
    return datetime.now(UTC)


def utc(value: datetime) -> datetime:
    """SQLite rend des dates sans fuseau : elles sont en UTC."""
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def heure_locale(value: datetime) -> str:
    return utc(value).astimezone(HEURE_LOCALE).strftime("%d/%m à %H:%M")


@dataclass(frozen=True)
class Envoi:
    """Ce que le téléphone joint à chaque action : son identifiant, l'heure de l'action et celle de l'envoi
    (selon son horloge ; tout est facultatif)."""

    action_id: str | None = None
    fait_le: datetime | None = None
    envoye_le: datetime | None = None

    def decalage(self, maintenant: datetime) -> timedelta:
        """Retard de l'horloge du téléphone sur celle du serveur (négatif si elle avance)."""
        return maintenant - utc(self.envoye_le) if self.envoye_le else timedelta(0)

    def attente(self) -> timedelta | None:
        """Temps passé entre l'action et son envoi, mesuré sur le téléphone (indépendant de son décalage)."""
        if self.fait_le is None or self.envoye_le is None:
            return None
        return max(timedelta(0), utc(self.envoye_le) - utc(self.fait_le))


class RefusEnregistre(DomainError):
    """Un envoi déjà refusé : même code et même motif que la première fois."""

    def __init__(self, code: int, motif: str):
        super().__init__(motif)
        self.status_code = code


def heure_corrigee(envoi: Envoi | None) -> datetime:
    """Heure de l'action selon le téléphone, corrigée du décalage de son horloge (sans borne ni refus)."""
    maintenant = _now()
    if envoi is None or envoi.fait_le is None:
        return maintenant
    fait_le = utc(envoi.fait_le)
    if envoi.envoye_le is not None:
        fait_le = min(fait_le, utc(envoi.envoye_le)) + envoi.decalage(maintenant)
    return fait_le


def heure_reelle(envoi: Envoi | None, depuis: datetime | None = None) -> datetime:
    """Heure réelle de l'action, sur l'horloge du serveur.

    Sans heure du téléphone (action envoyée en ligne) : l'heure de réception. Sinon, l'heure du téléphone corrigée
    du décalage de son horloge, puis bornée entre `depuis` (affectation, appel) et maintenant : une horloge fausse ne
    fait jamais refuser une action (une alerte au PCO doit toujours passer). Refus seulement au-delà de 48 heures.
    """
    maintenant = _now()
    if envoi is None or envoi.fait_le is None:
        return maintenant
    fait_le = heure_corrigee(envoi)
    if fait_le < maintenant - ANCIENNETE_MAX:
        raise BusinessRuleError("Refusé : action faite il y a plus de 48 heures. Prévenez votre PCO de vive voix.")
    if depuis is not None:
        fait_le = max(fait_le, utc(depuis))
    return min(fait_le, maintenant)


def details_envoi(envoi: Envoi | None, fait_le: datetime) -> dict:
    """Ce que le journal garde en plus de son heure de réception : l'heure réelle, l'identifiant de l'action, si elle
    a été faite hors ligne, et le décalage de l'horloge du téléphone quand il dépasse une minute."""
    if envoi is None or (envoi.action_id is None and envoi.fait_le is None):
        return {}
    maintenant = _now()
    attente = envoi.attente()
    differe = attente > DELAI_DIFFERE if attente is not None else fait_le < maintenant - DELAI_DIFFERE
    details: dict = {"fait_le": fait_le.isoformat(), "action_id": envoi.action_id, "differe": differe}
    decalage = envoi.decalage(maintenant)
    if abs(decalage) > timedelta(minutes=1):
        details["decalage_horloge_s"] = round(decalage.total_seconds())
    return details


class HorsLigneService:
    def __init__(self, db: Session):
        self.db = db

    def _trace(self, action_id: str) -> EnvoiDiffere | None:
        return self.db.scalar(select(EnvoiDiffere).where(EnvoiDiffere.action_uuid == uuid.UUID(action_id)))

    def executer(
        self,
        agent: User,
        envoi: Envoi | None,
        type_: str,
        objet_id: int,
        faire: Callable[[], T],
        relire: Callable[[], T],
        type_action: str | None = None,
        intervention_id: int | None = None,
    ) -> T:
        """Exécute l'action une seule fois par identifiant ; un envoi rejoué reçoit la même réponse."""
        if envoi is None or envoi.action_id is None:
            return faire()
        if not ACTION_ID.match(envoi.action_id):
            raise BusinessRuleError("Identifiant d'action invalide.")
        deja = self._trace(envoi.action_id)
        if deja is not None:
            return self._rejouer(deja, agent, type_, objet_id, relire)
        trace = {
            "action_uuid": uuid.UUID(envoi.action_id),
            "agent_id": agent.id,
            "intervention_id": intervention_id,
            "type_action": type_action or TYPE_ACTION[type_],
            "date_action_reelle": heure_corrigee(envoi),
        }
        try:
            with atomic(self.db):
                resultat = faire()
                self.db.add(EnvoiDiffere(
                    **trace, payload_json={"objet": type_, "objet_id": objet_id},
                    statut=StatutSynchronisation.INTEGRE.value,
                ))
            return resultat
        except IntegrityError:
            # Le même envoi est arrivé deux fois en même temps : le premier a gagné.
            self.db.rollback()
            deja = self._trace(envoi.action_id)
            if deja is None:
                raise
            return self._rejouer(deja, agent, type_, objet_id, relire)
        except DomainError as refus:
            if refus.status_code == 401:
                raise
            gagnant = self._garder_refus(trace, type_, objet_id, refus)
            if gagnant is not None:
                # Un double arrivé en même temps a déjà été traité (souvent accepté : l'action le rendait
                # « déjà faite ») : on renvoie sa réponse, pas ce refus.
                return self._rejouer(gagnant, agent, type_, objet_id, relire)
            raise

    def _rejouer(self, deja: EnvoiDiffere, agent: User, type_: str, objet_id: int, relire: Callable[[], T]) -> T:
        contenu = deja.payload_json or {}
        if deja.agent_id != agent.id or contenu.get("objet") != type_ or contenu.get("objet_id") != objet_id:
            raise ConflictError("Identifiant d'action déjà utilisé pour une autre action.")
        if not deja.est_doublon:
            with atomic(self.db):
                deja.est_doublon = True
        if deja.statut == StatutSynchronisation.REFUSE.value:
            raise RefusEnregistre(int(contenu.get("code") or 409), deja.motif_refus or "Action refusée.")
        return relire()

    def _garder_refus(self, trace: dict, type_: str, objet_id: int, refus: DomainError) -> EnvoiDiffere | None:
        """Garde le refus ; si un double concurrent a déjà laissé sa trace, la renvoie (c'est elle qui fait foi)."""
        try:
            with atomic(self.db):
                self.db.add(EnvoiDiffere(
                    **trace, payload_json={"objet": type_, "objet_id": objet_id, "code": refus.status_code},
                    statut=StatutSynchronisation.REFUSE.value, motif_refus=refus.message[:255],
                ))
            return None
        except IntegrityError:
            self.db.rollback()
            return self._trace(str(trace["action_uuid"]))
