"""Moyens matériels : chaque module accède aux siens. Le responsable (PCO) et le directeur (PCF) recensent ceux
de leur module sur leur territoire et indiquent leur état ; l'agent les consulte ; les autorités voient tous les
moyens de leur territoire. Les moyens déclarés dans le plan ORSEC en vigueur sont inscrits dans cet inventaire."""

from sqlalchemy.orm import Session

from app.core.access.permissions import Perm, RoleCode
from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.journal.service import journaliser
from app.modules.moyens.models import Moyen
from app.modules.moyens.repository import MoyenRepository
from app.modules.moyens.schemas import MoyenIn, MoyenUpdate
from app.modules.territoires.scope import territoires_couverts

_ROLES_MODULE = {RoleCode.RESPONSABLE_MODULE, RoleCode.DIRECTEUR_MODULE, RoleCode.AGENT_MODULE}
TYPES = {"vehicule": "Véhicule", "engin": "Engin", "materiel": "Matériel", "equipe": "Équipe", "medical": "Médical"}


class MoyenService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = MoyenRepository(db)

    def list_for(
        self, user: User, etat: str | None = None, limit: int | None = None, offset: int = 0
    ) -> list[Moyen]:
        territoires = territoires_couverts(self.db, user)
        module_id = user.module_id if user.role_code in _ROLES_MODULE else None
        if user.role_code in _ROLES_MODULE and module_id is None:
            return []
        return self.repo.list(territoires, module_id, etat, limit=limit, offset=offset)

    def du_module(self, module_id: int, territoire_ids: set[int]) -> list[Moyen]:
        """Inventaire d'un module sur un territoire (repris dans la fiche du plan ORSEC)."""
        return self.repo.list(territoire_ids, module_id)

    def _du_module(self, moyen_id: int, user: User) -> Moyen:
        moyen = self.repo.get(moyen_id)
        if (
            moyen is None
            or moyen.organisme.module_id != user.module_id
            or moyen.territoire_id not in territoires_couverts(self.db, user)
        ):
            raise NotFoundError("Moyen introuvable dans votre module et votre territoire.")
        return moyen

    def create(self, data: MoyenIn, user: User) -> Moyen:
        if not user.has_permission(Perm.MOYEN_GERER) or user.module_id is None or user.territoire is None:
            raise PermissionDeniedError("Seuls le responsable (PCO) et le directeur (PCF) recensent les moyens de leur module.")
        organisme = user.organisme if user.organisme and user.organisme.module_id == user.module_id else None
        organisme = organisme or self.repo.organisme_du_module(user.module_id)
        if organisme is None:
            raise BusinessRuleError("Aucun organisme actif dans votre module.")
        moyen = Moyen(
            **data.model_dump(), organisme_id=organisme.id, territoire_id=user.territoire_id, commune=user.territoire.nom
        )
        moyen = self.repo.add(moyen)
        with atomic(self.db):
            journaliser(self.db, user, "MOYEN_AJOUTE", "moyen", moyen.id, designation=moyen.designation)
        return moyen

    def inscrire(self, module_id: int, territoire_id: int, commune: str, designation: str, type_: str, quantite: int,
                 etat: str = "disponible") -> Moyen | None:
        """Inscrit dans l'inventaire un moyen déclaré dans le plan ORSEC (dans la transaction de l'appelant)."""
        organisme = self.repo.organisme_du_module(module_id)
        if organisme is None:
            return None
        moyen = Moyen(
            designation=designation[:120], type=type_ if type_ in TYPES else "materiel",
            etat=etat if etat in ("disponible", "indisponible") else "disponible",
            quantite=max(1, quantite), organisme_id=organisme.id, territoire_id=territoire_id, commune=commune,
        )
        self.db.add(moyen)
        self.db.flush()
        return moyen

    def update(self, moyen_id: int, data: MoyenUpdate, user: User) -> Moyen:
        moyen = self._du_module(moyen_id, user)
        changes = data.model_dump(exclude_unset=True)
        for key, value in changes.items():
            setattr(moyen, key, value)
        moyen = self.repo.save(moyen)
        with atomic(self.db):
            journaliser(self.db, user, "MOYEN_MODIFIE", "moyen", moyen.id, changements=changes)
        return moyen
