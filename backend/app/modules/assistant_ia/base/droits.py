"""Suite 6, tâche 38 : qui voit qui dans la recherche, avec les mêmes droits qu'à l'écran.

Règles (choix de l'application, tirés des écrans existants ; voir le rapport de la tâche 38) :

- citoyen, cellule de veille, compte sans rôle : jamais le nom ni le numéro d'un agent, d'un PCO ou d'un PCF ;
- agent : son PCO et son PCF (fiche de son module), et lui-même ;
- PCO et PCF : les comptes de leur module sur leur territoire (fiche du module, effectifs), et ceux des modules engagés
  avec eux sur un plan actif de leur territoire ; le PCF lit en plus le nom des directeurs de son territoire (liste des
  directeurs du plan consultable), sans leur numéro ;
- président de l'APC et secrétaire général : leur territoire ; wali : sa wilaya et ses communes ; ministre : tout ;
- administrateur : les comptes de sa wilaya (écran des comptes), mais aucune donnée opérationnelle.

Le serveur décide seul : la question, le modèle ou le navigateur ne changent rien à ces droits.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import Perm, RoleCode
from app.modules.auth.models import User
from app.modules.territoires.repository import TerritoireRepository
from app.modules.territoires.scope import wilaya_administree

ROLES_CHAINE = {RoleCode.AGENT_MODULE.value, RoleCode.RESPONSABLE_MODULE.value, RoleCode.DIRECTEUR_MODULE.value}
ROLES_AUTORITE_CIBLE = {RoleCode.PRESIDENT_APC.value, RoleCode.WALI.value, RoleCode.SECRETAIRE_GENERAL.value}
SANS_PERSONNES = {RoleCode.CITOYEN.value, RoleCode.VEILLE.value, RoleCode.SANS_ROLE.value}

COMPLET, NOM = "complet", "nom"


@dataclass
class Contexte:
    """Ce que le compte voit des personnes, calculé une fois par question."""

    user: User
    role: str
    territoires_complets: set[int] | None = field(default_factory=set)  # None : tout (ministre)
    unites_completes: set[tuple[int, int]] = field(default_factory=set)
    agent_restreint: bool = False
    noms_directeurs: set[int] = field(default_factory=set)
    noms_autorites: set[int] = field(default_factory=set)
    descendants: set[int] = field(default_factory=set)
    operationnel: bool = True

    def a(self, perm: Perm) -> bool:
        return self.user.has_permission(perm)


def contexte(db: Session, user: User) -> Contexte:
    role = user.role_code
    ctx = Contexte(user=user, role=role)
    if user.territoire is not None:
        ctx.descendants = TerritoireRepository(db).descendant_ids(user.territoire)
    if role in SANS_PERSONNES:
        ctx.territoires_complets = set()
        ctx.operationnel = role != RoleCode.SANS_ROLE.value
        return ctx
    if role == RoleCode.ADMIN.value:
        ctx.territoires_complets = wilaya_administree(db, user)
        ctx.operationnel = False
        return ctx
    if role == RoleCode.MINISTRE.value:
        ctx.territoires_complets = None
        return ctx
    if role == RoleCode.WALI.value:
        ctx.territoires_complets = set(ctx.descendants)
        return ctx
    if role in (RoleCode.PRESIDENT_APC.value, RoleCode.SECRETAIRE_GENERAL.value):
        ctx.territoires_complets = {user.territoire_id} if user.territoire_id else set()
        return ctx
    # Chaîne du module.
    ctx.territoires_complets = set()
    if user.module_id is None or user.territoire_id is None:
        return ctx
    if role == RoleCode.AGENT_MODULE.value:
        ctx.unites_completes = {(user.module_id, user.territoire_id)}
        ctx.agent_restreint = True
        return ctx
    ctx.unites_completes = {(user.module_id, t) for t in ctx.descendants}
    ctx.unites_completes |= modules_engages(db, user)
    ctx.noms_autorites = {user.territoire_id}
    if role == RoleCode.DIRECTEUR_MODULE.value:
        ctx.noms_directeurs = {user.territoire_id}
    return ctx


def modules_engages(db: Session, user: User) -> set[tuple[int, int]]:
    """Modules mobilisés avec le module du compte sur un plan actif qui couvre son territoire (une requête)."""
    from app.modules.plans.models import ModuleMobilise, Plan
    from app.modules.territoires.scope import territoires_concernes

    concernes = territoires_concernes(db, user)
    if not concernes:
        return set()
    plans_du_module = (
        select(ModuleMobilise.plan_id)
        .join(Plan, ModuleMobilise.plan_id == Plan.id)
        .where(Plan.etat == "declenche", Plan.territoire_id.in_(concernes),
               ModuleMobilise.module_id == user.module_id, ModuleMobilise.libere_le.is_(None))
    )
    rows = db.execute(
        select(ModuleMobilise.module_id, Plan.territoire_id)
        .join(Plan, ModuleMobilise.plan_id == Plan.id)
        .where(ModuleMobilise.plan_id.in_(plans_du_module), ModuleMobilise.libere_le.is_(None))
    ).all()
    engages: set[tuple[int, int]] = set()
    for module_id, territoire_id in rows:
        engages.add((module_id, territoire_id))
        engages.add((module_id, user.territoire_id))
    return engages


def portee(ctx: Contexte, cible: User) -> str | None:
    """« complet » (nom et numéros), « nom » (nom seul) ou None (rien) pour une personne."""
    if ctx.role in SANS_PERSONNES:
        return COMPLET if cible.id == ctx.user.id else None
    if cible.id == ctx.user.id:
        return COMPLET
    if ctx.territoires_complets is None:
        return COMPLET
    if cible.territoire_id in ctx.territoires_complets:
        if ctx.role == RoleCode.ADMIN.value or cible.role_code in ROLES_CHAINE or cible.role_code in ROLES_AUTORITE_CIBLE:
            return COMPLET
    if cible.role_code in ROLES_CHAINE and (cible.module_id, cible.territoire_id) in ctx.unites_completes:
        if ctx.agent_restreint and cible.role_code == RoleCode.AGENT_MODULE.value:
            return None
        return COMPLET
    if cible.role_code == RoleCode.DIRECTEUR_MODULE.value and cible.territoire_id in ctx.noms_directeurs:
        return NOM
    if cible.role_code in (RoleCode.PRESIDENT_APC.value, RoleCode.SECRETAIRE_GENERAL.value) and \
            cible.territoire_id in ctx.noms_autorites:
        return NOM
    return None


def voit_des_personnes(ctx: Contexte) -> bool:
    return ctx.role not in SANS_PERSONNES
