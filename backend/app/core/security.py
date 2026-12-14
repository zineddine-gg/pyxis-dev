"""Hachage des mots de passe (bcrypt) et jetons d'accès (JWT)."""

from datetime import UTC, datetime, timedelta

import bcrypt
import jwt

from app.core.config import get_settings


def hash_password(password: str) -> str:
    rounds = get_settings().bcrypt_rounds
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds)).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user_id: int, role_code: str, version: int = 0) -> str:
    """Jeton de 8 h (ACCESS_TOKEN_MINUTES). Suite 4, tâche 29 : il porte la version des jetons du compte (« ver ») ;
    il est refusé dès que cette version a changé (mot de passe changé ou réinitialisé, compte banni)."""
    settings = get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "role": role_code,
        "ver": version,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    """Lève jwt.PyJWTError si le jeton est invalide ou expiré."""
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])


def invalider_jetons(user) -> None:
    """Suite 4, tâche 29 : rend invalides tous les jetons déjà donnés au compte (dans la transaction de l'appelant)."""
    user.version_jeton = (user.version_jeton or 0) + 1


def jeton_a_jour(payload: dict, user) -> bool:
    """Un jeton sans version (donné avant la suite 4) vaut la version 0."""
    try:
        return int(payload.get("ver", 0)) == (user.version_jeton or 0)
    except (TypeError, ValueError):
        return False
