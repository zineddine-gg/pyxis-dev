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

from app.core.access.permissions import RoleCode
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
    if plan.exercice:
        # Suite 1 : les signalements d'une crise réelle en cours ne vont jamais à un exercice. Suite 2, tâche 14
        # (décision de l'utilisateur) : un exercice ne prend jamais de signalement réel, même sans crise réelle en cours
        # (les signalements viennent des citoyens : ils sont toujours réels).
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


def exercice_seul_sur(db: Session, territoire_id: int | None) -> bool:
    """Suite 2, tâche 14 (décision de l'utilisateur) : vrai quand le territoire (ou un territoire qui le contient) a au
    moins un plan déclenché et que tous ses plans déclenchés sont des exercices. Les relances, interventions et
    signalements de ce territoire portent alors le marqueur d'exercice (notifications et journal)."""
    if territoire_id is None:
        return False
    territoires = TerritoireRepository(db)
    territoire = territoires.get(territoire_id)
    if territoire is None:
        return False
    ids = {territoire.id} | {a.id for a in territoires.ancestors(territoire)}
    plans = list(db.scalars(select(Plan).where(Plan.territoire_id.in_(ids), Plan.etat == "declenche")))
    return bool(plans) and all(p.exercice for p in plans)


def marqueur_exercice_objet(db: Session, objet_type: str | None, objet_id: int | None) -> bool:
    """Marqueur d'exercice d'un signalement ou d'une intervention (et de ses relances) : voir `exercice_seul_sur`.

    Suite 3, tâche 18 (décision de l'utilisateur du 14/12, sécurité) : un signalement fait par un citoyen n'est JAMAIS
    marqué exercice, même si le seul plan actif du territoire est un exercice. Un vrai signalement arrive toujours comme
    réel, avec son intervention et ses relances. Le marqueur reste sur ce qui appartient au plan d'exercice (objet
    « plan » : voir `journaliser` et `notifier`). Aujourd'hui seuls les citoyens créent des signalements
    (permission `signalement:creer`), donc aucun signalement ni intervention n'est marqué."""
    if objet_id is None or objet_type not in ("signalement", "intervention"):
        return False
    if objet_type == "intervention":
        from app.modules.interventions.models import Intervention

        intervention = db.get(Intervention, objet_id)
        signalement = intervention.signalement if intervention is not None else None
    else:
        signalement = db.get(Signalement, objet_id)
    if signalement is None or signalement.auteur is None or signalement.auteur.role_code == RoleCode.CITOYEN:
        return False
    return exercice_seul_sur(db, signalement.commune_id)


__all__ = [
    "condition_signalements", "crises_reelles_pendant", "exercice_seul_sur", "marqueur_exercice_objet",
    "plans_concurrents",
]
