"""Routes HTTP : authentification, profil, comptes (administration) et rôles."""

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_current_user, get_own_account, require_permission
from app.core.access.permissions import Perm, RoleCode
from app.core.database import get_db
from app.core.securite_http import adresse_client
from app.modules.auth.exceptions import InvalidCredentials
from app.core.pagination import Page
from app.modules.auth.models import User
from app.modules.auth.schemas import (
    JetonOut,
    LoginIn,
    MaCommuneIn,
    MesTelephonesIn,
    MoiOut,
    MonMotDePasseIn,
    RegisterIn,
    RoleOut,
    TokenOut,
    UserCreateIn,
    UserOut,
    UserUpdateIn,
)
from app.modules.auth.service import AuthService, ProfilService, RoleService, UserAdminService

auth_router = APIRouter(prefix="/api/auth", tags=["Authentification"])
users_router = APIRouter(prefix="/api/utilisateurs", tags=["Comptes"])
roles_router = APIRouter(prefix="/api/roles", tags=["Rôles"])
agents_router = APIRouter(prefix="/api/agents", tags=["Agents"])


class DisponibiliteIn(BaseModel):
    disponible: bool


@auth_router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def register(data: RegisterIn, db: Session = Depends(get_db)) -> TokenOut:
    user, token = AuthService(db).register(data)
    return TokenOut(access_token=token, utilisateur=UserOut.of(user))


@auth_router.post("/login", response_model=TokenOut)
def login(data: LoginIn, request: Request, db: Session = Depends(get_db)) -> TokenOut:
    # Tâche 21 : au-delà de la limite d'échecs (e-mail ou adresse IP), 429 avant même de lire le mot de passe.
    limite = request.app.state.limite_connexions
    ip = adresse_client(request)
    limite.verifier(data.email, ip)
    try:
        user, token = AuthService(db).login(data.email, data.mot_de_passe)
    except InvalidCredentials:
        limite.echec(data.email, ip)
        raise
    limite.reussite(data.email)
    return TokenOut(access_token=token, utilisateur=UserOut.of(user))


@auth_router.get("/me", response_model=MoiOut)
def me(db: Session = Depends(get_db), user: User = Depends(get_own_account)) -> MoiOut:
    """Son propre profil : route ouverte à un compte sans rôle (D9), en attente de désignation. OC-10 : avec sa
    désignation en cours, sa désignation prévue et ses droits de préparation (directeur désigné d'avance)."""
    from app.core.access.permissions import PERMISSIONS_PREPARATION
    from app.modules.designations.schemas import DesignationOut, PeriodeOut
    from app.modules.designations.service import DesignationService

    from app.core.access.permissions import PERMISSIONS_DELEGUEES
    from app.modules.delegations.schemas import DelegationOut
    from app.modules.plans.destinataires import delegation_de

    service = DesignationService(db)
    active, prevue, prepare = service.active_de(user.id), service.prevue_de(user.id), service.directeur_prevu(user)
    # L2 : représentant en cours du wali ou du P/APC : délégation et droits de crise qu'elle donne (le front ouvre les
    # écrans de conduite de la crise pendant la délégation seulement).
    delegation = delegation_de(db, user) if user.role_code != RoleCode.SANS_ROLE else None
    return MoiOut(
        **UserOut.of(user).model_dump(),
        periode_en_cours=PeriodeOut.of(service.en_cours()).model_dump(mode="json"),
        designation=DesignationOut.of(active).model_dump(mode="json") if active else None,
        designation_prochaine=DesignationOut.of(prevue).model_dump(mode="json") if prevue else None,
        role_preparation="directeur_module" if prepare else None,
        permissions_preparation=[p.value for p in PERMISSIONS_PREPARATION] if prepare else [],
        delegation=DelegationOut.of(delegation).model_dump(mode="json") if delegation else None,
        permissions_delegation=sorted(p.value for p in PERMISSIONS_DELEGUEES) if delegation else [],
    )


@auth_router.patch("/me/commune", response_model=UserOut)
def set_my_commune(data: MaCommuneIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> UserOut:
    """Le citoyen indique sa commune pour recevoir les consignes quand elle est en plan ou en alerte."""
    return UserOut.of(ProfilService(db).set_commune(user, data.commune_id))


@auth_router.patch("/me/mot-de-passe", response_model=JetonOut)
def set_my_password(
    data: MonMotDePasseIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> JetonOut:
    """Chacun change son propre mot de passe, avec l'ancien. Suite 4, tâche 29 : tous les jetons déjà donnés sont
    refusés ensuite ; la réponse porte le nouveau jeton de la session en cours."""
    return JetonOut(access_token=ProfilService(db).changer_mot_de_passe(user, data.actuel, data.nouveau))


@auth_router.patch("/me/telephones", response_model=UserOut)
def set_my_phones(data: MesTelephonesIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> UserOut:
    """Deux numéros d'urgence pour chaque compte (agents, PCO, PCF, autorités…)."""
    return UserOut.of(ProfilService(db).set_telephones(user, data.telephone, data.telephone2))


@agents_router.patch("/moi/disponibilite", response_model=UserOut)
def set_availability(
    data: DisponibiliteIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.AGENT_TACHES)),
) -> UserOut:
    return UserOut.of(ProfilService(db).set_disponibilite(user, data.disponible))


@users_router.get("", response_model=list[UserOut])
def list_users(
    q: str | None = None,
    role: str | None = None,
    actif: bool | None = None,
    organisme_id: int | None = None,
    page: Page = Depends(),
    db: Session = Depends(get_db),
    acting: User = Depends(require_permission(Perm.COMPTE_GERER)),
) -> list[UserOut]:
    return [
        UserOut.of(u)
        for u in UserAdminService(db).list(q, role, actif, organisme_id, acting, page.limit, page.offset)
    ]


@users_router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    data: UserCreateIn,
    db: Session = Depends(get_db),
    acting: User = Depends(require_permission(Perm.COMPTE_GERER)),
) -> UserOut:
    return UserOut.of(UserAdminService(db).create(data, acting))


@users_router.get("/{user_id}", response_model=UserOut)
def get_user(
    user_id: int,
    db: Session = Depends(get_db),
    acting: User = Depends(require_permission(Perm.COMPTE_GERER)),
) -> UserOut:
    return UserOut.of(UserAdminService(db).get(user_id, acting))


@users_router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    data: UserUpdateIn,
    db: Session = Depends(get_db),
    acting: User = Depends(require_permission(Perm.COMPTE_GERER)),
) -> UserOut:
    return UserOut.of(UserAdminService(db).update(user_id, data, acting))


@roles_router.get("", response_model=list[RoleOut])
def list_roles(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission(Perm.ROLE_LIRE, Perm.COMPTE_GERER)),
) -> list[RoleOut]:
    return [RoleOut.model_validate(r) for r in RoleService(db).list()]
