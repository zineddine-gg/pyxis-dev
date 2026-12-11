"""Accès aux territoires : hiérarchie, voisinage et commune la plus proche d'une position."""

from __future__ import annotations

from math import asin, cos, radians, sin, sqrt

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.modules.territoires.models import Territoire, Voisinage


def _distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    dlat, dlng = radians(lat2 - lat1), radians(lng2 - lng1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlng / 2) ** 2
    return 2 * 6371 * asin(sqrt(a))


def distance_km(a: Territoire, b: Territoire) -> float:
    """Distance entre les centres de deux territoires (infinie si l'un n'a pas de coordonnées)."""
    if None in (a.latitude, a.longitude, b.latitude, b.longitude):
        return float("inf")
    return _distance_km(a.latitude, a.longitude, b.latitude, b.longitude)


class TerritoireRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, territoire_id: int) -> Territoire | None:
        return self.db.get(Territoire, territoire_id)

    def find(self, nom: str, type_: str) -> Territoire | None:
        return self.db.scalar(
            select(Territoire).where(func.lower(Territoire.nom) == nom.lower(), Territoire.type == type_)
        )

    def by_code(self, code: str, type_: str) -> Territoire | None:
        return self.db.scalar(select(Territoire).where(Territoire.code == code, Territoire.type == type_))

    def national(self) -> Territoire | None:
        return self.db.scalar(select(Territoire).where(Territoire.type == "national").order_by(Territoire.id))

    def list(self, type_: str | None = None, parent_id: int | None = None) -> list[Territoire]:
        """Territoires en service (les territoires retirés restent en base, hors des listes)."""
        stmt = select(Territoire).where(Territoire.actif.is_(True))
        if type_:
            stmt = stmt.where(Territoire.type == type_)
        if parent_id is not None:
            stmt = stmt.where(Territoire.parent_id == parent_id)
        return list(self.db.scalars(stmt.order_by(Territoire.type, Territoire.nom)))

    def children(self, territoire_id: int) -> list[Territoire]:
        return list(self.db.scalars(select(Territoire).where(Territoire.parent_id == territoire_id)))

    def descendant_ids(self, territoire: Territoire) -> set[int]:
        """Le territoire et tout ce qu'il contient (wilaya → ses communes, national → tout)."""
        ids, frontier = {territoire.id}, [territoire.id]
        while frontier:
            rows = self.db.scalars(select(Territoire.id).where(Territoire.parent_id.in_(frontier)))
            frontier = [i for i in rows if i not in ids]
            ids.update(frontier)
        return ids

    def ancestors(self, territoire: Territoire) -> list[Territoire]:
        result, current = [], territoire.parent
        while current is not None:
            result.append(current)
            current = current.parent
        return result

    def contains(self, outer: Territoire, inner: Territoire) -> bool:
        return inner.id == outer.id or outer.id in {a.id for a in self.ancestors(inner)}

    def wilaya_of(self, territoire: Territoire) -> Territoire | None:
        if territoire.type == "wilaya":
            return territoire
        return next((a for a in self.ancestors(territoire) if a.type == "wilaya"), None)

    def chef_lieu(self, wilaya: Territoire) -> Territoire | None:
        """Commune chef-lieu : celle qui porte le nom de la wilaya, sinon la première commune."""
        communes = self.list("commune", parent_id=wilaya.id)
        return next((c for c in communes if c.nom.lower() == wilaya.nom.lower()), communes[0] if communes else None)

    def nearest_commune(self, latitude: float, longitude: float) -> Territoire | None:
        """Repli sans PostGIS : la commune dont le centre est le plus proche de la position."""
        communes = [c for c in self.list("commune") if c.latitude is not None and c.longitude is not None]
        if not communes:
            return None
        return min(communes, key=lambda c: _distance_km(latitude, longitude, c.latitude, c.longitude))

    # ------------------------------------------------------------------ voisinage

    def neighbours(self, territoire_id: int) -> list[Territoire]:
        rows = self.db.scalars(
            select(Voisinage).where(
                or_(Voisinage.territoire_a_id == territoire_id, Voisinage.territoire_b_id == territoire_id)
            )
        )
        return [v.territoire_b if v.territoire_a_id == territoire_id else v.territoire_a for v in rows]

    def list_voisinages(self) -> list[Voisinage]:
        return list(self.db.scalars(select(Voisinage).order_by(Voisinage.territoire_a_id, Voisinage.territoire_b_id)))

    def get_voisinage(self, voisinage_id: int) -> Voisinage | None:
        return self.db.get(Voisinage, voisinage_id)

    def find_voisinage(self, a_id: int, b_id: int) -> Voisinage | None:
        low, high = sorted((a_id, b_id))
        return self.db.scalar(
            select(Voisinage).where(Voisinage.territoire_a_id == low, Voisinage.territoire_b_id == high)
        )

    def add_voisinage(self, a_id: int, b_id: int) -> Voisinage:
        low, high = sorted((a_id, b_id))
        voisinage = Voisinage(territoire_a_id=low, territoire_b_id=high)
        self.db.add(voisinage)
        self.db.flush()
        return voisinage

    def delete_voisinage(self, voisinage: Voisinage) -> None:
        self.db.delete(voisinage)
        self.db.flush()

    def add(self, territoire: Territoire) -> Territoire:
        self.db.add(territoire)
        self.db.flush()
        return territoire
