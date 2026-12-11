"""Erreurs métier levées par les services, traduites en réponses HTTP en un seul endroit."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class DomainError(Exception):
    status_code = 400

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class AuthenticationError(DomainError):
    status_code = 401


class PermissionDeniedError(DomainError):
    status_code = 403


class NotFoundError(DomainError):
    status_code = 404


class ConflictError(DomainError):
    status_code = 409


class BusinessRuleError(DomainError):
    status_code = 422


class MotifRequisError(DomainError):
    """Décision de la chaîne ORSEC sans motif (hors de contrôle, refus, levée) : 400 selon l'OC-04."""

    status_code = 400

    def __init__(self, message: str = "Le motif est obligatoire."):
        super().__init__(message)


def exiger_motif(motif: str | None, minimum: int = 5) -> str:
    texte = (motif or "").strip()
    if len(texte) < minimum:
        raise MotifRequisError(f"Le motif est obligatoire ({minimum} caractères au moins).")
    return texte


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def _domain_error(_: Request, exc: DomainError) -> JSONResponse:
        headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None
        return JSONResponse({"detail": exc.message}, status_code=exc.status_code, headers=headers)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Un message lisible en tête, le détail complet ensuite pour le débogage.
        errors = exc.errors()
        first = errors[0] if errors else {}
        field = ".".join(str(p) for p in first.get("loc", [])[1:])
        message = str(first.get("msg", "Données invalides.")).removeprefix("Value error, ")
        return JSONResponse(
            {"detail": f"{field} : {message}" if field else message, "errors": jsonable(errors)},
            status_code=422,
        )


def jsonable(errors: list) -> list:
    return [{k: v for k, v in e.items() if k in ("loc", "msg", "type")} for e in errors]
