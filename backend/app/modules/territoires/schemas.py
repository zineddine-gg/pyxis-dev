from typing import Literal

from pydantic import BaseModel, Field

TypeTerritoire = Literal["national", "wilaya", "commune"]


class TerritoireIn(BaseModel):
    nom: str = Field(min_length=2, max_length=80)
    code: str | None = Field(default=None, max_length=10)
    type: TypeTerritoire = "commune"
    parent_id: int | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


class TerritoireUpdate(BaseModel):
    nom: str | None = Field(default=None, min_length=2, max_length=80)
    code: str | None = Field(default=None, max_length=10)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


class TerritoireOut(BaseModel):
    id: int
    code: str | None
    nom: str
    type: str
    parent_id: int | None
    parent_nom: str | None
    latitude: float | None
    longitude: float | None
    demo: bool

    @classmethod
    def of(cls, t) -> "TerritoireOut":
        return cls(
            id=t.id,
            code=t.code,
            nom=t.nom,
            type=t.type,
            parent_id=t.parent_id,
            parent_nom=t.parent.nom if t.parent else None,
            latitude=t.latitude,
            longitude=t.longitude,
            demo=bool(t.demo),
        )


class TerritoireRef(BaseModel):
    id: int
    nom: str
    niveau: str

    @classmethod
    def of(cls, t) -> "TerritoireRef":
        return cls(id=t.id, nom=t.nom, niveau=t.type)


class VoisinageIn(BaseModel):
    territoire_a_id: int
    territoire_b_id: int


class VoisinageOut(BaseModel):
    id: int
    niveau: str
    territoire_a: TerritoireRef
    territoire_b: TerritoireRef

    @classmethod
    def of(cls, v) -> "VoisinageOut":
        return cls(
            id=v.id,
            niveau=v.territoire_a.type,
            territoire_a=TerritoireRef.of(v.territoire_a),
            territoire_b=TerritoireRef.of(v.territoire_b),
        )
