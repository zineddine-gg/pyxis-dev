"""Suite 9, tâches 67a et 67b : qui lit et qui écrit les outils métier d'un plan (choix de l'application).

- écrire : le PCF ou le PCO du module concerné, sur le territoire du plan (ou sa wilaya, ou ses communes pour un plan
  de wilaya), module mobilisé et non libéré, plan déclenché ;
- lire : l'autorité du plan (ou d'un niveau supérieur, et son représentant), la Protection civile du plan (PCF et PCO
  du module 1) et les modules concernés ;
- le citoyen ne lit que ce qui le concerne, par la route de sa situation (pas par ces droits).
"""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.exceptions import ConflictError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.organismes.models import Module
from app.modules.organismes.repository import ModuleRepository
from app.modules.plans.engagement import mobilisation_active
from app.modules.plans.models import Plan
from app.modules.plans.points_situation import PointSituationService
from app.modules.signalements.routage import MODULE_SECOURS

ROLES_MODULE = (RoleCode.DIRECTEUR_MODULE, RoleCode.RESPONSABLE_MODULE)
PLAN_FERME = "Ce plan n'est plus en cours : ses outils métier sont en lecture seule."


class AccesOutils:
    def __init__(self, db: Session):
        self.db = db
        self.points = PointSituationService(db)
        self.modules = ModuleRepository(db)
        self.users = UserRepository(db)
        self._cache: dict[int, Module | None] = {}

    def module(self, numero: int) -> Module | None:
        if numero not in self._cache:
            self._cache[numero] = self.modules.by_numero(numero)
        return self._cache[numero]

    def plan(self, plan_id: int, user: User) -> Plan:
        """Plan lisible par ce compte (404 sinon)."""
        return self.points._plan_lisible(plan_id, user)

    def autorite(self, user: User, plan: Plan) -> bool:
        return self.points._est_autorite(user, plan)

    def du_module(self, user: User, plan: Plan, numeros: Iterable[int], actif: bool = False) -> int | None:
        """Numéro du module concerné de ce compte (PCF ou PCO sur le territoire du plan, module mobilisé), sinon None.
        `actif` : module encore mobilisé (non libéré)."""
        if user.role_code not in ROLES_MODULE or user.module_id is None:
            return None
        if user.territoire_id not in self.points._territoires_module(plan):
            return None
        for numero in numeros:
            module = self.module(numero)
            if module is None or user.module_id != module.id:
                continue
            if actif and mobilisation_active(plan, module.id) is None:
                return None
            if not actif and not self.points._mobilise(plan, module.id, actif_seulement=False):
                return None
            return numero
        return None

    def protection_civile(self, user: User, plan: Plan) -> bool:
        return self.du_module(user, plan, (MODULE_SECOURS,)) is not None

    def exiger_lecture(self, user: User, plan: Plan, numeros: Iterable[int], quoi: str) -> None:
        if self.autorite(user, plan) or self.protection_civile(user, plan) or self.du_module(user, plan, numeros):
            return
        raise PermissionDeniedError(quoi)

    def exiger_ecriture(self, user: User, plan: Plan, numeros: Iterable[int], quoi: str) -> int:
        numeros = tuple(numeros)
        if self.du_module(user, plan, numeros) is None:
            raise PermissionDeniedError(quoi)
        if not plan.actif:
            raise ConflictError(PLAN_FERME)
        numero = self.du_module(user, plan, numeros, actif=True)
        if numero is None:
            raise ConflictError("Votre module est libéré sur ce plan.")
        return numero

    def comptes_du_module(self, plan: Plan, numero: int) -> list[User]:
        """PCF et PCO du module sur les territoires du plan (destinataires d'une réponse)."""
        module = self.module(numero)
        if module is None:
            return []
        return self.users.active(set(ROLES_MODULE), {module.id}, self.points._territoires_module(plan))

    def citoyens_du_plan(self, plan: Plan) -> list[User]:
        """Citoyens des communes couvertes par le plan (la commune, ou toutes les communes de la wilaya)."""
        territoires = self.points.territoires.descendant_ids(plan.territoire)
        return self.users.active({RoleCode.CITOYEN}, None, territoires)

    def peut_lire(self, user: User, plan: Plan, numeros: Iterable[int]) -> bool:
        return self.autorite(user, plan) or self.protection_civile(user, plan) or self.du_module(user, plan, numeros) is not None

    def peut_ecrire(self, user: User, plan: Plan, numeros: Iterable[int]) -> bool:
        return plan.actif and self.du_module(user, plan, tuple(numeros), actif=True) is not None
