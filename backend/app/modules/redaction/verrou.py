"""Verrou du plan ORSEC rédigé (demande du 09/12 ; décret 19-59, art. 10).

Un plan approuvé par l'autorité (et, pour un plan communal, visé par le wali) n'est plus modifiable, par personne,
administrateur compris : ni ses fiches (personnes, missions, moyens, remise, revue, imports, demandes de comptes), ni
sa commission et ses procès-verbaux, ni ses données. La révision passe par une nouvelle version (`ouvrir`), jamais par
la modification de l'ancienne. Un plan soumis ou en attente du visa n'accepte que les actions de son circuit
d'approbation (approuver, renvoyer, viser).

Toute écriture commence par un UPDATE conditionnel sur l'état du plan (`verrouiller`) : sous PostgreSQL la ligne reste
verrouillée jusqu'à la fin de la transaction, SQLite n'admet qu'une écriture à la fois. Une soumission, une
approbation ou un visa arrivés entre la lecture et l'écriture font donc échouer l'écriture (409), sans rien écrire.
"""

from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError
from app.modules.redaction.models import PlanOrsec

MESSAGE_FIGE = "Plan approuvé et visé : il n'est plus modifiable. Ouvrez une nouvelle version pour le réviser."


def message(plan: PlanOrsec, etat: str | None = None) -> str:
    """Pourquoi le plan ne se modifie pas dans l'état `etat` (par défaut, son état actuel)."""
    etat = etat or plan.etat
    if etat == "soumis":
        return ("Plan soumis à l'approbation de l'autorité : il ne peut plus être modifié (l'autorité l'approuve ou le "
                "renvoie au secrétaire général).")
    if etat == "vise_attente":
        return ("Plan approuvé par le P/APC, en attente du visa du wali : il ne peut plus être modifié (seul le wali "
                "le vise).")
    if etat == "archive":
        return "Plan archivé : il n'est plus modifiable. Ouvrez une nouvelle version pour réviser le plan en vigueur."
    if etat in ("approuve", "en_vigueur"):
        if plan.niveau == "commune" and plan.vise_le is not None:
            return MESSAGE_FIGE
        return "Plan approuvé : il n'est plus modifiable. Ouvrez une nouvelle version pour le réviser."
    return "Le plan n'est plus en rédaction."


def exiger_en_redaction(plan: PlanOrsec) -> None:
    """Contrôle avant écriture (lecture en mémoire) ; `verrouiller` le refait en base dans la transaction."""
    if plan.etat != "en_redaction":
        raise ConflictError(message(plan))


def verrouiller(db: Session, plan: PlanOrsec, attendu: str = "en_redaction", nouvel_etat: str | None = None) -> None:
    """Première écriture de la transaction : UPDATE conditionnel sur l'état `attendu` du plan, qui passe à
    `nouvel_etat` (changement d'état du circuit) ou garde le sien. Rien n'est écrit si l'état a changé entre-temps."""
    table = PlanOrsec.__table__
    resultat = db.execute(
        update(table).where(table.c.id == plan.id, table.c.etat == attendu)
        .values(etat=nouvel_etat if nouvel_etat is not None else table.c.etat)
    )
    if resultat.rowcount == 1:
        if nouvel_etat is not None:
            # L'objet en mémoire suit la base (le changement d'état est déjà écrit).
            plan.etat = nouvel_etat
        return
    actuel = db.scalar(select(table.c.etat).where(table.c.id == plan.id))
    db.expire(plan)
    if attendu == "en_redaction":
        raise ConflictError(message(plan, actuel))
    raise ConflictError(f"Le plan a changé d'état entre-temps ({actuel.replace('_', ' ') if actuel else 'supprimé'}) : "
                        f"rechargez la page.")
