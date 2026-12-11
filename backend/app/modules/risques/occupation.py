"""Un agent n'a qu'une mission ouverte à la fois (retour du test du 06/12, D29).

Choix de l'application (aucun texte) : une mission de surveillance de zone encore à faire ou en cours, ou une tâche
d'intervention non terminée sur une intervention active, rend l'agent « occupé ». Un agent occupé n'est ni envoyé sur
une zone ni affecté à une autre intervention, quel que soit le module ou la zone : le serveur refuse (409).
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session


def missions_ouvertes(db: Session, agent_ids: set[int]) -> dict[int, int]:
    """Nombre de missions ouvertes par agent (zones et interventions confondues) ; absent = libre."""
    from app.modules.interventions.models import ACTIVES, AffectationAgent, Intervention
    from app.modules.risques.models import ETATS_MISSION_OUVERTS, MissionZone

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
    taches = db.execute(
        select(AffectationAgent.agent_id, func.count())
        .join(Intervention)
        .where(
            AffectationAgent.agent_id.in_(agent_ids),
            AffectationAgent.etat != "termine",
            Intervention.etat.in_(ACTIVES),
        )
        .group_by(AffectationAgent.agent_id)
    )
    for agent_id, n in taches:
        comptes[agent_id] = comptes.get(agent_id, 0) + n
    return comptes


def agents_occupes(db: Session, agent_ids: set[int]) -> set[int]:
    return set(missions_ouvertes(db, agent_ids))


MESSAGE_OCCUPE = "{nom} a déjà une mission en cours (zone ou intervention) : un agent n'a qu'une mission à la fois."
