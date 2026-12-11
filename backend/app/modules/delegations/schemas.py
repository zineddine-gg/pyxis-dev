"""Schémas des délégations de l'autorité (L2, décret 19-59, art. 29 et 36)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.core.access.permissions import AUTORITE_DU_NIVEAU
from app.modules.delegations.models import MOTIFS_DELEGATION, PRECISION_DELEGATION_MAX, DelegationAutorite

MotifDelegation = Literal["absence", "deplacement", "empechement", "autre"]


class DelegationIn(BaseModel):
    delegue_id: int
    # Absent : tout de suite.
    debut: datetime | None = None
    fin: datetime
    motif: MotifDelegation
    precision: str = Field(default="", max_length=PRECISION_DELEGATION_MAX)


class CompteDelegableOut(BaseModel):
    id: int
    nom_complet: str
    role_code: str
    role_libelle: str
    module_numero: int | None = None


class DelegationOut(BaseModel):
    id: int
    territoire_id: int
    territoire_nom: str
    territoire_niveau: str
    autorite_id: int
    autorite_nom: str
    # Rôle de l'autorité représentée (« president_apc » ou « wali ») : le front ouvre ses écrans de crise.
    role_autorite: str
    delegue_id: int
    delegue_nom: str
    delegue_role_libelle: str
    debut: datetime
    fin: datetime
    motif: str
    motif_libelle: str
    precision: str
    cree_le: datetime
    revoquee_le: datetime | None
    revoquee_par: str | None
    etat: Literal["a_venir", "en_cours", "expiree", "revoquee"]

    @classmethod
    def of(cls, d: DelegationAutorite) -> "DelegationOut":
        return cls(
            id=d.id,
            territoire_id=d.territoire_id,
            territoire_nom=d.territoire.nom,
            territoire_niveau=d.territoire.type,
            autorite_id=d.autorite_id,
            autorite_nom=d.autorite.nom_complet,
            role_autorite=AUTORITE_DU_NIVEAU.get(d.territoire.type, d.autorite.role_code),
            delegue_id=d.delegue_id,
            delegue_nom=d.delegue.nom_complet,
            delegue_role_libelle=d.delegue.role.libelle,
            debut=d.debut,
            fin=d.fin,
            motif=d.motif,
            motif_libelle=MOTIFS_DELEGATION.get(d.motif, d.motif),
            precision=d.precision or "",
            cree_le=d.cree_le,
            revoquee_le=d.revoquee_le,
            revoquee_par=d.revoquee_par.nom_complet if d.revoquee_par else None,
            etat=d.etat(),
        )
