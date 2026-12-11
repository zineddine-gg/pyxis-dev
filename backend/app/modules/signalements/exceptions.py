from app.core.exceptions import ConflictError, NotFoundError


class SignalementNotFound(NotFoundError):
    def __init__(self) -> None:
        super().__init__("Signalement introuvable.")


class AlreadyDecided(ConflictError):
    def __init__(self) -> None:
        super().__init__("Ce signalement a déjà été traité.")


class PhotoNotFound(NotFoundError):
    def __init__(self) -> None:
        super().__init__("Aucune photo pour ce signalement.")
