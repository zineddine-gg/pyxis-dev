"""Qui est l'autorité d'un territoire, et qui notifier lors d'un événement de plan (tableau de la section 7).

L2 (11/12) : le wali ou le président de l'APC peut se faire représenter pour la conduite de la crise (décret 19-59,
art. 29 et 36 : le PCF est dirigé par l'autorité « ou son représentant »). Le point central est ici :
`represente` / `conduit_crise` (droits) et `autorites_crise` (notifications). `est_autorite` et `autorites_de` restent
strictes : désignations, approbation et visa du plan ORSEC, commission ne passent jamais au représentant.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.orm import Session, object_session

from app.core.access.permissions import AUTORITE_DU_NIVEAU, AUTORITES, NIVEAU_AUTORITE, ROLES_DELEGUES, RoleCode
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.territoires.models import Territoire

if TYPE_CHECKING:
    from app.modules.delegations.models import DelegationAutorite
    from app.modules.plans.models import Plan


def autorites_de(db: Session, territoire: Territoire) -> list[User]:
    """Président de l'APC d'une commune, wali d'une wilaya, ministre pour le niveau national."""
    role = AUTORITE_DU_NIVEAU.get(territoire.type)
    return UserRepository(db).active({role}, territoire_ids={territoire.id}) if role else []


def est_autorite(user: User, territoire: Territoire) -> bool:
    """Le titulaire seulement (jamais son représentant)."""
    return NIVEAU_AUTORITE.get(user.role_code) == territoire.type and user.territoire_id == territoire.id


# ---------------------------------------------------------------------- représentant (L2, art. 29 et 36)


def _now() -> datetime:
    return datetime.now(UTC)


def delegation_active(db: Session, territoire_id: int, now: datetime | None = None) -> DelegationAutorite | None:
    """Délégation en cours sur un territoire (une seule à la fois). Elle ne vaut plus si l'autorité n'est plus celle du
    territoire, si un des deux comptes est désactivé, ou si le délégué a changé de territoire ou de rôle."""
    from app.modules.delegations.models import DelegationAutorite

    now = now or _now()
    rows = db.scalars(
        select(DelegationAutorite).where(
            DelegationAutorite.territoire_id == territoire_id,
            DelegationAutorite.revoquee_le.is_(None),
            DelegationAutorite.fin > now,
        ).order_by(DelegationAutorite.debut)
    )
    for d in rows:
        if not d.en_cours(now):
            continue
        autorite, delegue = d.autorite, d.delegue
        if (
            autorite.actif and est_autorite(autorite, d.territoire)
            and delegue.actif and delegue.territoire_id == territoire_id and delegue.role_code in ROLES_DELEGUES
        ):
            return d
    return None


def delegation_de(db: Session, user: User, now: datetime | None = None) -> DelegationAutorite | None:
    """Délégation en cours dont ce compte est le représentant (None sinon)."""
    if user.territoire_id is None or user.role_code not in ROLES_DELEGUES:
        return None
    d = delegation_active(db, user.territoire_id, now)
    return d if d is not None and d.delegue_id == user.id else None


def represente(user: User, territoire: Territoire, db: Session | None = None) -> User | None:
    """Autorité au nom de laquelle le compte conduit la crise sur ce territoire : lui-même s'il en est l'autorité,
    l'autorité qui l'a désigné représentant (délégation en cours), sinon None."""
    if est_autorite(user, territoire):
        return user
    if user.role_code in AUTORITES or user.territoire_id != territoire.id:
        return None
    db = db or object_session(user)
    if db is None:
        return None
    d = delegation_de(db, user)
    return d.autorite if d is not None else None


def conduit_crise(user: User, territoire: Territoire, db: Session | None = None) -> bool:
    """Autorité du territoire ou son représentant en cours, pour la conduite de la crise (plans d'intervention,
    demandes, évacuations, points au niveau supérieur). Jamais pour le plan ORSEC ni les désignations."""
    return represente(user, territoire, db) is not None


def au_nom_de(user: User, territoire: Territoire, db: Session | None = None) -> dict:
    """Détails du journal d'une action du représentant : « au nom de » l'autorité (vide si l'autorité agit elle-même)."""
    from app.modules.journal.fonctions import fonction

    autorite = represente(user, territoire, db)
    if autorite is None or autorite.id == user.id:
        return {}
    # La main courante désigne l'auteur par sa fonction : on y ajoute « au nom du » titulaire.
    return {
        "au_nom_de": autorite.nom_complet, "au_nom_de_id": autorite.id, "representant": True,
        "fonction": f"{fonction(user)} (au nom du {fonction(autorite)})",
    }


def informer_autorite_representee(
    db: Session, user: User, territoire: Territoire, texte: str, objet_type: str | None = None,
    objet_id: int | None = None, exercice: bool = False,
) -> None:
    """Le wali ou le président de l'APC apprend tout de suite ce que son représentant fait en son nom (déclenchement,
    phase, levée, évacuation, demande, point au niveau supérieur). Rien si l'autorité agit elle-même."""
    from app.modules.journal.fonctions import fonction
    from app.modules.notifications.service import Evenement, notifier

    autorite = represente(user, territoire, db)
    if autorite is None or autorite.id == user.id:
        return
    notifier(
        db, [autorite], Evenement.ACTE_REPRESENTANT,
        f"{texte.rstrip('.')} — par votre représentant {user.nom_complet} ({fonction(user)}), en votre nom.",
        objet_type, objet_id, exercice=exercice,
    )


