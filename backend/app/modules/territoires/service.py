"""Gestion des territoires et du voisinage par l'administrateur."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.database import atomic
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.modules.auth.models import User
from app.modules.journal.service import journaliser
from app.modules.territoires.models import Territoire, Voisinage
from app.modules.territoires.repository import TerritoireRepository
from app.modules.territoires.scope import wilaya_administree
from app.modules.territoires.schemas import TerritoireIn, TerritoireUpdate

_PARENT_ATTENDU = {"commune": "wilaya", "wilaya": "national"}


class TerritoireService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = TerritoireRepository(db)

    def list(self, type_: str | None, parent_id: int | None = None) -> list[Territoire]:
        return self.repo.list(type_, parent_id)

    def get(self, territoire_id: int) -> Territoire:
        territoire = self.repo.get(territoire_id)
        if territoire is None:
            raise NotFoundError("Territoire introuvable.")
        return territoire

    # ------------------------------------------------------------------ périmètre de l'administrateur

    def _wilaya(self, acteur: User) -> Territoire:
        if acteur.territoire is None or acteur.territoire.type != "wilaya":
            raise PermissionDeniedError("Votre compte n'est rattaché à aucune wilaya.")
        return acteur.territoire

    def _exiger_dans_wilaya(self, territoire: Territoire, acteur: User) -> None:
        if territoire.id not in wilaya_administree(self.db, acteur):
            raise PermissionDeniedError("Ce territoire n'est pas dans votre wilaya.")

    def _concerne_sa_wilaya(self, a: Territoire, b: Territoire, acteur: User) -> bool:
        """Voisinage de deux communes de sa wilaya, ou de sa wilaya avec une wilaya limitrophe."""
        perimetre = wilaya_administree(self.db, acteur)
        if a.type == "commune":
            return a.id in perimetre and b.id in perimetre
        return acteur.territoire_id in (a.id, b.id)

    def create(self, data: TerritoireIn, acteur: User) -> Territoire:
        # L'administrateur ajoute les communes de sa wilaya ; les wilayas et le niveau national sont fixés.
        wilaya = self._wilaya(acteur)
        if data.type != "commune":
            raise PermissionDeniedError("Vous ne pouvez ajouter que des communes de votre wilaya.")
        if data.parent_id is not None and data.parent_id != wilaya.id:
            raise PermissionDeniedError("Cette commune doit être rattachée à votre wilaya.")
        data = data.model_copy(update={"parent_id": wilaya.id})
        parent_id = data.parent_id
        expected = _PARENT_ATTENDU.get(data.type)
        if data.type == "national":
            if self.repo.national() is not None:
                raise ConflictError("Le niveau national existe déjà.")
            parent_id = None
        else:
            parent = self.repo.get(parent_id) if parent_id else None
            if data.type == "wilaya" and parent is None:
                parent = self.repo.national()
                parent_id = parent.id if parent else None
            if parent is None or parent.type != expected:
                raise BusinessRuleError(f"Une {data.type} doit être rattachée à un territoire de niveau « {expected} ».")
        if self.repo.find(data.nom, data.type):
            raise ConflictError("Ce territoire existe déjà.")
        with atomic(self.db):
            territoire = self.repo.add(Territoire(**data.model_dump(exclude={"parent_id"}), parent_id=parent_id))
            journaliser(self.db, acteur, "TERRITOIRE_CREE", "territoire", territoire.id, nom=territoire.nom, niveau=territoire.type)
        self.db.refresh(territoire)
        return territoire

    def update(self, territoire_id: int, data: TerritoireUpdate, acteur: User) -> Territoire:
        territoire = self.get(territoire_id)
        self._exiger_dans_wilaya(territoire, acteur)
        changes = data.model_dump(exclude_unset=True)
        if "nom" in changes and changes["nom"].lower() != territoire.nom.lower() and self.repo.find(changes["nom"], territoire.type):
            raise ConflictError("Ce territoire existe déjà.")
        with atomic(self.db):
            for key, value in changes.items():
                setattr(territoire, key, value)
            journaliser(self.db, acteur, "TERRITOIRE_MODIFIE", "territoire", territoire.id, changements=changes)
        return territoire

    # ------------------------------------------------------------------ voisinage

    def voisinages(self, acteur: User | None = None) -> list[Voisinage]:
        rows = self.repo.list_voisinages()
        if acteur is None:
            return rows
        return [v for v in rows if self._concerne_sa_wilaya(v.territoire_a, v.territoire_b, acteur)]

    def add_voisinage(self, a_id: int, b_id: int, acteur: User) -> Voisinage:
        a, b = self.get(a_id), self.get(b_id)
        if a.id == b.id:
            raise BusinessRuleError("Un territoire ne peut pas être limitrophe de lui-même.")
        if a.type != b.type:
            raise BusinessRuleError("Deux territoires limitrophes doivent être de même niveau.")
        if a.type == "national":
            raise BusinessRuleError("Le niveau national n'a pas de voisin.")
        if not self._concerne_sa_wilaya(a, b, acteur):
            raise PermissionDeniedError("Ce voisinage ne concerne pas votre wilaya.")
        if self.repo.find_voisinage(a.id, b.id):
            raise ConflictError("Ces territoires sont déjà déclarés limitrophes.")
        with atomic(self.db):
            voisinage = self.repo.add_voisinage(a.id, b.id)
            journaliser(self.db, acteur, "VOISINAGE_AJOUTE", "voisinage", voisinage.id, a=a.nom, b=b.nom)
        self.db.refresh(voisinage)
        return voisinage

    def delete_voisinage(self, voisinage_id: int, acteur: User) -> None:
        voisinage = self.repo.get_voisinage(voisinage_id)
        if voisinage is None:
            raise NotFoundError("Voisinage introuvable.")
        if not self._concerne_sa_wilaya(voisinage.territoire_a, voisinage.territoire_b, acteur):
            raise PermissionDeniedError("Ce voisinage ne concerne pas votre wilaya.")
        with atomic(self.db):
            journaliser(
                self.db, acteur, "VOISINAGE_RETIRE", "voisinage", voisinage.id,
                a=voisinage.territoire_a.nom, b=voisinage.territoire_b.nom,
            )
            self.repo.delete_voisinage(voisinage)
