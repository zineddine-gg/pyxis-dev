"""Schémas des sites d'hébergement provisoire (L6, module 7 ; partie soumise à un OC)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.hebergement.models import (
    CAPACITE_MAX, MOTIFS_RETRAIT, NOM_MAX, SOURCE_MAX, OccupationSite, SiteHebergement,
)


class SiteIn(BaseModel):
    nom: str = Field(min_length=3, max_length=NOM_MAX)
    capacite: int = Field(ge=1, le=CAPACITE_MAX)
    source_document: str = Field(min_length=5, max_length=SOURCE_MAX)


class RetraitIn(BaseModel):
    motif: Literal["ferme", "inadapte", "doublon", "autre"]


class PositionIn(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class OccupationIn(BaseModel):
    occupation: int = Field(ge=0, le=CAPACITE_MAX)


class SiteOut(BaseModel):
    id: int
    territoire_id: int
    territoire_nom: str
    nom: str
    capacite: int
    source_document: str
    cree_par: str
    cree_le: datetime
    actif: bool
    retire_le: datetime | None
    motif_retrait: str | None
    motif_retrait_libelle: str | None
    # Suite 9, tâche 67a : position sur la carte (vide tant que le PCF du module 7 ne l'a pas placée).
    latitude: float | None = None
    longitude: float | None = None

    @classmethod
    def of(cls, s: SiteHebergement) -> "SiteOut":
        return cls(
            id=s.id, territoire_id=s.territoire_id, territoire_nom=s.territoire.nom, nom=s.nom, capacite=s.capacite,
            source_document=s.source_document, cree_par=s.cree_par.nom_complet, cree_le=s.cree_le, actif=s.actif,
            retire_le=s.retire_le, motif_retrait=s.motif_retrait,
            motif_retrait_libelle=MOTIFS_RETRAIT.get(s.motif_retrait) if s.motif_retrait else None,
            latitude=s.latitude, longitude=s.longitude,
        )


class SitePlanOut(BaseModel):
    site: SiteOut
    ouvert: bool
    deja_ouvert: bool
    occupation: int
    ouvert_le: datetime | None
    maj_le: datetime | None
    ferme_le: datetime | None

    @classmethod
    def of(cls, s: SiteHebergement, o: OccupationSite | None) -> "SitePlanOut":
        return cls(
            site=SiteOut.of(s), ouvert=bool(o and o.ouvert), deja_ouvert=o is not None,
            occupation=o.occupation if o and o.ouvert else 0, ouvert_le=o.ouvert_le if o else None,
            maj_le=o.maj_le if o else None, ferme_le=o.ferme_le if o else None,
        )


class HebergementPlanOut(BaseModel):
    plan_id: int
    exercice: bool
    sites: list[SitePlanOut]
    sites_ouverts: int
    capacite_ouverte: int
    occupation: int
