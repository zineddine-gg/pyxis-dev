"""Schémas du registre des réquisitions (L4, EQ02-454)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.journal.fonctions import fonction
from app.modules.requisitions.models import (
    ARRETE_MAX,
    ARRETE_MIN,
    CATEGORIES_MOYEN,
    CATEGORIES_PERSONNE,
    DESIGNATION_MAX,
    DESIGNATION_MIN,
    ETATS_RETOUR_MOYEN,
    ETATS_RETOUR_PERSONNE,
    MOTIFS_REQUISITION,
    PRECISION_MAX,
    PROPRIETAIRE_MAX,
    PROPRIETAIRE_MIN,
    QUANTITE_MAX,
    Requisition,
)


class RequisitionIn(BaseModel):
    nature: Literal["personne", "moyen"]
    # Code de CATEGORIES_PERSONNE ou CATEGORIES_MOYEN (contrôlé par le service selon la nature).
    categorie: str = Field(max_length=30)
    designation: str = Field(min_length=DESIGNATION_MIN, max_length=DESIGNATION_MAX)
    quantite: int = Field(default=1, ge=1, le=QUANTITE_MAX)
    proprietaire: str = Field(min_length=PROPRIETAIRE_MIN, max_length=PROPRIETAIRE_MAX)
    motif_code: str = Field(max_length=30)
    motif_precision: str = Field(default="", max_length=PRECISION_MAX)
    reference_arrete: str = Field(min_length=ARRETE_MIN, max_length=ARRETE_MAX)
    # Heure sans fuseau : heure d'Algérie.
    debut: datetime
    fin_prevue: datetime


class RestitutionIn(BaseModel):
    # Code de ETATS_RETOUR_MOYEN ou ETATS_RETOUR_PERSONNE (selon la nature de la réquisition).
    etat_retour: str = Field(max_length=30)
    precision: str = Field(default="", max_length=PRECISION_MAX)
    # Vide : maintenant. Heure sans fuseau : heure d'Algérie.
    restitue_le: datetime | None = None


class RequisitionOut(BaseModel):
    id: int
    plan_id: int
    nature: str
    categorie: str
    categorie_libelle: str
    designation: str
    quantite: int
    proprietaire: str
    motif_code: str
    motif_libelle: str
    motif_precision: str
    reference_arrete: str
    debut: datetime
    fin_prevue: datetime
    exercice: bool
    # Fonction de l'auteur (jamais « Plateforme »), et l'autorité au nom de laquelle il a agi.
    cree_par: str
    au_nom_de: str | None
    cree_le: datetime
    restituee: bool
    restitue_le: datetime | None
    restitue_par: str | None
    etat_retour_code: str | None
    etat_retour_libelle: str | None
    etat_retour_precision: str | None
    # Fin prévue dépassée sans restitution.
    depassee: bool

    @classmethod
    def of(cls, r: Requisition, maintenant: datetime | None = None) -> RequisitionOut:
        from app.modules.requisitions.service import _now, _utc

        maintenant = maintenant or _now()
        return cls(
            id=r.id, plan_id=r.plan_id, nature=r.nature, categorie=r.categorie, categorie_libelle=r.categorie_libelle,
            designation=r.designation, quantite=r.quantite, proprietaire=r.proprietaire, motif_code=r.motif_code,
            motif_libelle=r.motif_libelle, motif_precision=r.motif_precision or "", reference_arrete=r.reference_arrete,
            debut=r.debut, fin_prevue=r.fin_prevue, exercice=r.exercice,
            cree_par=f"{r.cree_par.nom_complet} ({fonction(r.cree_par)})",
            au_nom_de=r.au_nom_de.nom_complet if r.au_nom_de else None, cree_le=r.cree_le, restituee=r.restituee,
            restitue_le=r.restitue_le, restitue_par=r.restitue_par.nom_complet if r.restitue_par else None,
            etat_retour_code=r.etat_retour_code, etat_retour_libelle=r.etat_retour_libelle,
            etat_retour_precision=r.etat_retour_precision,
            depassee=not r.restituee and _utc(r.fin_prevue) < maintenant,
        )


class ListesRequisition(BaseModel):
    """Listes prédéfinies (codes et libellés français ; l'écran les traduit par leur code)."""

    categories_personne: dict[str, str] = CATEGORIES_PERSONNE
    categories_moyen: dict[str, str] = CATEGORIES_MOYEN
    motifs: dict[str, str] = MOTIFS_REQUISITION
    etats_retour_personne: dict[str, str] = ETATS_RETOUR_PERSONNE
    etats_retour_moyen: dict[str, str] = ETATS_RETOUR_MOYEN


class RegistreOut(BaseModel):
    plan_id: int
    actif: bool
    exercice: bool
    peut_gerer: bool
    requisitions: list[RequisitionOut]
    listes: ListesRequisition = ListesRequisition()
