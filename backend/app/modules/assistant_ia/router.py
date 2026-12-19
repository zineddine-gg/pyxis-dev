from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_current_user, require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.modules.assistant_ia.schemas import (
    AssistantDocumentOut,
    AssistantDocumentStatusOut,
    AssistantDocumentUploadOut,
    ConversationDetailOut,
    ConversationOut,
    ConversationRenameIn,
    DemandeAssistantIn,
    ReponseAssistantOut,
)
from app.modules.assistant_ia.service import AssistantIAService
from app.modules.assistant_ia.textes_officiels import chercher as chercher_textes
from app.modules.auth.models import User

assistant_router = APIRouter(prefix="/api/assistant", tags=["Assistant ORSEC"])


@assistant_router.get(
    "/textes-officiels",
    status_code=status.HTTP_200_OK,
    summary="Articles de la loi 24-04, du décret 19-59 et de la loi 25-11 qui répondent à la question",
)
def textes_officiels(
    q: str = Query(..., min_length=2, max_length=500),
    _: None = Depends(require_permission(Perm.ASSISTANT_INTERROGER)),
) -> dict:
    """Recherche sans IA dans les textes officiels : réponse immédiate, texte mot pour mot (il fait foi)."""
    return {"articles": chercher_textes(q)}


@assistant_router.post(
    "/ask",
    response_model=ReponseAssistantOut,
    status_code=status.HTTP_200_OK,
    summary="Interroger l'assistant ORSEC (D8)",
)
def poser_question_assistant(
    demande: DemandeAssistantIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(require_permission(Perm.ASSISTANT_INTERROGER)),
) -> ReponseAssistantOut:
    """Interroge l'assistant ORSEC local avec passages retrouvés et sources officielles.
    Contrôlé par authentification et rôle habilité (Perm.ASSISTANT_INTERROGER).
    """
    service = AssistantIAService()
    return service.poser_question(user, demande, db=db)


@assistant_router.post(
    "/ask/stream",
    status_code=status.HTTP_200_OK,
    summary="Interroger l'assistant ORSEC en streaming SSE",
)
def poser_question_assistant_stream(
    demande: DemandeAssistantIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(require_permission(Perm.ASSISTANT_INTERROGER)),
):
    return StreamingResponse(
        AssistantIAService().poser_question_stream(user, demande, db=db),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@assistant_router.get(
    "/conversations",
    response_model=list[ConversationOut],
    status_code=status.HTTP_200_OK,
    summary="Lister l'historique des conversations de l'utilisateur",
)
def lister_conversations_assistant(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(require_permission(Perm.ASSISTANT_INTERROGER)),
) -> list[ConversationOut]:
    return AssistantIAService().lister_conversations(db, user)


@assistant_router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationDetailOut,
    status_code=status.HTTP_200_OK,
    summary="Charger une conversation et ses messages",
)
def detail_conversation_assistant(
    conversation_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(require_permission(Perm.ASSISTANT_INTERROGER)),
) -> ConversationDetailOut:
    return AssistantIAService().detail_conversation(db, user, conversation_id)


@assistant_router.patch(
    "/conversations/{conversation_id}",
    response_model=ConversationOut,
    status_code=status.HTTP_200_OK,
    summary="Renommer une conversation",
)
def renommer_conversation_assistant(
    conversation_id: int,
    body: ConversationRenameIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(require_permission(Perm.ASSISTANT_INTERROGER)),
) -> ConversationOut:
    return AssistantIAService().renommer_conversation(db, user, conversation_id, body.titre)


@assistant_router.delete(
    "/conversations/{conversation_id}",
    status_code=status.HTTP_200_OK,
    summary="Supprimer une conversation",
)
def supprimer_conversation_assistant(
    conversation_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    _: None = Depends(require_permission(Perm.ASSISTANT_INTERROGER)),
) -> dict:
    return AssistantIAService().supprimer_conversation(db, user, conversation_id)


@assistant_router.get(
    "/documents",
    response_model=list[AssistantDocumentOut],
    status_code=status.HTTP_200_OK,
    summary="Lister les documents ajoutés par le rôle courant",
)
def lister_documents_assistant(
    user: User = Depends(get_current_user),
    _: None = Depends(require_permission(Perm.ASSISTANT_DOCUMENTS_GERER)),
) -> list[AssistantDocumentOut]:
    """Retourne uniquement les documents ajoutés par le rôle de l'utilisateur connecté."""
    return AssistantIAService().lister_documents(user)


@assistant_router.post(
    "/documents",
    response_model=AssistantDocumentUploadOut,
    status_code=status.HTTP_201_CREATED,
    summary="Ajouter et indexer un document dans l'assistant",
)
async def ajouter_document_assistant(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    _: None = Depends(require_permission(Perm.ASSISTANT_DOCUMENTS_GERER)),
) -> AssistantDocumentUploadOut:
    """Ajoute un document (PDF, DOCX, TXT, MD) au corpus partagé de l'assistant."""
    content = await file.read()
    return AssistantIAService().ajouter_document(
        user=user,
        filename=file.filename or "document.txt",
        content=content,
        content_type=file.content_type,
    )


@assistant_router.get(
    "/documents/{document_id}/status",
    response_model=AssistantDocumentStatusOut,
    status_code=status.HTTP_200_OK,
    summary="Statut d'ingestion et aperçu d'un document",
)
def statut_document_assistant(
    document_id: int,
    user: User = Depends(get_current_user),
    _: None = Depends(require_permission(Perm.ASSISTANT_DOCUMENTS_GERER)),
) -> AssistantDocumentStatusOut:
    """Retourne en_cours/pret/erreur, le message d'erreur et les 5 premiers chunks."""
    return AssistantIAService().statut_document(user, document_id)


@assistant_router.delete(
    "/documents/{source:path}",
    status_code=status.HTTP_200_OK,
    summary="Supprimer un document de l'assistant",
)
def supprimer_document_assistant(
    source: str,
    user: User = Depends(get_current_user),
    _: None = Depends(require_permission(Perm.ASSISTANT_DOCUMENTS_GERER)),
) -> dict:
    """Supprime un document du corpus pour le rôle courant."""
    return AssistantIAService().supprimer_document(user, source)
