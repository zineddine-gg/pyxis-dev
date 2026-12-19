"""Objets échangés avec l'API pour les comptes et les rôles."""

import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, ValidationInfo, field_validator

from app.core.access.permissions import RoleCode
from app.modules.organismes.autorites import libelle_pcf, titre_autorite

# Numéro algérien : 0 + 5/6/7 + 8 chiffres.
_PHONE = re.compile(r"^0[567]\d{8}$")


def _clean_phone(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    digits = re.sub(r"\D", "", value)
    if not _PHONE.match(digits):
        raise ValueError("Numéro de téléphone invalide (ex. 0555 12 34 56).")
    return digits


def _clean_phone_du_role(value: str | None, info: ValidationInfo) -> str | None:
    """Compte sans rôle (D9) : le service contrôle le fixe et les deux mobiles, avec un message qui nomme le numéro
    en cause ; pour les autres rôles, le contrôle d'avant."""
    if info.data.get("role_code") == RoleCode.SANS_ROLE:
        return value
    return _clean_phone(value)


def _clean_phone_si_role_donne(value: str | None, info: ValidationInfo) -> str | None:
    """Modification : sans rôle envoyé, le rôle est celui du compte, connu du service seulement ; le numéro reste tel
    quel et le service applique le contrôle de ce rôle (compte sans rôle : celui du D9, sinon celui d'avant)."""
    if info.data.get("role_code") is None:
        return value
    return _clean_phone_du_role(value, info)


class RegisterIn(BaseModel):
    nom_complet: str = Field(min_length=2, max_length=120)
    email: EmailStr
    telephone: str | None = None
    mot_de_passe: str = Field(min_length=8, max_length=72)
    # Seul le rôle citoyen est accepté à l'inscription ; « agriculteur » (sprint 1) devient citoyen.
    role: str = RoleCode.CITOYEN
    # Commune de résidence : pour recevoir les consignes quand elle est en plan ou en alerte. Suite 11, tâche 83 :
    # obligatoire à l'inscription, comme le téléphone (refus 422 en français et en arabe dans le service).
    commune_id: int | None = None
    # Suite 4, tâche 27 (loi 25-11) : les deux cases de la page d'inscription, à cocher toutes les deux ;
    # le service refuse l'inscription sans elles et garde la date de l'accord.
    notice_lue: bool = False
    majeur_ou_accord: bool = False

    _phone = field_validator("telephone")(_clean_phone)


class LoginIn(BaseModel):
    email: EmailStr
    mot_de_passe: str = Field(min_length=1, max_length=72)


class PermissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    libelle: str


class RoleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    libelle: str
    groupe: str
    description: str
    permissions: list[PermissionOut]


class UserOut(BaseModel):
    id: int
    nom_complet: str
    email: str
    telephone: str | None
    telephone2: str | None
    # Sprint 6 (D9) : numéro fixe et profil (« responsable » ou « agent ») d'un compte créé sans rôle.
    telephone_fixe: str | None = None
    profil: str | None = None
    role_code: str
    role_libelle: str
    role_groupe: str
    organisme_id: int | None
    organisme_nom: str | None
    module_id: int | None
    module_numero: int | None
    module_nom: str | None
    territoire_id: int | None
    territoire_nom: str | None
    territoire_niveau: str | None
    disponible: bool
    actif: bool
    permissions: list[str]
    cree_le: datetime
    # Vrai titre de l'autorité du module au niveau du compte (« Directeur de la Santé et de la Population ») ;
    # pour un directeur de module, avec sa fonction : « … — PCF du module 3 ».
    module_autorite: str = ""
    libelle_pcf: str = ""

    @classmethod
    def of(cls, user) -> "UserOut":
        numero = user.module.numero if user.module else None
        niveau = user.territoire.type if user.territoire else None
        return cls(
            id=user.id,
            nom_complet=user.nom_complet,
            email=user.email,
            telephone=user.telephone,
            telephone2=user.telephone2,
            telephone_fixe=user.telephone_fixe,
            profil=user.profil,
            role_code=user.role_code,
            role_libelle=user.role.libelle,
            role_groupe=user.role.groupe,
            organisme_id=user.organisme_id,
            organisme_nom=user.organisme.nom if user.organisme else None,
            module_id=user.module_id,
            module_numero=user.module.numero if user.module else None,
            module_nom=user.module.nom if user.module else None,
            territoire_id=user.territoire_id,
            territoire_nom=user.territoire.nom if user.territoire else None,
            territoire_niveau=user.territoire.type if user.territoire else None,
            disponible=bool(user.disponible),
            actif=user.actif,
            permissions=user.permissions,
            cree_le=user.cree_le,
            module_autorite=titre_autorite(numero, niveau),
            libelle_pcf=libelle_pcf(numero, niveau) if user.role_code == RoleCode.DIRECTEUR_MODULE else "",
        )


class MoiOut(UserOut):
    """Son propre profil (GET /api/auth/me), avec sa désignation (OC-10) : la page d'attente d'un compte sans rôle y
    lit sa désignation prévue, le menu y lit les droits de préparation d'un directeur désigné d'avance."""

    periode_en_cours: dict | None = None
    designation: dict | None = None
    designation_prochaine: dict | None = None
    role_preparation: str | None = None
    permissions_preparation: list[str] = []
    # L2 : délégation en cours dont le compte est le représentant (wali ou P/APC), et droits de crise qu'elle donne.
    delegation: dict | None = None
    permissions_delegation: list[str] = []


class JetonOut(BaseModel):
    """Suite 4, tâche 29 : nouveau jeton après un changement de son propre mot de passe (les anciens sont refusés)."""

    access_token: str
    token_type: str = "bearer"


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    utilisateur: UserOut


class UserCreateIn(BaseModel):
    nom_complet: str = Field(min_length=2, max_length=120)
    email: EmailStr
    # Avant les numéros : leur contrôle dépend du rôle (compte sans rôle, D9).
    role_code: RoleCode
    # Compte sans rôle : telephone = mobile 1, telephone2 = mobile 2, plus le fixe pour le profil « responsable ».
    telephone: str | None = Field(default=None, max_length=40)
    telephone2: str | None = Field(default=None, max_length=40)
    telephone_fixe: str | None = Field(default=None, max_length=40)
    profil: str | None = Field(default=None, max_length=20)
    mot_de_passe: str = Field(min_length=8, max_length=72)
    module_id: int | None = None
    territoire_id: int | None = None
    organisme_id: int | None = None

    _phone = field_validator("telephone", "telephone2")(_clean_phone_du_role)


class UserUpdateIn(BaseModel):
    nom_complet: str | None = Field(default=None, min_length=2, max_length=120)
    email: EmailStr | None = None
    role_code: RoleCode | None = None
    telephone: str | None = Field(default=None, max_length=40)
    telephone2: str | None = Field(default=None, max_length=40)
    telephone_fixe: str | None = Field(default=None, max_length=40)
    profil: str | None = Field(default=None, max_length=20)
    module_id: int | None = None
    territoire_id: int | None = None
    organisme_id: int | None = None
    actif: bool | None = None
    mot_de_passe: str | None = Field(default=None, min_length=8, max_length=72)

    _phone = field_validator("telephone", "telephone2")(_clean_phone_si_role_donne)


def nettoyer_telephone(value: str | None) -> str | None:
    """Contrôle d'avant (autres rôles que « sans rôle ») appliqué par le service : chiffres seuls, mobile valide."""
    return _clean_phone(value)


class MonMotDePasseIn(BaseModel):
    """Chacun change son propre mot de passe : l'ancien est exigé."""

    actuel: str = Field(min_length=1, max_length=72)
    nouveau: str = Field(min_length=8, max_length=72)


class MesTelephonesIn(BaseModel):
    """Chaque compte renseigne ses deux numéros joignables en cas d'urgence."""

    telephone: str | None = None
    telephone2: str | None = None

    _phone = field_validator("telephone", "telephone2")(_clean_phone)


class MaCommuneIn(BaseModel):
    commune_id: int | None = None
