import json
import re
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.config import UPLOADS_DIR
from app.core.db import get_db
from app.llm.client import LLMError
from app.llm.generator import repondre_question, repondre_question_stream
from app.rag.ingestion import file_sha256, ingest_file
from app.rag.store import (
    delete_document,
    document_status,
    get_or_create_document,
    list_documents,
)
from app.schemas.scenario import (
    DemandeQuestion,
    DocumentInfo,
    DocumentStatus,
    DocumentUploadResponse,
    ReponseQuestion,
)
from ingest.converters import SUPPORTED

router = APIRouter(tags=["assistant"])


def _safe_role(value: str | None) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", value or "anonyme") or "anonyme"


@router.post("/ask", response_model=ReponseQuestion)
def ask(demande: DemandeQuestion, db: Session = Depends(get_db)):
    """Question/answer over the ingested corpus, with the sources used."""
    try:
        return repondre_question(db, demande)
    except LLMError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/ask/stream")
def ask_stream(demande: DemandeQuestion, db: Session = Depends(get_db)):
    """Stream tokens in Server-Sent Events format for real-time chat UX."""
    def event_stream():
        try:
            for event in repondre_question_stream(db, demande):
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        except LLMError as exc:
            yield f"data: {json.dumps({'type': 'error', 'detail': str(exc)}, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/documents", response_model=list[DocumentInfo])
def get_documents(owner_role: str | None = None, db: Session = Depends(get_db)):
    """List uploaded documents for the given role (system docs are hidden)."""
    return list_documents(db, owner_role=owner_role)


@router.post("/documents/upload", response_model=DocumentUploadResponse)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    uploaded_by: str | None = Form(default=None),
    uploaded_by_role: str | None = Form(default=None),
    db: Session = Depends(get_db),
):
    """Enregistre le fichier, le traite en tâche de fond et renvoie son identifiant."""
    filename = Path(file.filename or "document.txt").name
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED:
        raise HTTPException(
            status_code=400,
            detail=f"Format non supporté ({suffix}). Formats acceptés : {', '.join(sorted(SUPPORTED))}",
        )

    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Le fichier est vide.")

    owner_role = uploaded_by_role or "anonyme"
    destination_dir = UPLOADS_DIR / _safe_role(owner_role)
    destination_dir.mkdir(parents=True, exist_ok=True)
    destination = destination_dir / filename
    try:
        destination.write_bytes(data)
    except OSError as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Impossible d'enregistrer le fichier : {exc}",
        ) from exc

    document = get_or_create_document(
        db,
        source=filename,
        owner_role=owner_role,
        origin="upload",
        uploaded_by=uploaded_by,
        uploaded_by_role=uploaded_by_role,
        file_hash=file_sha256(destination),
    )

    # Le traitement lourd (conversion, découpage, embeddings) ne bloque pas la
    # réponse : le frontend interroge ensuite /documents/{id}/status.
    background_tasks.add_task(
        ingest_file,
        destination,
        source=filename,
        origin="upload",
        owner_role=owner_role,
        uploaded_by=uploaded_by,
        uploaded_by_role=uploaded_by_role,
        document_id=document.id,
    )

    return DocumentUploadResponse(
        document_id=document.id,
        source=filename,
        status="en_cours",
        chunks_count=0,
        origin="upload",
        uploaded_by=uploaded_by,
        uploaded_by_role=uploaded_by_role,
    )


@router.get("/documents/{document_id}/status", response_model=DocumentStatus)
def get_document_status(
    document_id: int,
    owner_role: str | None = None,
    db: Session = Depends(get_db),
):
    """Statut d'ingestion, message d'erreur et aperçu des 5 premiers chunks."""
    status = document_status(db, document_id, owner_role=owner_role)
    if status is None:
        raise HTTPException(status_code=404, detail="Document introuvable.")
    return status


@router.delete("/documents/{source:path}")
def remove_document(source: str, owner_role: str | None = None, db: Session = Depends(get_db)):
    """Delete an uploaded document and its chunks for the given role."""
    deleted = delete_document(db, source, owner_role=owner_role)
    if deleted == 0:
        raise HTTPException(status_code=404, detail=f"Document '{source}' introuvable.")
    return {"deleted_chunks": deleted, "source": source}
