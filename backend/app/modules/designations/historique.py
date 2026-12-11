"""Historique (OC-10 : D15 EQ02-351) : rôles datés par semestre, anciens plans et bilans.

Une personne apparaît avec le rôle qu'elle avait à l'époque : le nom et le libellé sont recopiés dans chaque
désignation, qui n'est jamais supprimée.

Périmètre de lecture : le SG voit son territoire ; le président de l'APC sa commune ; le wali sa wilaya et ses
communes ; l'administrateur sa wilaya et ses communes. Hors périmètre : rien (pas de refus qui révèle).
"""

from __future__ import annotations

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.modules.auth.models import User
from app.modules.designations.models import Designation, Periode
from app.modules.territoires.repository import TerritoireRepository
from app.modules.territoires.scope import wilaya_administree


ORDRE_ROLES = case((Designation.role_code == "directeur_module", 0), (Designation.role_code == "responsable_module", 1), else_=2)


def libelle_de(db: Session, compte_id: int | None, periode_id: int | None) -> str:
    """Rôle de l'époque d'un compte pour un semestre (quel que soit l'état de la désignation) ; vide à défaut."""
    if compte_id is None or periode_id is None:
        return ""
    return db.scalar(
        select(Designation.libelle).where(Designation.compte_id == compte_id, Designation.periode_id == periode_id)
        .order_by((Designation.etat.in_(("en_vigueur", "reconduite", "prevue"))).desc(), Designation.id.desc()).limit(1)
    ) or ""


def designations_de(db: Session, compte_id: int) -> list[Designation]:
    return list(db.scalars(
        select(Designation).join(Periode, Designation.periode_id == Periode.id)
        .where(Designation.compte_id == compte_id).order_by(Periode.debut.desc(), Designation.id.desc())
    ))


def perimetre(db: Session, lecteur: User) -> set[int]:
    """Territoires dont le lecteur lit l'historique."""
    if lecteur.territoire is None:
        return set()
    if lecteur.role_code == RoleCode.ADMIN:
        return wilaya_administree(db, lecteur)
    if lecteur.role_code == RoleCode.WALI:
        return TerritoireRepository(db).descendant_ids(lecteur.territoire)
    if lecteur.role_code in (RoleCode.SECRETAIRE_GENERAL, RoleCode.PRESIDENT_APC):
        return {lecteur.territoire_id}
    return set()


def du_perimetre(db: Session, lecteur: User, periode_id: int | None = None, module_id: int | None = None,
                 q: str | None = None, territoire_id: int | None = None,
                 compte_id: int | None = None) -> list[Designation]:
    territoires = perimetre(db, lecteur)
    if territoire_id is not None:
        territoires &= {territoire_id}
    if not territoires:
        return []
    stmt = (select(Designation).join(Periode, Designation.periode_id == Periode.id)
            .where(Designation.territoire_id.in_(territoires)))
    if periode_id is not None:
        stmt = stmt.where(Designation.periode_id == periode_id)
    if module_id is not None:
        stmt = stmt.where(Designation.module_id == module_id)
    # Par compte (écran des comptes de l'administrateur) : sûr même si le compte a été renommé depuis.
    if compte_id is not None:
        stmt = stmt.where(Designation.compte_id == compte_id)
    if q and q.strip():
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(func.lower(Designation.nom_complet).like(like), func.lower(Designation.libelle).like(like)))
    return list(db.scalars(stmt.order_by(Periode.debut.desc(), Designation.territoire_id, Designation.module_id,
                                         ORDRE_ROLES, Designation.id).limit(2000)))
