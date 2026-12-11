from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

TypeMoyen = Literal["vehicule", "engin", "materiel", "equipe", "medical"]
EtatMoyen = Literal["disponible", "engage", "indisponible"]


class MoyenIn(BaseModel):
    designation: str = Field(min_length=2, max_length=120)
    type: TypeMoyen
    etat: EtatMoyen = "disponible"
    quantite: int = Field(default=1, ge=1, le=9999)


class MoyenUpdate(BaseModel):
    designation: str | None = Field(default=None, min_length=2, max_length=120)
    etat: EtatMoyen | None = None
    quantite: int | None = Field(default=None, ge=1, le=9999)


class MoyenOut(BaseModel):
    id: int
    designation: str
    type: str
    organisme_id: int
    organisme_nom: str
    module_numero: int | None
    commune: str
    territoire_id: int | None
    etat: str
    quantite: int
    modifie_le: datetime

    @classmethod
    def of(cls, m) -> "MoyenOut":
        module = m.organisme.module_ref
        return cls(
            id=m.id,
            designation=m.designation,
            type=m.type,
            organisme_id=m.organisme_id,
            organisme_nom=m.organisme.nom,
            module_numero=module.numero if module else None,
            commune=m.territoire.nom if m.territoire else m.commune,
            territoire_id=m.territoire_id,
            etat=m.etat,
            quantite=m.quantite or 1,
            modifie_le=m.modifie_le,
        )
