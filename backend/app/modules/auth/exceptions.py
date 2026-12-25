from app.core.exceptions import (
    AuthenticationError,
    BusinessRuleError,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
)


class InvalidCredentials(AuthenticationError):
    def __init__(self) -> None:
        super().__init__("Adresse e-mail ou mot de passe incorrect.")


class AccountDisabled(PermissionDeniedError):
    def __init__(self) -> None:
        super().__init__(
            "Ce compte a été désactivé. Contactez un administrateur. Urgence : appelez le 14 ou le 1021."
        )


class EmailAlreadyUsed(ConflictError):
    def __init__(self) -> None:
        super().__init__("Un compte existe déjà avec cette adresse e-mail.")


class RoleNotAllowed(PermissionDeniedError):
    def __init__(self) -> None:
        super().__init__("Ce rôle ne peut pas être choisi à l'inscription.")


class UserNotFound(NotFoundError):
    def __init__(self) -> None:
        super().__init__("Compte introuvable.")


class UnknownRole(NotFoundError):
    def __init__(self) -> None:
        super().__init__("Rôle inconnu.")


class LastAdminProtected(BusinessRuleError):
    def __init__(self) -> None:
        super().__init__("Impossible : il doit rester au moins un administrateur actif.")


class SelfDeactivationForbidden(BusinessRuleError):
    def __init__(self) -> None:
        super().__init__("Vous ne pouvez pas désactiver votre propre compte.")
