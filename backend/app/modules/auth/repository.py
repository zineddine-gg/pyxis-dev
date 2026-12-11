"""Accès aux données des comptes et des rôles."""

from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.modules.auth.models import Permission, Role, User


class UserRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, user_id: int) -> User | None:
        return self.db.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        return self.db.scalar(select(User).where(func.lower(User.email) == email.lower()))

    def list(
        self,
        q: str | None = None,
        role_code: str | None = None,
        actif: bool | None = None,
        organisme_id: int | None = None,
        roles: set[str] | None = None,
    ) -> list[User]:
        stmt = select(User)
        if organisme_id is not None:
            stmt = stmt.where(User.organisme_id == organisme_id)
        if roles:
            stmt = stmt.where(User.role_code.in_(roles))
        if q:
            like = f"%{q.lower()}%"
            stmt = stmt.where(or_(func.lower(User.nom_complet).like(like), func.lower(User.email).like(like)))
        if role_code:
            stmt = stmt.where(User.role_code == role_code)
        if actif is not None:
            stmt = stmt.where(User.actif == actif)
        return list(self.db.scalars(stmt.order_by(User.nom_complet)))

    def active(
        self,
        roles: set[str],
        module_ids: set[int] | None = None,
        territoire_ids: set[int] | None = None,
        disponible: bool | None = None,
    ) -> list[User]:
        """Comptes actifs d'un ou plusieurs rôles, filtrés par module et par territoire (routage, appels)."""
        stmt = select(User).where(User.actif.is_(True), User.role_code.in_(roles))
        if module_ids is not None:
            stmt = stmt.where(User.module_id.in_(module_ids))
        if territoire_ids is not None:
            stmt = stmt.where(User.territoire_id.in_(territoire_ids))
        if disponible is not None:
            stmt = stmt.where(User.disponible.is_(disponible))
        return list(self.db.scalars(stmt.order_by(User.nom_complet)))

    def with_phone(self, numero: str, sauf_id: int | None = None) -> User | None:
        """Compte actif de l'organisation (pas un citoyen) dont un des deux numéros mobiles est celui-ci (numéros
        enregistrés en chiffres seuls). L'inscription citoyenne d'une personne ne bloque pas son compte de travail."""
        stmt = select(User).where(
            User.actif.is_(True),
            User.role_code != RoleCode.CITOYEN,
            or_(User.telephone == numero, User.telephone2 == numero),
        )
        if sauf_id is not None:
            stmt = stmt.where(User.id != sauf_id)
        return self.db.scalars(stmt.order_by(User.id).limit(1)).first()

    def count_active_with_role(self, role_code: str) -> int:
        return self.db.scalar(
            select(func.count()).select_from(User).where(User.role_code == role_code, User.actif.is_(True))
        ) or 0

    def add(self, user: User) -> User:
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user

    def save(self, user: User) -> User:
        self.db.commit()
        self.db.refresh(user)
        return user


class RoleRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, code: str) -> Role | None:
        return self.db.get(Role, code)

    def list(self) -> list[Role]:
        return list(self.db.scalars(select(Role)))

    def upsert_permission(self, code: str, libelle: str) -> Permission:
        perm = self.db.get(Permission, code)
        if perm is None:
            perm = Permission(code=code, libelle=libelle)
            self.db.add(perm)
        else:
            perm.libelle = libelle
        return perm

    def upsert_role(self, code: str, libelle: str, groupe: str, description: str, permissions: list[Permission]) -> Role:
        role = self.db.get(Role, code)
        if role is None:
            role = Role(code=code, libelle=libelle, groupe=groupe, description=description)
            self.db.add(role)
        role.libelle = libelle
        role.groupe = groupe
        role.description = description
        role.permissions = permissions
        return role

    def commit(self) -> None:
        self.db.commit()
