from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

# L4 (tâche C) : « reserve » = réserve de la wilaya (loi 24-04, art. 77 à 79) : nom et quantité libres, saisis par un
# compte de la wilaya, sans nomenclature officielle (aucune n'a été fournie) ; rien n'est prérempli.
TypeMoyen = Literal["vehicule", "engin", "materiel", "equipe", "medical", "reserve"]
EtatMoyen = Literal["disponible", "engage", "indisponible"]


class MoyenIn(BaseModel):
    designation: str = Field(min_length=2, max_length=120)
    type: TypeMoyen
    etat: EtatMoyen = "disponible"
    # 9 999 au plus pour un moyen de module, 999 999 pour une réserve (contrôlé par le service).
    quantite: int = Field(default=1, ge=1, le=999_999)


class MoyenUpdate(BaseModel):
    designation: str | None = Field(default=None, min_length=2, max_length=120)
    etat: EtatMoyen | None = None
    quantite: int | None = Field(default=None, ge=1, le=999_999)


class ControleIn(BaseModel):
    """L4 (tâche C) : contrôle d'un moyen (décret 19-59, art. 46 al. 3). Date vide : aujourd'hui. L'état constaté peut
    être indiqué en même temps (un moyen trouvé en panne devient indisponible)."""

    controle_le: date | None = None
    etat: EtatMoyen | None = None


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
    # L4 (tâche C) : dernier contrôle, échéance du prochain (vide si jamais contrôlé) et « à contrôler ».
    controle_le: date | None = None
    controle_echeance: date | None = None
    a_controler: bool = False

    @classmethod
    def of(cls, m, mois: int = 6, aujourd_hui: date | None = None) -> "MoyenOut":
        from app.modules.moyens.controle import a_controler, echeance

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
            controle_le=m.controle_le,
            controle_echeance=echeance(m.controle_le, mois),
            a_controler=a_controler(m.controle_le, mois, aujourd_hui),
        )
