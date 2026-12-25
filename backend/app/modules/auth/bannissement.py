"""Compte banni : son adresse et ses numéros ne servent plus à en ouvrir un autre (25/12, décision du chef de projet).

Loi 25-11 (seulement le nécessaire) : on ne garde pas l'adresse ni le numéro en clair, mais leur empreinte (HMAC-SHA256
avec le secret du serveur), qui permet seulement de reconnaître la même valeur. Effacée à la réactivation du compte, et
à la fin de la durée de conservation des comptes inactifs. L'adresse IP n'est ni bloquée ni enregistrée ici (décision
du chef de projet : elle est partagée par beaucoup d'abonnés mobiles, et un bloqué ne pourrait plus appeler à l'aide).
"""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Iterable
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import PermissionDeniedError
from app.modules.auth.models import IdentifiantBanni, User

EMAIL, TELEPHONE = "email", "telephone"
_GMAIL = {"gmail.com", "googlemail.com"}


class IdentifiantBanniError(PermissionDeniedError):
    """Le message ne dit pas « banni » : il est lu par qui essaie un numéro, pas seulement par son propriétaire."""

    def __init__(self) -> None:
        super().__init__(
            "Cette adresse ou ce numéro ne peut pas être utilisé. Contactez l'administrateur de votre wilaya. "
            "Urgence : appelez le 14 ou le 1021."
        )


def normaliser_email(email: str) -> str:
    """« Nom.Prenom+2@gmail.com » et « nomprenom@gmail.com » arrivent dans la même boîte."""
    local, _, domaine = email.strip().lower().rpartition("@")
    local = local.split("+", 1)[0]
    if domaine in _GMAIL:
        local, domaine = local.replace(".", ""), "gmail.com"
    return f"{local}@{domaine}"


def normaliser_telephone(numero: str) -> str:
    """Derniers chiffres utiles : 0555…, 213555… et 00213555… sont le même numéro."""
    chiffres = "".join(c for c in numero if c.isdigit())
    return chiffres[-9:]


def empreinte(type_: str, valeur: str) -> str:
    normale = normaliser_email(valeur) if type_ == EMAIL else normaliser_telephone(valeur)
    cle = get_settings().jwt_secret.encode()
    return hmac.new(cle, f"banni:{type_}:{normale}".encode(), hashlib.sha256).hexdigest()


def _valeurs(email: str | None, telephones: Iterable[str | None]) -> set[tuple[str, str]]:
    valeurs = {(TELEPHONE, empreinte(TELEPHONE, t)) for t in telephones if t}
    if email:
        valeurs.add((EMAIL, empreinte(EMAIL, email)))
    return valeurs


def bloquer(db: Session, user: User) -> None:
    db.execute(delete(IdentifiantBanni).where(IdentifiantBanni.user_id == user.id))
    for type_, valeur in _valeurs(user.email, (user.telephone, user.telephone2)):
        db.add(IdentifiantBanni(user_id=user.id, type=type_, empreinte=valeur))
    db.flush()


def debloquer(db: Session, user: User) -> None:
    db.execute(delete(IdentifiantBanni).where(IdentifiantBanni.user_id == user.id))


def exiger_non_banni(db: Session, email: str | None = None, telephones: Iterable[str | None] = (),
                     sauf_user_id: int | None = None) -> None:
    empreintes = [e for _, e in _valeurs(email, telephones)]
    if not empreintes:
        return
    stmt = select(IdentifiantBanni.id).where(IdentifiantBanni.empreinte.in_(empreintes))
    if sauf_user_id is not None:
        stmt = stmt.where(IdentifiantBanni.user_id != sauf_user_id)
    if db.scalar(stmt.limit(1)) is not None:
        raise IdentifiantBanniError()


def purger_identifiants(db: Session, limite: datetime) -> int:
    return db.execute(delete(IdentifiantBanni).where(IdentifiantBanni.cree_le < limite)).rowcount or 0
