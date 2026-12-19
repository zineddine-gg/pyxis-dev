"""Un agent n'a qu'une mission ouverte à la fois (retour du test du 06/12, D29).

Choix de l'application (aucun texte) : une mission de surveillance de zone encore à faire ou en cours, ou une tâche
d'intervention non terminée sur une intervention active, rend l'agent « occupé ». Un agent occupé n'est ni envoyé sur
une zone ni affecté à une autre intervention, quel que soit le module ou la zone : le serveur refuse (409).

Lot 1 (18/12, règle du 14/12 : le réel passe avant l'exercice) : pour une mission RÉELLE (`pour_exercice=False`), les
tâches d'une intervention d'exercice ne comptent pas : l'agent reste disponible pour le réel. Pour une mission
d'exercice, tout compte (un agent pris par le réel n'est pas envoyé en exercice).
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session


def missions_ouvertes(db: Session, agent_ids: set[int], pour_exercice: bool = True) -> dict[int, int]:
    """Nombre de missions ouvertes par agent (zones et interventions confondues) ; absent = libre."""
    from app.modules.interventions.models import ACTIVES, AffectationAgent, Intervention
    from app.modules.risques.models import ETATS_MISSION_OUVERTS, MissionZone
    from app.modules.signalements.models import Signalement

    if not agent_ids:
        return {}
    comptes: dict[int, int] = {}
    zones = db.execute(
        select(MissionZone.agent_id, func.count())
        .where(MissionZone.agent_id.in_(agent_ids), MissionZone.etat.in_(ETATS_MISSION_OUVERTS))
        .group_by(MissionZone.agent_id)
    )
    for agent_id, n in zones:
        comptes[agent_id] = comptes.get(agent_id, 0) + n
    stmt = (
        select(AffectationAgent.agent_id, func.count())
        .join(Intervention)
        .where(
            AffectationAgent.agent_id.in_(agent_ids),
            AffectationAgent.etat != "termine",
            Intervention.etat.in_(ACTIVES),
        )
    )
    if not pour_exercice:
        stmt = stmt.join(Signalement, Intervention.signalement_id == Signalement.id).where(
            Signalement.exercice.is_not(True)
        )
    taches = db.execute(stmt.group_by(AffectationAgent.agent_id))
    for agent_id, n in taches:
        comptes[agent_id] = comptes.get(agent_id, 0) + n
    return comptes


def agents_occupes(db: Session, agent_ids: set[int], pour_exercice: bool = True) -> set[int]:
    return set(missions_ouvertes(db, agent_ids, pour_exercice))


def occupations(db: Session, agent_ids: set[int]) -> tuple[dict[int, int], dict[int, int]]:
    """Correction de la relecture des lots 0-1 (18/12) : les listes d'agents des écrans donnent DEUX compteurs, toutes
    missions confondues (pour une mission d'exercice) et missions réelles seulement (pour une mission réelle). L'écran
    d'une mission réelle ne grise un agent que sur le compteur réel : un agent pris par l'exercice reste cochable pour
    le réel (règle du 14/12)."""
    return missions_ouvertes(db, agent_ids, True), missions_ouvertes(db, agent_ids, False)


MESSAGE_OCCUPE = "{nom} a déjà une mission en cours (zone ou intervention) : un agent n'a qu'une mission à la fois."
