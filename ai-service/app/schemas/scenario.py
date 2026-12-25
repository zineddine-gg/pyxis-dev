from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Choix(BaseModel):
    texte: str
    correct: bool
    consequence: str  # feedback shown to the player
    source: str = Field(min_length=1)  # chunk that justifies the answer


class Phase(BaseModel):
    titre: str        # e.g. "Risk analysis"
    situation: str    # the scenario setup
    question: str
    choix: list[Choix] = Field(min_length=3, max_length=4)

    @model_validator(mode="after")
    def un_seul_choix_correct(self):
        nb = sum(1 for c in self.choix if c.correct)
        if nb != 1:
            raise ValueError(f"Exactly one correct choice required, got {nb}")
        return self


class PlanScenario(BaseModel):
    """Pass 1: the general structure, before the details of each phase."""
    titre: str
    objectif_pedagogique: str
    contexte: str
    roles: list[str]
    titres_phases: list[str] = Field(min_length=4, max_length=6)


class ScenarioJeu(BaseModel):
    titre: str
    objectif_pedagogique: str
    contexte: str
    roles: list[str]
    phases: list[Phase] = Field(min_length=4, max_length=6)
    bilan: str = ""


class DemandeScenario(BaseModel):
    theme: str = Field(min_length=3, max_length=300, description="Sujet du scénario à générer")
    document_source: str | None = Field(
        default=None,
        description="Chemin relatif dans docs/ (ex. « Docs PF/user-guide.md ») ; null = tout le corpus",
    )
    k: int = Field(default=6, ge=1, le=12, description="Nombre d'extraits utilisés")


class ChangementStatut(BaseModel):
    statut: Literal["brouillon", "valide"]


class MessageHistorique(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class DemandeQuestion(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    k: int = Field(default=8, ge=1, le=12, description="Nombre d'extraits utilisés")
    history: list[MessageHistorique] | None = Field(
        default=None,
        max_length=6,
        description="Jusqu'à 6 messages précédents (rôle + contenu) pour le suivi conversationnel",
    )
    sources: list[str] | None = Field(
        default=None,
        description="Sous-ensemble de documents uploadés à interroger (null = tous ceux du rôle)",
    )
    owner_role: str | None = Field(
        default=None,
        description="Rôle de l'utilisateur pour isoler ses documents uploadés",
    )
    module: int | None = Field(default=None, ge=1, le=13, description="Module du compte (agent, PCO, PCF)")
    representant: bool = Field(
        default=False, description="Le compte représente en ce moment le wali ou le président de l'APC"
    )


class DocumentInfo(BaseModel):
    document_id: int | None = None
    source: str
    chunks_count: int
    origin: str = "system"
    status: Literal["en_cours", "pret", "erreur"] = "pret"
    error: str | None = None
    uploaded_by: str | None = None
    uploaded_by_role: str | None = None
    created_at: datetime | None = None


class DocumentUploadResponse(BaseModel):
    document_id: int
    source: str
    status: Literal["en_cours", "pret", "erreur"] = "en_cours"
    chunks_count: int = 0
    origin: str = "upload"
    uploaded_by: str | None = None
    uploaded_by_role: str | None = None


class PreviewChunk(BaseModel):
    chunk_index: int
    section: str | None = None
    type: str = "text"
    text: str


class DocumentStatus(BaseModel):
    document_id: int
    source: str
    status: Literal["en_cours", "pret", "erreur"]
    error: str | None = None
    chunks_count: int = 0
    file_hash: str | None = None
    origin: str = "upload"
    uploaded_by: str | None = None
    uploaded_by_role: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    preview: list[PreviewChunk] = Field(default_factory=list)


class PassageRetrouve(BaseModel):
    source: str
    section: str | None = None
    texte: str
    distance: float | None = None


class ReponseQuestion(BaseModel):
    reponse: str
    sources: list[str]
    passages: list[PassageRetrouve] = Field(default_factory=list)


class DemandeActions(BaseModel):
    """Contexte d'un signalement pour proposer des mesures ORSEC (EQ02-385, D33)."""

    type_catastrophe: str = Field(min_length=1, max_length=200)
    gravite: int = Field(ge=1, le=4)
    description: str = Field(min_length=1, max_length=2000)
    degats: list[str] = Field(default_factory=list)
    nombre_personnes: int = Field(default=0, ge=0, le=100000)
    lieu: str | None = Field(default=None, max_length=300)
    k: int = Field(default=6, ge=1, le=12)


class MesureProposee(BaseModel):
    """Une mesure concrète, sa justification et la source ORSEC qui la porte."""

    mesure: str
    pertinence: str
    source: str | None = None


class ReponseActions(BaseModel):
    """Réponse de l'IA : propositions consultatives, ou abstention explicite."""

    mesures: list[MesureProposee] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    abstention: bool = False


class MesureGeneree(BaseModel):
    """Sortie JSON demandée au modèle avant vérification des sources."""

    mesure: str = Field(min_length=3)
    pertinence: str = Field(min_length=3)
    source_index: int = Field(ge=0)


class MesuresGenerees(BaseModel):
    mesures: list[MesureGeneree] = Field(default_factory=list)


class ScenarioResume(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    titre: str
    statut: str
    document_source: str | None
    created_at: datetime


class ScenarioRecu(ScenarioResume):
    contenu: ScenarioJeu