# ---------------------------------------------------------------------- autorité du plan englobant (suite 3)


def plan_englobant_actif(plan: Plan) -> Plan | None:
    """Plan de niveau supérieur auquel le plan est rattaché (`plan_englobant_id`), tant qu'il est actif, du même type
    et de la même nature (exercice ou plan réel). None sinon."""
    parent = plan.plan_englobant
    if parent is None or not parent.actif or parent.type_code != plan.type_code or parent.exercice != plan.exercice:
        return None
    return parent


def par_autorite_englobante(user: User, plan: Plan, db: Session | None = None) -> Plan | None:
    """Plan englobant au titre duquel le compte décide sur ce plan : il n'est ni l'autorité du plan ni son représentant,
    mais il conduit le plan qui l'englobe (wali ou son représentant pour un plan communal rattaché). None sinon."""
    if conduit_crise(user, plan.territoire, db):
        return None
    parent = plan_englobant_actif(plan)
    return parent if parent is not None and conduit_crise(user, parent.territoire, db) else None


def conduit_plan(user: User, plan: Plan, db: Session | None = None) -> bool:
    """Décide sur ce plan : l'autorité du plan ou son représentant (`conduit_crise`), et, suite 3, l'autorité du plan
    de niveau supérieur qui l'englobe (le wali prend en charge les plans communaux rattachés à son plan de wilaya du
    même type) ou son représentant. Le président de l'APC garde ses droits sur son plan."""
    return conduit_crise(user, plan.territoire, db) or par_autorite_englobante(user, plan, db) is not None


def represente_plan(user: User, plan: Plan, db: Session | None = None) -> User | None:
    """Autorité au nom de laquelle le compte décide sur ce plan : celle du plan (`represente`) ou, à défaut, celle du
    plan qui l'englobe (suite 3)."""
    parent = par_autorite_englobante(user, plan, db)
    return represente(user, (parent or plan).territoire, db)


def au_nom_de_plan(user: User, plan: Plan, db: Session | None = None) -> dict:
    """Détails du journal d'une décision sur ce plan : « au nom de » l'autorité représentée et, si la décision vient de
    l'autorité du plan englobant, le plan au titre duquel elle est prise."""
    parent = par_autorite_englobante(user, plan, db)
    if parent is None:
        return au_nom_de(user, plan.territoire, db)
    return {
        **au_nom_de(user, parent.territoire, db),
        "autorite_englobante": True, "plan_englobant": parent.id, "plan_englobant_reference": parent.reference,
    }


def informer_decision(
    db: Session, user: User, plan: Plan, texte: str, objet_type: str | None = "plan", objet_id: int | None = None,
) -> None:
    """Après une décision sur un plan : l'autorité représentée l'apprend (`informer_autorite_representee`) ; si la
    décision vient de l'autorité du plan englobant, le président de l'APC (et son représentant en cours) en est prévenu."""
    from app.modules.journal.fonctions import fonction
    from app.modules.notifications.service import Evenement, notifier

    objet_id = plan.id if objet_id is None and objet_type == "plan" else objet_id
    parent = par_autorite_englobante(user, plan, db)
    if parent is None:
        informer_autorite_representee(db, user, plan.territoire, texte, objet_type, objet_id, exercice=plan.exercice)
        return
    informer_autorite_representee(db, user, parent.territoire, texte, objet_type, objet_id, exercice=plan.exercice)
    notifier(
        db, [u for u in autorites_crise(db, plan.territoire) if u.id != user.id], Evenement.DECISION_AUTORITE_ENGLOBANTE,
        f"{texte.rstrip('.')} — décision de {user.nom_complet} ({fonction(user)}) au titre du "
        f"{parent.libelle[:1].lower()}{parent.libelle[1:]}, sur votre plan rattaché.",
        objet_type, objet_id, exercice=plan.exercice,
    )


def autorites_crise(db: Session, territoire: Territoire) -> list[User]:
    """Destinataires d'un événement de crise adressé à l'autorité : l'autorité et, pendant une délégation, son
    représentant."""
    destinataires = list(autorites_de(db, territoire))
    d = delegation_active(db, territoire.id)
    if d is not None and all(u.id != d.delegue_id for u in destinataires):
        destinataires.append(d.delegue)
    return destinataires


def roles_modules(db: Session, module_ids: set[int], territoire_ids: set[int], roles: set[str] | None = None) -> list[User]:
    if not module_ids or not territoire_ids:
        return []
    roles = roles or {RoleCode.RESPONSABLE_MODULE, RoleCode.DIRECTEUR_MODULE}
    return UserRepository(db).active(roles, module_ids, territoire_ids)


def citoyens_de(db: Session, territoire_ids: set[int]) -> list[User]:
    return UserRepository(db).active({RoleCode.CITOYEN}, territoire_ids=territoire_ids)


def agents_appelables(db: Session, module_ids: set[int], territoire_ids: set[int], exclus: set[int]) -> list[User]:
    """Agents disponibles des modules mobilisés sur le territoire du plan, pas déjà engagés ailleurs."""
    agents = UserRepository(db).active({RoleCode.AGENT_MODULE}, module_ids, territoire_ids, disponible=True)
    return [a for a in agents if a.id not in exclus]
