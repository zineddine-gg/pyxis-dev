"""Schémas du programme annuel des exercices (L6, décret 19-59, art. 47)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.exercices.models import MOTIFS_ANNULATION, PRECISION_MAX, STATUTS_EXERCICE, ExerciceProgramme

MotifAnnulation = Literal["crise_reelle", "meteo", "moyens", "report", "autre"]


class ExerciceIn(BaseModel):
    date_prevue: date
    type_code: str = Field(min_length=1, max_length=4)


class AnnulationIn(BaseModel):
    motif: MotifAnnulation
    precision: str = Field(default="", max_length=PRECISION_MAX)


class LancementIn(BaseModel):
    gravite: Literal["normale", "critique"] | None = None


class ExerciceOut(BaseModel):
    id: int
    territoire_id: int
    territoire_nom: str
    territoire_niveau: str
    annee: int
    date_prevue: date
    type_code: str
    type_libelle: str
    statut: Literal["prevu", "lance", "annule"]
    statut_libelle: str
    cree_par: str
    cree_le: datetime
    plan_id: int | None
    plan_reference: str | None
    plan_actif: bool
    lance_le: datetime | None
    annule_le: datetime | None
    annule_par: str | None
    motif_annulation: str | None
    motif_annulation_libelle: str | None
    precision_annulation: str
    rappel_le: datetime | None

    @classmethod
    def of(cls, e: ExerciceProgramme) -> "ExerciceOut":
        return cls(
            id=e.id,
            territoire_id=e.territoire_id,
            territoire_nom=e.territoire.nom,
            territoire_niveau=e.territoire.type,
            annee=e.annee,
            date_prevue=e.date_prevue,
            type_code=e.type_code,
            type_libelle=e.type_ref.libelle,
            statut=e.statut,
            statut_libelle=STATUTS_EXERCICE.get(e.statut, e.statut),
            cree_par=e.cree_par.nom_complet,
            cree_le=e.cree_le,
            plan_id=e.plan_id,
            plan_reference=e.plan.reference if e.plan else None,
            plan_actif=bool(e.plan and e.plan.actif),
            lance_le=e.lance_le,
            annule_le=e.annule_le,
            annule_par=e.annule_par.nom_complet if e.annule_par else None,
            motif_annulation=e.motif_annulation,
            motif_annulation_libelle=MOTIFS_ANNULATION.get(e.motif_annulation or "") if e.motif_annulation else None,
            precision_annulation=e.precision_annulation or "",
            rappel_le=e.rappel_le,
        )
