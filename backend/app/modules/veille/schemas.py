"""Schémas des bulletins de veille (L6, décret 19-59, art. 21)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.risques.models import ZoneRisque
from app.modules.veille.models import MOTIFS_LEVEE, NIVEAUX_VEILLE, PRECISION_MAX, SOURCES_VEILLE, BulletinVeille

NiveauVeille = Literal["vigilance", "vigilance_renforcee", "danger"]
SourceVeille = Literal["meteo", "hydrologie", "sismique", "feux", "industriel", "terrain", "autre"]
MotifLevee = Literal["fin_menace", "erreur", "remplace", "autre"]


class BulletinIn(BaseModel):
    type_code: str = Field(min_length=1, max_length=4)
    niveau: NiveauVeille
    source: SourceVeille
    precision: str = Field(default="", max_length=PRECISION_MAX)
    # Vide : toute la wilaya.
    commune_ids: list[int] = Field(default_factory=list, max_length=100)
    zone_ids: list[int] = Field(default_factory=list, max_length=50)
    # Correction L6 (11/12) : zones citées à mettre sous surveillance (sous-ensemble de `zone_ids`).
    zones_surveillance: list[int] = Field(default_factory=list, max_length=50)
    duree_heures: int
    # Absent : tout de suite.
    debut: datetime | None = None


class LeveeIn(BaseModel):
    motif: MotifLevee
    precision: str = Field(default="", max_length=PRECISION_MAX)


class ZoneCiteeOut(BaseModel):
    id: int
    libelle: str
    type_code: str
    etat_surveillance: str

    @classmethod
    def of(cls, z: ZoneRisque) -> "ZoneCiteeOut":
        return cls(id=z.id, libelle=z.libelle, type_code=z.type_code, etat_surveillance=z.etat_surveillance)


class BulletinOut(BaseModel):
    id: int
    reference: str
    wilaya_id: int
    wilaya_nom: str
    auteur: str
    type_code: str
    type_libelle: str
    niveau: str
    niveau_libelle: str
    source: str
    source_libelle: str
    precision: str
    commune_ids: list[int]
    zones: list[ZoneCiteeOut]
    zones_surveillance: list[int]
    debut: datetime
    fin: datetime
    cree_le: datetime
    leve_le: datetime | None
    leve_par: str | None
    motif_levee: str | None
    motif_levee_libelle: str | None
    etat: Literal["a_venir", "en_cours", "expiree", "levee"]

    @classmethod
    def of(cls, b: BulletinVeille, zones: list[ZoneRisque]) -> "BulletinOut":
        return cls(
            id=b.id,
            reference=b.reference,
            wilaya_id=b.wilaya_id,
            wilaya_nom=b.wilaya.nom,
            auteur=b.auteur.nom_complet,
            type_code=b.type_code,
            type_libelle=b.type_ref.libelle,
            niveau=b.niveau,
            niveau_libelle=NIVEAUX_VEILLE.get(b.niveau, b.niveau),
            source=b.source,
            source_libelle=SOURCES_VEILLE.get(b.source, b.source),
            precision=b.precision or "",
            commune_ids=list(b.commune_ids or []),
            zones=[ZoneCiteeOut.of(z) for z in zones],
            zones_surveillance=list(b.zones_surveillance or []),
            debut=b.debut,
            fin=b.fin,
            cree_le=b.cree_le,
            leve_le=b.leve_le,
            leve_par=b.leve_par.nom_complet if b.leve_par else None,
            motif_levee=b.motif_levee,
            motif_levee_libelle=MOTIFS_LEVEE.get(b.motif_levee) if b.motif_levee else None,
            etat=b.etat(),
        )
