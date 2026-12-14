"""L1 (11/12) : quels signalements (et donc quelles interventions) appartiennent à un plan, quand plusieurs plans de
types différents sont en cours en même temps sur des territoires qui se recoupent (inondation et feu de forêt).

Avant, un seul plan était actif par territoire : un plan reprenait tous les signalements et interventions de son
territoire pendant sa durée. C'est toujours le cas quand aucun autre plan d'un autre type ne le recoupe (même
territoire, territoire qui le contient ou qu'il contient, périodes qui se chevauchent).

Sinon, pour ne jamais mélanger les données de deux plans (choix de l'application) :
- un signalement va au plan de son type de catastrophe ;
- un signalement sans type, ou d'un type qu'aucun de ces plans ne couvre, va au plus ancien d'entre eux (un seul plan,
  jamais deux).

Un exercice et un plan réel ne sont jamais concurrents (correction de la relecture L1) : un exercice ne prend jamais un
signalement réel à un plan réel, même s'il a été déclenché avant lui. Les plans réels se partagent les signalements
entre eux, les exercices entre eux.

Suite 1 (scénario complet) : un exercice pendant une crise réelle qui le recoupe (même territoire, territoire qui le
contient ou qu'il contient, périodes qui se chevauchent, tout type) ne reprend aucun signalement ni aucune
intervention : ce sont ceux de la crise réelle. Sans quoi son rapport de levée, sa main courante et son tableau de
situation mêlaient les données réelles à la simulation (choix de l'application).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import ColumnElement, false, or_, select
from sqlalchemy.orm import Session

from app.modules.plans.models import Plan
from app.modules.signalements.models import Signalement
from app.modules.territoires.repository import TerritoireRepository


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _plans_qui_recoupent(db: Session, plan: Plan, *, reels: bool, autre_type: bool) -> list[Plan]:
    """Autres plans réels (`reels`) ou d'exercice, d'un autre type si `autre_type`, dont le territoire recoupe celui du
    plan et dont la période recoupe la sienne."""
    territoires = TerritoireRepository(db)
    ids = {plan.territoire_id} | {a.id for a in territoires.ancestors(plan.territoire)}
    ids |= territoires.descendant_ids(plan.territoire)
    fin = plan.leve_le
    stmt = select(Plan).where(
        Plan.id != plan.id,
        Plan.territoire_id.in_(ids),
        or_(Plan.exercice.is_(False), Plan.exercice.is_(None)) if reels else Plan.exercice.is_(True),
    )
    if autre_type:
        stmt = stmt.where(Plan.type_code != plan.type_code)
    if fin is not None:
        stmt = stmt.where(Plan.declenche_le <= fin)
    stmt = stmt.where(or_(Plan.leve_le.is_(None), Plan.leve_le >= plan.declenche_le))
    return list(db.scalars(stmt))


def plans_concurrents(db: Session, plan: Plan) -> list[Plan]:
    """Autres plans, d'un autre type, de même nature (réels entre eux, exercices entre eux), dont le territoire recoupe
    celui du plan et dont la période recoupe la sienne."""
    return _plans_qui_recoupent(db, plan, reels=not plan.exercice, autre_type=True)


def crises_reelles_pendant(db: Session, plan: Plan) -> list[Plan]:
    """Pour un exercice : les plans réels (tout type) dont le territoire et la période recoupent les siens."""
    if not plan.exercice:
        return []
    return _plans_qui_recoupent(db, plan, reels=True, autre_type=False)


def condition_signalements(db: Session, plan: Plan) -> ColumnElement[bool] | None:
    """Condition sur Signalement pour ne garder que ceux du plan ; None : aucun plan concurrent, tout le territoire."""
    if crises_reelles_pendant(db, plan):
        # Suite 1 : les signalements d'une crise réelle en cours ne vont jamais à un exercice.
        return false()
    concurrents = plans_concurrents(db, plan)
    if not concurrents:
        return None
    cle = (_aware(plan.declenche_le), plan.id)
    plus_ancien = all(cle <= (_aware(p.declenche_le), p.id) for p in concurrents)
    condition = Signalement.type_code == plan.type_code
    if plus_ancien:
        autres_types = {p.type_code for p in concurrents}
        condition = or_(condition, Signalement.type_code.is_(None), Signalement.type_code.not_in(autres_types))
    return condition


__all__ = ["condition_signalements", "crises_reelles_pendant", "plans_concurrents"]
