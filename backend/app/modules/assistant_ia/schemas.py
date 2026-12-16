from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class MessageHistoriqueIn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class DemandeAssistantIn(BaseModel):
    question: str = Field(min_length=1, max_length=500, description="Question posée à l'assistant ORSEC")
    k: int = Field(default=8, ge=1, le=12, description="Nombre de passages à analyser")
    sources: list[str] | None = Field(
        default=None,
        description="Sous-ensemble de documents à interroger (null = tous les documents)",
    )
    history: list[MessageHistoriqueIn] | None = Field(
        default=None,
        max_length=6,
        description="Jusqu'à 6 messages précédents pour le suivi conversationnel",
    )
    conversation_id: int | None = Field(
        default=None,
        description="Identifiant de la conversation à poursuivre (null = nouvelle conversation)",
    )
    # Suite 6, tâche 38 : recherche dans la base (choix touché, langue, « Afficher à nouveau »).
    choix: str | None = Field(default=None, max_length=60)
    langue: Literal["fr", "ar"] | None = None
    reafficher: int | None = Field(default=None, description="Message dont on relit la réponse avec les droits du moment")


class PassageOut(BaseModel):
    source: str
    section: str | None = None
    texte: str
    distance: float | None = None


class ReponseAssistantOut(BaseModel):
    reponse: str
    sources: list[str] = Field(default_factory=list)
    passages: list[PassageOut] = Field(default_factory=list)
    demande_par: str
    role: str
    conversation_id: int | None = None
    # Suite 6, tâche 38 : réponse tirée de la base (blocs typés, source et heure, mention EXERCICE).
    origine: Literal["documents", "base"] = "documents"
    blocs: list[dict] = Field(default_factory=list)
    source_donnees: str | None = None
    exercice: bool = False
    message_id: int | None = None
    langue: Literal["fr", "ar"] | None = None


class ConversationOut(BaseModel):
    id: int
    titre: str
    cree_le: datetime
    modifie_le: datetime
    message_count: int = 0


class ConversationMessageOut(BaseModel):
    id: int
    role: Literal["user", "assistant"]
    contenu: str
    sources: list[str] = Field(default_factory=list)
    cree_le: datetime


class ConversationDetailOut(BaseModel):
    id: int
    titre: str
    cree_le: datetime
    modifie_le: datetime
    messages: list[ConversationMessageOut] = Field(default_factory=list)


class ConversationRenameIn(BaseModel):
    titre: str = Field(min_length=1, max_length=140)


class AssistantDocumentOut(BaseModel):
    document_id: int | None = None
    source: str
    chunks_count: int
    origin: str = "system"
    status: Literal["en_cours", "pret", "erreur"] = "pret"
    error: str | None = None
    uploaded_by: str | None = None
    uploaded_by_role: str | None = None
    created_at: datetime | None = None


class AssistantDocumentUploadOut(BaseModel):
    document_id: int | None = None
    source: str
    status: Literal["en_cours", "pret", "erreur"] = "en_cours"
    chunks_count: int = 0
    origin: str = "upload"
    uploaded_by: str | None = None
    uploaded_by_role: str | None = None


class AssistantPreviewChunkOut(BaseModel):
    chunk_index: int
    section: str | None = None
    type: str = "text"
    text: str


class AssistantDocumentStatusOut(BaseModel):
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
    preview: list[AssistantPreviewChunkOut] = Field(default_factory=list)
