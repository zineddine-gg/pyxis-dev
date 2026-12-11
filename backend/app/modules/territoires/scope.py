"""Territoire couvert par un compte : sa commune, ou sa wilaya et ses communes, ou tout le pays."""

from sqlalchemy.orm import Session

from app.modules.auth.models import User
from app.modules.territoires.repository import TerritoireRepository


def territoires_couverts(db: Session, user: User) -> set[int]:
    if user.territoire is None:
        return set()
    return TerritoireRepository(db).descendant_ids(user.territoire)


def wilaya_administree(db: Session, admin: User) -> set[int]:
    """Périmètre d'un administrateur : sa wilaya et ses communes. Sans wilaya, il ne gère rien."""
    if admin.territoire is None or admin.territoire.type != "wilaya":
        return set()
    return TerritoireRepository(db).descendant_ids(admin.territoire)


def territoires_concernes(db: Session, user: User) -> set[int]:
    """Couverts, plus les niveaux supérieurs : un plan de wilaya ou national concerne aussi la commune."""
    if user.territoire is None:
        return set()
    repo = TerritoireRepository(db)
    return repo.descendant_ids(user.territoire) | {t.id for t in repo.ancestors(user.territoire)}
