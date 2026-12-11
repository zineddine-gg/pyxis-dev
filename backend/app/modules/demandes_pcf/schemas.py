"""Schémas des demandes internes, des ressources du PCF et des messages entre PCF (L4, tâche A)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.demandes_pcf.models import (
    MOTIFS_DEMANDE_INTERNE,
    MOTIFS_REFUS_PCF,
    NB_AGENTS_MAX,
    PHRASES_MESSAGE_PCF,
    PRECISION_MAX,
)
from app.modules.interventions.schemas import AgentRef, DemandeInterneOut, ModuleRef


class MoyenChoisiIn(BaseModel):
    moyen_id: int
    quantite: int = Field(ge=1, le=9999)


class DemandeInterneIn(BaseModel):
    """Le PCO dit combien : un nombre d'agents, des moyens de l'inventaire avec les quantités, un motif prédéfini et une
    précision dictée (obligatoire pour « autre »)."""

    nb_agents: int = Field(default=0, ge=0, le=NB_AGENTS_MAX)
    moyens: list[MoyenChoisiIn] = Field(default_factory=list, max_length=50)
    motif_code: Literal[tuple(MOTIFS_DEMANDE_INTERNE)]  # type: ignore[valid-type]
    precision: str = Field(default="", max_length=PRECISION_MAX)
    urgence: Literal["immediat", "des_que_possible"] = "des_que_possible"


class EnvoiIn(BaseModel):
    agents: list[int] = Field(default_factory=list, max_length=100)
    moyens: list[MoyenChoisiIn] = Field(default_factory=list, max_length=50)


class RefusIn(BaseModel):
    motif_code: Literal[tuple(MOTIFS_REFUS_PCF)]  # type: ignore[valid-type]
    precision: str = Field(default="", max_length=PRECISION_MAX)


class MoyenInventaireOut(BaseModel):
    id: int
    designation: str
    type: str
    quantite: int
    etat: str
    commune: str

    @classmethod
    def of(cls, m) -> "MoyenInventaireOut":
        return cls(id=m.id, designation=m.designation, type=m.type, quantite=m.quantite or 1, etat=m.etat,
                   commune=m.commune or "")


class AgentChoixOut(BaseModel):
    id: int
    nom_complet: str
    telephone: str | None
    commune: str | None
    disponible: bool
    occupe: bool


class RessourcesPcfOut(BaseModel):
    """Agents du module du PCF (par leur nom) et son inventaire, sur son territoire."""

    agents: list[AgentChoixOut]
    moyens: list[MoyenInventaireOut]


class OptionsDemandeInterneOut(BaseModel):
    pcf: list[AgentRef]
    moyens: list[MoyenInventaireOut]
    en_attente: DemandeInterneOut | None


class MessagePcfIn(BaseModel):
    phrase_code: Literal[tuple(PHRASES_MESSAGE_PCF)]  # type: ignore[valid-type]
    precision: str = Field(default="", max_length=PRECISION_MAX)


class MessagePcfOut(BaseModel):
    id: int
    cree_le: datetime
    module: ModuleRef
    territoire: str | None
    auteur: str
    phrase_code: str
    phrase: str
    precision: str
    exercice: bool
    de_moi: bool

    @classmethod
    def of(cls, m, user) -> "MessagePcfOut":
        return cls(
            id=m.id, cree_le=m.cree_le, module=ModuleRef.of(m.module), territoire=m.territoire.nom if m.territoire else None,
            auteur=m.auteur.nom_complet, phrase_code=m.phrase_code, phrase=m.phrase, precision=m.precision or "",
            exercice=bool(m.exercice), de_moi=m.auteur_id == user.id,
        )


class FilPcfOut(BaseModel):
    plan_id: int
    actif: bool
    exercice: bool
    peut_ecrire: bool
    messages: list[MessagePcfOut]
