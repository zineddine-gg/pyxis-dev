"""Pipeline d'ingestion unique : convertir → normaliser → découper → indexer.

Le même code sert à l'upload depuis l'application et à la commande
``python -m scripts.ingest``. Un bloc ``row`` (une ligne de tableau) devient
toujours un chunk entier : seule la ligne est découpée, jamais le responsable
de son intitulé de mesure.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from app.core.db import SessionLocal
from app.rag.arabic import norm_ar
from app.rag.chunker import MAX_CHARS, OVERLAP, Chunk, split_text
from app.rag.embeddings import embed_many
from app.rag.store import (
    get_or_create_document,
    replace_document,
    set_document_status,
)
from app.rag.synonyms import enrich_measure
from ingest.converters import Block, convert

# Numéro de mesure dans les titres arabes : « بطاقة رقم 09-08 ».
_MEASURE_NUMBER = re.compile(r"رقم\s*([0-9٠-٩]+(?:[-–][0-9٠-٩]+)*)")
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def file_sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _measure_number(section: str | None) -> str | None:
    if not section:
        return None
    match = _MEASURE_NUMBER.search(section)
    if not match:
        return None
    return norm_ar(match.group(1)).translate(_ARABIC_DIGITS)


def _row_chunk(block: Block) -> Chunk:
    section = (block.get("section") or "").strip()
    text = (block.get("text") or "").strip()

    if section:
        body = text
        if body.startswith(section):
            body = body[len(section) :].lstrip(" |")
        header = enrich_measure(section, text)
        parts = [section]
        if header:
            parts.append(header)
        if body:
            parts.append(body)
        text = "\n".join(parts)
    else:
        header = enrich_measure(text)
        if header:
            text = f"{header}\n{text}"

    return Chunk(
        section=section or None,
        text=text,
        measure_number=_measure_number(section),
        chunk_type="row",
    )


_MEASURE_TITLE = re.compile(
    r"(الموارد\s+المسخرة\s+من\s+طرف\s+(?:كل\s+)?مقياس"
    r"|بطاق[ةه]\s*رقم"
    r"|من\s+طرف\s+كل\s+مقياس"
    r"|لكافه?\s+المقاييس)"
)


def _looks_like_measure_title(text: str) -> bool:
    return bool(_MEASURE_TITLE.search(norm_ar(text)))


def chunks_from_blocks(
    blocks: list[Block],
    source: str,
    *,
    max_chars: int = MAX_CHARS,
    overlap: int = OVERLAP,
) -> list[Chunk]:
    """Transforme les blocs du convertisseur en chunks prêts pour l'indexation."""
    chunks: list[Chunk] = []
    seen_texts: set[str] = set()
    current_measure: str | None = None
    previous_section: str | None = None

    def append(chunk: Chunk) -> None:
        # Le corpus contient des cartes recopiées à l'identique (versions
        # successives du même plan). Les indexer plusieurs fois remplit les
        # candidats vectoriels de doublons et masque les lignes utiles.
        key = norm_ar(chunk.text)
        if key and key in seen_texts:
            return
        if key:
            seen_texts.add(key)
        chunks.append(chunk)

    for block in blocks:
        text = (block.get("text") or "").strip()
        if not text:
            continue

        block_section = (block.get("section") or "").strip() or None

        if block.get("type") == "row":
            # Une ligne de tableau = un chunk, jamais coupé. Si le titre de la
            # mesure n'était pas un style Word « Titre », il a été repéré dans
            # le texte précédent : on l'utilise pour que le responsable reste
            # attaché à sa mesure.
            section = current_measure or block_section
            row = dict(block)
            row["section"] = section or ""
            if section and not text.startswith(section):
                row["text"] = f"{section} | {text}"
            append(_row_chunk(row))
            continue

        # Détection d'un titre de mesure même sans style Word « Titre ».
        if _looks_like_measure_title(text):
            current_measure = text
        elif block_section and block_section != previous_section:
            # Nouvelle section de document : la mesure précédente est terminée.
            current_measure = None
        previous_section = block_section

        section = current_measure or block_section
        for chunk in split_text(text, max_chars=max_chars, overlap=overlap):
            append(
                Chunk(
                    section=chunk.section or section,
                    text=chunk.text,
                    measure_number=_measure_number(chunk.section or section),
                    chunk_type="text",
                )
            )

    return chunks


def ingest_file(
    path: str | Path,
    *,
    source: str | None = None,
    origin: str = "upload",
    owner_role: str | None = None,
    uploaded_by: str | None = None,
    uploaded_by_role: str | None = None,
    document_id: int | None = None,
) -> dict:
    """Convertit, normalise, découpe, calcule les embeddings puis sauvegarde.

    Le statut du document passe par ``en_cours`` → ``pret`` (ou ``erreur`` avec
    un message lisible). La fonction est synchrone : FastAPI l'exécute dans une
    tâche de fond, la commande d'ingestion l'appelle directement.
    """
    document_path = Path(path)
    if not document_path.is_file():
        raise FileNotFoundError(f"Document introuvable : {document_path}")

    source = source or document_path.name
    if owner_role is None:
        owner_role = "system" if origin == "system" else (uploaded_by_role or "unknown")

    file_hash = file_sha256(document_path)

    with SessionLocal() as session:
        document = get_or_create_document(
            session,
            source=source,
            owner_role=owner_role,
            origin=origin,
            uploaded_by=uploaded_by,
            uploaded_by_role=uploaded_by_role,
            file_hash=file_hash,
        )
        document_id = document_id or document.id
        set_document_status(session, document.id, "en_cours", file_hash=file_hash)

    try:
        blocks = convert(document_path)
        chunks = chunks_from_blocks(blocks, source)
        if not chunks:
            raise ValueError(
                "Aucun texte extractible trouvé dans ce document "
                "(PDF scanné sans OCR ?)."
            )

        # Les embeddings sont calculés sur le texte normalisé, le texte original
        # restant stocké pour l'affichage et le contexte envoyé au LLM.
        vectors = embed_many([norm_ar(chunk.text) for chunk in chunks])

        with SessionLocal() as session:
            replace_document(
                session,
                source=source,
                chunks=chunks,
                embeddings=vectors,
                origin=origin,
                owner_role=owner_role,
                uploaded_by=uploaded_by,
                uploaded_by_role=uploaded_by_role,
                file_hash=file_hash,
            )
            set_document_status(
                session,
                document_id,
                "pret",
                chunks_count=len(chunks),
                file_hash=file_hash,
            )

        preview = [
            {
                "chunk_index": index,
                "section": chunk.section,
                "type": chunk.chunk_type,
                "text": chunk.text,
            }
            for index, chunk in enumerate(chunks[:5])
        ]
        return {
            "document_id": document_id,
            "source": source,
            "status": "pret",
            "chunks_count": len(chunks),
            "file_hash": file_hash,
            "preview": preview,
        }
    except Exception as exc:
        with SessionLocal() as session:
            set_document_status(
                session,
                document_id,
                "erreur",
                error=str(exc),
                chunks_count=0,
            )
        raise
