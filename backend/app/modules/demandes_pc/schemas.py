"""Schémas de la préparation des modules et des demandes de la Protection civile (suite 9, tâche 66)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.demandes_pc.models import (
    AGENTS_MAX,
    MOTIFS_ANNULATION,
    MOTIFS_IMPOSSIBLE,
    MOTIFS_PAS_PRET,
    MOTIFS_REFUS_DEMANDE_PC,
    PRECISION_MAX,
)
from app.modules.interventions.schemas import ModuleRef


class PreparationIn(BaseModel):
    etat: Literal["pret", "pas_pret"]
    motif_code: Literal[tuple(MOTIFS_PAS_PRET)] | None = None  # type: ignore[valid-type]
    precision: str = Field(default="", max_length=PRECISION_MAX)


class AgentPreparationOut(BaseModel):
    id: int
    nom_complet: str
    disponible: bool
    occupe: bool


class DeclarationOut(BaseModel):
    etat: str
    motif_code: str | None
    motif: str
    precision: str
    fonction: str
    declare_le: datetime | None
    exercice: bool

    @classmethod
    def of(cls, d) -> "DeclarationOut":
        return cls(etat=d.etat, motif_code=d.motif_code, motif=d.motif, precision=d.precision or "",
                   fonction=d.fonction or "", declare_le=d.declare_le, exercice=bool(d.exercice))


class PreparationModuleOut(BaseModel):
    module: ModuleRef
    agents_total: int
    agents_disponibles: int
    # Noms des agents : seulement pour le PCF du module (null pour les autres lecteurs).
    agents: list[AgentPreparationOut] | None
    vehicules_prets: int
    moyens_prets: int
    declaration: DeclarationOut | None


class PreparationPlanOut(BaseModel):
    plan_id: int
    actif: bool
    exercice: bool
    peut_declarer: bool
    modules: list[PreparationModuleOut]


class DemandePcIn(BaseModel):
    module: int = Field(ge=2, le=13)
    action_code: str = Field(min_length=1, max_length=12)
    intervention_id: int | None = None
    precision: str = Field(default="", max_length=PRECISION_MAX)


class RefusDemandePcIn(BaseModel):
    motif_code: Literal[tuple(MOTIFS_REFUS_DEMANDE_PC)]  # type: ignore[valid-type]
    precision: str = Field(default="", max_length=PRECISION_MAX)


class EngagementDemandePcIn(BaseModel):
    agents: list[int] = Field(default_factory=list, max_length=AGENTS_MAX)


class CompteRenduDemandePcIn(BaseModel):
    resultat: Literal["faite", "impossible"]
    motif_code: Literal[tuple(MOTIFS_IMPOSSIBLE)] | None = None  # type: ignore[valid-type]
    precision: str = Field(default="", max_length=PRECISION_MAX)


class AnnulationDemandePcIn(BaseModel):
    motif_code: Literal[tuple(MOTIFS_ANNULATION)]  # type: ignore[valid-type]
    precision: str = Field(default="", max_length=PRECISION_MAX)


class ActionPossibleOut(BaseModel):
    code: str
    fr: str
    ar: str


class ModuleDemandableOut(BaseModel):
    module: ModuleRef
    actions: list[ActionPossibleOut]


class DemandePcOut(BaseModel):
    id: int
    reference: str
    module: ModuleRef
    action_code: str
    action_fr: str
    action_ar: str
    intervention_id: int | None
    precision: str
    etat: str
    exercice: bool
    demandeur_fonction: str
    cree_le: datetime | None
    transmise_le: datetime | None
    engagee_le: datetime | None
    termine_le: datetime | None
    nb_agents: int
    motif_code: str | None
    motif_precision: str
    peut_transmettre: bool = False
    peut_refuser: bool = False
    peut_engager: bool = False
    peut_rendre_compte: bool = False
    peut_annuler: bool = False

    @classmethod
    def of(cls, d, droits: dict[str, bool] | None = None) -> "DemandePcOut":
        from app.modules.demandes_pc.service import action_du_referentiel

        action = action_du_referentiel(d.action_code)
        return cls(
            id=d.id, reference=d.reference, module=ModuleRef.of(d.module), action_code=d.action_code,
            action_fr=action.fr if action else d.action_code, action_ar=action.ar if action else d.action_code,
            intervention_id=d.intervention_id, precision=d.precision or "", etat=d.etat, exercice=bool(d.exercice),
            demandeur_fonction=d.demandeur_fonction or "", cree_le=d.cree_le, transmise_le=d.transmise_le,
            engagee_le=d.engagee_le, termine_le=d.termine_le, nb_agents=d.nb_agents or 0, motif_code=d.motif_code,
            motif_precision=d.motif_precision or "", **(droits or {}),
        )


class DemandesPcPlanOut(BaseModel):
    plan_id: int
    actif: bool
    exercice: bool
    peut_demander: bool
    # Liste fermée des actions par module mobilisé (seulement pour la Protection civile qui peut demander).
    modules: list[ModuleDemandableOut]
    demandes: list[DemandePcOut]
