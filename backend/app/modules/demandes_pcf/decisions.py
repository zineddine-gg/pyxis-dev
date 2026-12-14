"""Suite, tâche 8 : registre des décisions des PCF pendant un plan déclenché.

Aucun texte ne décrit ce registre : tout ce qui suit est un choix de l'application.
- décider : le PCF compétent (`EngagementService.pcf_competents`) d'un module mobilisé (non libéré) sur le plan, plan
  déclenché ; motif prédéfini (`MOTIFS_DECISION_PCF`), précision dictée (obligatoire pour « autre »), un ou plusieurs
  modules concernés, choisis parmi les modules mobilisés (non libérés) sur le plan ; plan levé : 409 ;
- lire : l'autorité du plan (ou d'un niveau supérieur) et son représentant en cours, et les PCF des modules mobilisés
  (ou qui l'ont été) lisent tout le registre ; le PCO d'un module mobilisé lit les décisions qui concernent son module
  ou qui viennent de son PCF ; sinon 403 (404 hors du territoire) ;
- chaque décision est journalisée sur le plan (`DECISION_PCF`, main courante, sans la précision dictée) avec le
  marqueur d'exercice ; les PCF des autres modules concernés sont prévenus ;
- le rapport de levée reprend le registre en entier (motif, précision dictée, modules concernés).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, DomainError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.demandes_pcf.models import MOTIFS_DECISION_PCF, DecisionPcf
from app.modules.journal.fonctions import fonction
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.plans.engagement import EngagementService, mobilisation_active, texte_motif
from app.modules.plans.models import Plan
from app.modules.plans.points_situation import PointSituationService
from app.modules.territoires.repository import TerritoireRepository

DECISIONS_MAX = 300


def _now() -> datetime:
    return datetime.now(UTC)


class DecisionPcfService:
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

    def _module_seul(self, user: User, plan: Plan) -> int | None:
        """None : lit tout le registre ; un numéro de module : ne lit que ce qui concerne ce module (PCO)."""
        if self.points._est_autorite(user, plan) or self._pcf_du_plan(user, plan, actif_seulement=False):
            return None
        try:
            module_id = self.points._lecteur(user, plan)
        except PermissionDeniedError:
            module_id = None
        if module_id is not None and user.module is not None:
            return user.module.numero
        raise PermissionDeniedError("Les décisions des PCF sont réservées à l'autorité du plan et aux PCF et PCO des "
                                    "modules mobilisés.")

    def plan_lisible(self, plan_id: int, user: User) -> tuple[Plan, int | None]:
        plan = self.points._plan_lisible(plan_id, user)
        return plan, self._module_seul(user, plan)

    def peut_lire(self, user: User, plan: Plan) -> bool:
        """Même règle que `plan_lisible`, sans exception : l'écran n'affiche le registre qu'à ceux que le serveur laisse
        lire."""
        try:
            self.plan_lisible(plan.id, user)
        except DomainError:
            return False
        return True

    def peut_decider(self, user: User, plan: Plan) -> bool:
        return plan.actif and self._pcf_du_plan(user, plan, actif_seulement=True)

    @staticmethod
    def concerne(decision: DecisionPcf, numero: int | None) -> bool:
        return numero is None or numero in (decision.modules_concernes or []) or decision.module.numero == numero

    def du_plan(self, plan: Plan) -> list[DecisionPcf]:
        return list(self.db.scalars(
            select(DecisionPcf).where(DecisionPcf.plan_id == plan.id).order_by(DecisionPcf.cree_le, DecisionPcf.id)
        ))

    def lisibles(self, plan: Plan, numero: int | None) -> list[DecisionPcf]:
        return [d for d in self.du_plan(plan) if self.concerne(d, numero)]

    def lire(self, plan_id: int, user: User) -> tuple[Plan, list[DecisionPcf]]:
        plan, numero = self.plan_lisible(plan_id, user)
        return plan, self.lisibles(plan, numero)[-DECISIONS_MAX:]

    def modules_possibles(self, plan: Plan) -> list:
        """Modules qu'une décision peut viser : les modules mobilisés (non libérés) du plan, par numéro."""
        return sorted((mm.module for mm in plan.modules if mm.libere_le is None), key=lambda m: m.numero)

    def decider(self, plan_id: int, user: User, motif_code: str, precision: str, modules: list[int]) -> DecisionPcf:
        plan, _ = self.plan_lisible(plan_id, user)
        if not plan.actif:
            raise ConflictError("Ce plan est levé : le registre des décisions est fermé.")
        if not self._pcf_du_plan(user, plan, actif_seulement=True):
            raise PermissionDeniedError("Seul le PCF d'un module mobilisé sur le plan enregistre une décision.")
        texte = texte_motif(MOTIFS_DECISION_PCF, motif_code, precision)
        possibles = {m.numero: m for m in self.modules_possibles(plan)}
        numeros = sorted(set(modules))
        if not numeros:
            raise BusinessRuleError("Choisissez au moins un module concerné.")
        hors_plan = [n for n in numeros if n not in possibles]
        if hors_plan:
            raise BusinessRuleError(
                "Modules non mobilisés sur ce plan : " + ", ".join(str(n) for n in hors_plan) + "."
            )
        with atomic(self.db):
            decision = DecisionPcf(
                plan_id=plan.id, auteur_id=user.id, module_id=user.module_id, territoire_id=user.territoire_id,
                motif_code=motif_code, precision=(precision or "").strip()[:500], modules_concernes=numeros,
                fonction=fonction(user), exercice=bool(plan.exercice), cree_le=_now(),
            )
            self.db.add(decision)
            self.db.flush()
            module = user.module
            destinataires = {
                u.id: u for n in numeros if n != module.numero
                for u in self.engagement.pcf_competents(plan, possibles[n].id) if u.id != user.id
            }
            # Suite 2, tâche 14 (décision de l'utilisateur) : les PCO des modules concernés (le sien compris) sont aussi
            # prévenus, sur le territoire du plan et ses communes.
            territoires = {plan.territoire_id} | TerritoireRepository(self.db).descendant_ids(plan.territoire)
            for n in numeros:
                for u in self.engagement.users.active({RoleCode.RESPONSABLE_MODULE}, {possibles[n].id}, territoires):
                    if u.actif and u.id != user.id:
                        destinataires[u.id] = u
            if destinataires:
                notifier(
                    self.db, destinataires.values(), Evenement.DECISION_PCF,
                    f"{plan.libelle} — décision du PCF du module {module.numero} ({module.nom}) qui concerne votre "
                    f"module : {texte}",
                    "plan", plan.id, exercice=plan.exercice,
                )
            journaliser(
                self.db, user, "DECISION_PCF", "plan", plan.id, decision=decision.id, module=module.numero,
                motif_code=motif_code, modules=numeros, exercice=plan.exercice or None,
            )
        self.db.refresh(decision)
        return decision

    def section_rapport(self, plan: Plan) -> list[dict]:
        """Registre complet pour le rapport de levée (écran et PDF)."""
        return [
            {
                "date": d.cree_le.isoformat() if d.cree_le else None,
                "module": d.module.numero,
                "module_nom": d.module.nom,
                "fonction": d.fonction or fonction(d.auteur),
                "motif_code": d.motif_code,
                "motif": d.motif,
                "precision": d.precision or "",
                "modules": list(d.modules_concernes or []),
            }
            for d in self.du_plan(plan)
        ]


__all__ = ["DecisionPcfService"]
