"""L4 (EQ02-454, tâche A) : fil de messages entre les PCF d'un plan déclenché.

Décision de l'utilisateur (11/12) : les PCF se parlent entre eux pendant la crise ; le détail est un choix de
l'application :
- écrire : le PCF compétent (`EngagementService.pcf_competents`) d'un module mobilisé (non libéré) sur le plan, plan
  déclenché ; phrase prédéfinie (puces) et précision dictée (obligatoire pour « autre ») ;
- lire : ces PCF et ceux des modules qui l'ont été, l'autorité du plan (ou d'un niveau supérieur) et son représentant
  en cours ; un PCO ne lit pas ce fil (il passe par son PCF) ; sinon 403 (404 hors du territoire) ;
- chaque message est journalisé sur le plan (main courante, sans la précision dictée) avec le marqueur d'exercice ; les
  autres PCF du plan sont prévenus (bip).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import ConflictError, DomainError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.demandes_pcf.models import PHRASES_MESSAGE_PCF, MessagePcf
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.plans.engagement import EngagementService, mobilisation_active, texte_motif
from app.modules.plans.models import Plan
from app.modules.plans.points_situation import PointSituationService

MESSAGES_MAX = 200


def _now() -> datetime:
    return datetime.now(UTC)


class MessagePcfService:
    def __init__(self, db: Session):
        self.db = db
        self.points = PointSituationService(db)
        self.engagement = EngagementService(db)

    def _pcf_du_plan(self, user: User, plan: Plan, actif_seulement: bool) -> bool:
        if user.role_code != RoleCode.DIRECTEUR_MODULE or user.module_id is None:
            return False
        mobilise = (mobilisation_active(plan, user.module_id) is not None if actif_seulement
                    else any(mm.module_id == user.module_id for mm in plan.modules))
        return mobilise and self.engagement.est_pcf_du_module(user, plan, user.module_id)

    def plan_lisible(self, plan_id: int, user: User) -> Plan:
        plan = self.points._plan_lisible(plan_id, user)
        if self.points._est_autorite(user, plan) or self._pcf_du_plan(user, plan, actif_seulement=False):
            return plan
        raise PermissionDeniedError("Les messages entre PCF sont réservés aux PCF des modules mobilisés et à l'autorité "
                                    "du plan.")

    def peut_lire(self, user: User, plan: Plan) -> bool:
        """Même règle que `plan_lisible`, sans exception : l'écran n'affiche le fil qu'à ceux que le serveur laisse lire."""
        try:
            self.plan_lisible(plan.id, user)
        except DomainError:
            return False
        return True

    def peut_ecrire(self, user: User, plan: Plan) -> bool:
        return plan.actif and self._pcf_du_plan(user, plan, actif_seulement=True)

    def lire(self, plan_id: int, user: User) -> tuple[Plan, list[MessagePcf]]:
        plan = self.plan_lisible(plan_id, user)
        rows = list(self.db.scalars(
            select(MessagePcf).where(MessagePcf.plan_id == plan.id).order_by(MessagePcf.id.desc()).limit(MESSAGES_MAX)
        ))
        return plan, list(reversed(rows))

    def destinataires(self, plan: Plan, sauf: User) -> list[User]:
        """PCF compétents des modules mobilisés (non libérés), sans l'auteur."""
        out: dict[int, User] = {}
        for mm in plan.modules:
            if mm.libere_le is None:
                for u in self.engagement.pcf_competents(plan, mm.module_id):
                    if u.id != sauf.id:
                        out[u.id] = u
        return list(out.values())

    def envoyer(self, plan_id: int, user: User, phrase_code: str, precision: str = "") -> MessagePcf:
        plan = self.plan_lisible(plan_id, user)
        if not plan.actif:
            raise ConflictError("Ce plan est levé : le fil des PCF est fermé.")
        if not self._pcf_du_plan(user, plan, actif_seulement=True):
            raise PermissionDeniedError("Seul le PCF d'un module mobilisé sur le plan écrit aux autres PCF.")
        texte = texte_motif(PHRASES_MESSAGE_PCF, phrase_code, precision)
        with atomic(self.db):
            message = MessagePcf(
                plan_id=plan.id, auteur_id=user.id, module_id=user.module_id, territoire_id=user.territoire_id,
                phrase_code=phrase_code, precision=(precision or "").strip()[:500], exercice=bool(plan.exercice),
                cree_le=_now(),
            )
            self.db.add(message)
            self.db.flush()
            module = user.module
            notifier(
                self.db, self.destinataires(plan, user), Evenement.MESSAGE_PCF,
                f"{plan.libelle} — message du PCF du module {module.numero} ({module.nom}) : {texte}",
                "plan", plan.id, exercice=plan.exercice,
            )
            journaliser(
                self.db, user, "MESSAGE_PCF", "plan", plan.id, message=message.id, module=module.numero,
                phrase_code=phrase_code, exercice=plan.exercice or None,
            )
        self.db.refresh(message)
        return message


__all__ = ["MessagePcfService"]
