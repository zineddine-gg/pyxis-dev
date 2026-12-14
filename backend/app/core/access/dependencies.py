"""Contrôle d'accès côté serveur : utilisateur courant et vérification des permissions (B3)."""

from collections.abc import Callable

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.access.permissions import PERMISSIONS_DELEGUEES, Perm, RoleCode
from app.core.database import get_db
from app.core.exceptions import AuthenticationError, PermissionDeniedError
from app.core.security import decode_access_token, jeton_a_jour
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository

_bearer = HTTPBearer(auto_error=False)
MESSAGE_JETON_REVOQUE = "Votre mot de passe a changé ou votre compte a été suspendu : reconnectez-vous."


def get_own_account(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    """Compte connecté, quel que soit son rôle : sert seulement à lire son propre profil (GET /api/auth/me)."""
    if credentials is None:
        raise AuthenticationError("Authentification requise.")
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise AuthenticationError("Session invalide ou expirée, reconnectez-vous.") from None

    user = UserRepository(db).get(user_id)
    if user is None or not user.actif:
        raise AuthenticationError("Compte introuvable ou désactivé.")
    if not jeton_a_jour(payload, user):
        # Suite 4, tâche 29 : mot de passe changé ou réinitialisé, ou compte banni depuis que ce jeton a été donné.
        raise AuthenticationError(MESSAGE_JETON_REVOQUE)
    # Suite 4, tâche 30 (TESTS_DE_CHARGE.md, § 6 et § 7, point 2) : rendre la connexion à la base avant la route.
    # Le contrôle du compte et la route passent chacun par un fil d'exécution ; garder la connexion entre les deux
    # bloquait le serveur quand tous les fils attendaient une connexion. Rien n'est écrit à ce stade : cette
    # validation ne fait que finir la lecture, et le compte reste chargé (expire_on_commit=False).
    db.commit()
    return user


MESSAGE_SANS_ROLE = "Compte sans rôle : vous recevrez vos accès quand vous serez désigné. Seul votre profil est consultable."


def get_current_user(user: User = Depends(get_own_account)) -> User:
    """Compte connecté qui a un rôle. Un compte sans rôle (D9) n'ouvre que son profil : tout le reste lui est refusé."""
    if user.role_code == RoleCode.SANS_ROLE:
        raise PermissionDeniedError(MESSAGE_SANS_ROLE)
    return user


def require_permission_ou_preparation(*perms: Perm) -> Callable[..., User]:
    """Permission du rôle, ou désignation prévue de directeur pour le prochain semestre (droits de préparation, OC-10) :
    la personne désignée directeur avant l'échéance compose son équipe et remplit la fiche de son module, même si son
    compte est encore sans rôle. Un compte sans rôle sans désignation prévue reçoit 403 comme ailleurs. Le contrôle fin
    (bonne unité, bonne fiche, bon semestre) reste dans les services."""

    def checker(user: User = Depends(get_own_account), db: Session = Depends(get_db)) -> User:
        if user.role_code != RoleCode.SANS_ROLE and any(user.has_permission(p) for p in perms):
            return user
        from app.modules.designations.service import DesignationService

        if DesignationService(db).directeur_prevu(user) is not None:
            return user
        if user.role_code == RoleCode.SANS_ROLE:
            raise PermissionDeniedError(MESSAGE_SANS_ROLE)
        raise PermissionDeniedError("Accès refusé : votre rôle ne permet pas cette action.")

    return checker


def require_permission(*perms: Perm) -> Callable[..., User]:
    """Dépendance FastAPI : l'utilisateur doit posséder au moins une des permissions.

    L2 (11/12) : le représentant en cours du wali ou du président de l'APC (décret 19-59, art. 29 et 36) reçoit aussi
    les droits de conduite de la crise (`PERMISSIONS_DELEGUEES`), pendant la délégation seulement. Le service vérifie
    ensuite que le plan, la demande ou l'évacuation est bien sur le territoire délégué (`conduit_crise`)."""
    delegables = [p for p in perms if p in PERMISSIONS_DELEGUEES]

    def checker(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
        if any(user.has_permission(p) for p in perms):
            return user
        if delegables:
            from app.modules.plans.destinataires import delegation_de

            if delegation_de(db, user) is not None:
                return user
        raise PermissionDeniedError("Accès refusé : votre rôle ne permet pas cette action.")

    return checker
