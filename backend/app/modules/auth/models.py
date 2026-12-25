"""Modèle de données des comptes, des rôles, des permissions et des rattachements (module, territoire)."""

from datetime import UTC, datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Table, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.organismes.models import Module, Organisme
from app.modules.territoires.models import Territoire


def _now() -> datetime:
    return datetime.now(UTC)


role_permissions = Table(
    "role_permissions",
    Base.metadata,
    Column("role_code", ForeignKey("roles.code", ondelete="CASCADE"), primary_key=True),
    Column("permission_code", ForeignKey("permissions.code", ondelete="CASCADE"), primary_key=True),
)


class Permission(Base):
    __tablename__ = "permissions"

    code: Mapped[str] = mapped_column(String(64), primary_key=True)
    # Suite 3, tâche 22 : 255 (160 coupait le libellé de exercice:avis, 210 caractères, sur PostgreSQL).
    libelle: Mapped[str] = mapped_column(String(255))


class Role(Base):
    __tablename__ = "roles"

    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    libelle: Mapped[str] = mapped_column(String(80))
    groupe: Mapped[str] = mapped_column(String(60), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    permissions: Mapped[list[Permission]] = relationship(secondary=role_permissions, lazy="selectin")


class User(Base):
    __tablename__ = "utilisateurs"

    id: Mapped[int] = mapped_column(primary_key=True)
    nom_complet: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    telephone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # Second numéro, joignable en cas d'urgence (sprint 3) : exigé pour les rôles de la chaîne.
    telephone2: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # Sprint 6 (D9) : numéro fixe (9 chiffres, indicatif de la wilaya) des futurs directeurs et suppléants, et profil
    # choisi par l'administrateur pour un compte créé sans rôle : « responsable » ou « agent ».
    telephone_fixe: Mapped[str | None] = mapped_column(String(20), nullable=True)
    profil: Mapped[str | None] = mapped_column(String(16), nullable=True)
    mot_de_passe_hash: Mapped[str] = mapped_column(String(100))
    role_code: Mapped[str] = mapped_column(ForeignKey("roles.code"), index=True)
    organisme_id: Mapped[int | None] = mapped_column(ForeignKey("organismes.id"), nullable=True, index=True)
    territoire_id: Mapped[int | None] = mapped_column(ForeignKey("territoires.id"), nullable=True)
    # OC-04 : module d'intervention (agents, responsables, directeurs) et disponibilité des agents.
    module_id: Mapped[int | None] = mapped_column(ForeignKey("modules.id"), nullable=True, index=True)
    disponible: Mapped[bool] = mapped_column(Boolean, default=False)
    actif: Mapped[bool] = mapped_column(Boolean, default=True)
    # Suite 4, tâche 29 : version des jetons. Elle augmente quand le mot de passe change (par la personne ou par
    # l'administrateur) et au bannissement : les jetons déjà donnés, qui portent l'ancienne version, sont refusés.
    version_jeton: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    modifie_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)
    # Suite 4, tâche 27 (loi 25-11) : date à laquelle la personne a coché, à l'inscription, « J'ai lu la
    # notice » et « J'ai 18 ans ou plus, ou l'accord de mon représentant légal » ; vide pour un compte créé par
    # l'administrateur. Dernière connexion : sert à la durée de conservation des comptes inactifs (art. 9 e).
    consentement_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    derniere_connexion_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Compte effacé (anonymisé) à sa demande ou après la durée d'inactivité : il ne garde plus de donnée personnelle.
    anonymise_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    role: Mapped[Role] = relationship(lazy="joined")
    organisme: Mapped[Organisme | None] = relationship(lazy="joined")
    territoire: Mapped[Territoire | None] = relationship(lazy="joined")
    module: Mapped[Module | None] = relationship(lazy="joined")

    @property
    def permissions(self) -> list[str]:
        return sorted(p.code for p in self.role.permissions)

    def has_permission(self, code: str) -> bool:
        return any(p.code == code for p in self.role.permissions)


class IdentifiantBanni(Base):
    """Empreinte de l'adresse ou d'un numéro d'un compte banni (auth/bannissement.py) ; jamais la valeur en clair."""

    __tablename__ = "identifiants_bannis"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(12))
    empreinte: Mapped[str] = mapped_column(String(64), index=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
