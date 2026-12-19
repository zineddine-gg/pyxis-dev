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

from sqlalchemy import ColumnElement, and_, false, or_, select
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


def condition_signalements(db: Session, plan: Plan) -> ColumnElement[bool]:
    """Condition sur Signalement pour ne garder que ceux du plan.

    Lot 1 (18/12, choix de l'application) : la nature du signalement est explicite (`Signalement.exercice`). Un plan
    d'exercice ne reprend que les signalements de SON exercice programmé (`Plan.exercice_id`) ; un plan d'exercice
    déclenché sans signalement (route directe) n'en reprend aucun. Un plan réel ne reprend jamais un signalement
    d'exercice. Les signalements des citoyens sont toujours réels."""
    if plan.exercice:
        # Suite 1 et suite 2, tâche 14 : un exercice ne prend jamais de signalement réel.
        if plan.exercice_id is None:
            return false()
        return and_(Signalement.exercice.is_(True), Signalement.exercice_id == plan.exercice_id)
    reel = or_(Signalement.exercice.is_(False), Signalement.exercice.is_(None))
    concurrents = plans_concurrents(db, plan)
    if not concurrents:
        return reel
    cle = (_aware(plan.declenche_le), plan.id)
    plus_ancien = all(cle <= (_aware(p.declenche_le), p.id) for p in concurrents)
    condition = Signalement.type_code == plan.type_code
    if plus_ancien:
        autres_types = {p.type_code for p in concurrents}
        condition = or_(condition, Signalement.type_code.is_(None), Signalement.type_code.not_in(autres_types))
    return and_(reel, condition)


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


def signalement_de_objet(db: Session, objet_type: str | None, objet_id: int | None) -> Signalement | None:
    """Signalement d'origine d'un objet du circuit d'alerte : signalement, intervention, affectation d'un agent, demande
    de renfort, demande de déclenchement (née d'un signalement)."""
    if objet_id is None:
        return None
    if objet_type == "signalement":
        return db.get(Signalement, objet_id)
    if objet_type == "intervention":
        from app.modules.interventions.models import Intervention

        intervention = db.get(Intervention, objet_id)
        return intervention.signalement if intervention is not None else None
    if objet_type == "affectation":
        from app.modules.interventions.models import AffectationAgent

        affectation = db.get(AffectationAgent, objet_id)
        return affectation.intervention.signalement if affectation is not None else None
    if objet_type == "renfort":
        from app.modules.interventions.models import DemandeAppui

        appui = db.get(DemandeAppui, objet_id)
        return appui.intervention.signalement if appui is not None else None
    if objet_type == "mission":
        # Relecture des lots 0-1 : mission d'un renfort (« faite », etc.), rattachée à son signalement par le renfort.
        from app.modules.interventions.models import MissionRenfort

        mission = db.get(MissionRenfort, objet_id)
        return mission.appui.intervention.signalement if mission is not None else None
    if objet_type == "demande":
        from app.modules.plans.models import DemandeDeclenchement

        demande = db.get(DemandeDeclenchement, objet_id)
        if demande is None:
            return None
        if demande.signalement_id is not None:
            return db.get(Signalement, demande.signalement_id)
        return demande.intervention.signalement if demande.intervention is not None else None
    return None


OBJETS_DU_CIRCUIT = ("signalement", "intervention", "affectation", "renfort", "mission", "demande")


def marqueur_exercice_objet(db: Session, objet_type: str | None, objet_id: int | None) -> bool:
    """Marqueur d'exercice d'un objet du circuit d'alerte (signalement, intervention, affectation, renfort, demande de
    déclenchement).

    Lot 1 (18/12, choix de l'application) : la nature vient du signalement d'origine (`Signalement.exercice`), posée à
    sa création par le pilote de l'exercice ; elle n'est jamais déduite des plans du territoire. Un signalement de
    citoyen n'est JAMAIS un exercice (décision du 14/12, sécurité) : un vrai signalement arrive toujours comme réel.
    Une demande de déclenchement porte sa propre nature (`DemandeDeclenchement.exercice`)."""
    if objet_id is None or objet_type not in OBJETS_DU_CIRCUIT:
        return False
    if objet_type == "demande":
        from app.modules.plans.models import DemandeDeclenchement

        demande = db.get(DemandeDeclenchement, objet_id)
        return bool(demande is not None and demande.exercice)
    signalement = signalement_de_objet(db, objet_type, objet_id)
    if signalement is None or not signalement.exercice:
        return False
    # Défense en profondeur : un compte citoyen ne crée jamais de signalement d'exercice.
    return not (signalement.auteur is not None and signalement.auteur.role_code == RoleCode.CITOYEN)


def exercice_id_objet(db: Session, objet_type: str | None, objet_id: int | None, plan_id: object = None) -> int | None:
    """Lot 1 : exercice du programme annuel (`exercices_programmes.id`) d'un objet d'exercice, pour le journal horodaté
    de l'exercice (base de la note du lot 4). Plan : `Plan.exercice_id` ; objet du circuit : le signalement d'origine ;
    autre objet qui nomme son plan (`plan=`) : celui du plan."""
    if objet_type == "exercice" and isinstance(objet_id, int):
        return objet_id
    pid = objet_id if objet_type == "plan" else plan_id
    if isinstance(pid, int) and (objet_type == "plan" or objet_type not in OBJETS_DU_CIRCUIT):
        plan = db.get(Plan, pid)
        return plan.exercice_id if plan is not None else None
    if objet_type == "demande" and isinstance(objet_id, int):
        from app.modules.plans.models import DemandeDeclenchement

        demande = db.get(DemandeDeclenchement, objet_id)
        if demande is not None and demande.signalement_id is None and demande.intervention_id is None:
            return exercice_id_de_demande(db, demande)
    signalement = signalement_de_objet(db, objet_type, objet_id)
    return signalement.exercice_id if signalement is not None else None


def exercice_id_de_demande(db: Session, demande) -> int | None:
    """Exercice du programme d'une demande de déclenchement d'exercice : celui de son signalement, sinon (demande du
    niveau supérieur faite depuis un plan d'exercice) celui du plan d'exercice du même type du territoire demandeur."""
    if not demande.exercice:
        return None
    signalement = None
    if demande.signalement_id is not None:
        signalement = db.get(Signalement, demande.signalement_id)
    elif demande.intervention is not None:
        signalement = demande.intervention.signalement
    if signalement is not None:
        return signalement.exercice_id
    demandeur = demande.au_nom_de or demande.auteur
    if demandeur is None or demandeur.territoire_id is None or demande.type_code is None:
        return None
    from app.modules.plans.repository import PlanRepository

    propre = PlanRepository(db).actif_du_type(demandeur.territoire_id, demande.type_code, exercice=True)
    return propre.exercice_id if propre is not None else None


__all__ = [
    "condition_signalements", "crises_reelles_pendant", "exercice_id_de_demande", "exercice_id_objet",
    "exercice_seul_sur", "marqueur_exercice_objet", "plans_concurrents", "signalement_de_objet",
]
