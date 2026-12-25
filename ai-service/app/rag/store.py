"""Store the chunks in pgvector and search them by cosine distance."""

from datetime import datetime, timezone

from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import (
    HYBRID_ENABLED,
    HYBRID_KEEP_TOP,
    HYBRID_RRF_K,
    HYBRID_TRGM_THRESHOLD,
    HYBRID_WEIGHT_LEXICAL,
    HYBRID_WEIGHT_TRIGRAM,
    HYBRID_WEIGHT_VECTOR,
    MAX_DISTANCE,
    RETRIEVAL_CANDIDATES,
    RETRIEVAL_K,
)
from app.models.scenario import DocChunk, Document
from app.rag.arabic import norm_ar
from app.rag.chunker import Chunk
from app.rag.embeddings import embed
from app.rag.synonyms import expanded_terms


# ---------------------------------------------------------------------------
# Indexation
# ---------------------------------------------------------------------------


def replace_document(
    session: Session,
    source: str,
    chunks: list[Chunk],
    embeddings: list[list[float]],
    origin: str = "system",
    owner_role: str | None = None,
    uploaded_by: str | None = None,
    uploaded_by_role: str | None = None,
    file_hash: str | None = None,
) -> None:
    """Supprime les anciens chunks du document puis ré-indexe les nouveaux.

    La suppression et l'insertion sont dans la même transaction : si
    l'insertion échoue, les anciens chunks sont conservés.
    """
    if len(chunks) != len(embeddings):
        raise ValueError(f"{len(chunks)} chunks but {len(embeddings)} embeddings")

    eff_owner = owner_role or uploaded_by_role or ("system" if origin == "system" else "unknown")

    # Remplacement explicite : un fichier ré-ajouté ne laisse aucun ancien chunk.
    session.execute(
        delete(DocChunk).where(
            DocChunk.source == source,
            DocChunk.owner_role == eff_owner,
        )
    )

    # Un document table-aware peut produire plusieurs centaines de chunks. Un
    # seul INSERT multi-lignes dépasse alors la limite de paramètres de
    # PostgreSQL (65535) : on découpe en lots.
    batch_size = 50
    for start in range(0, len(chunks), batch_size):
        batch = list(zip(chunks[start : start + batch_size], embeddings[start : start + batch_size]))
        stmt = insert(DocChunk).values(
            [
                {
                    "source": source,
                    "chunk_index": start + i,
                    "section": chunk.section,
                    "measure_number": chunk.measure_number,
                    "content": chunk.text,
                    "content_norm": norm_ar(chunk.text),
                    "chunk_type": getattr(chunk, "chunk_type", "text"),
                    "file_hash": file_hash,
                    "origin": origin,
                    "owner_role": eff_owner,
                    "uploaded_by": uploaded_by,
                    "uploaded_by_role": uploaded_by_role,
                    "embedding": vector,
                }
                for i, (chunk, vector) in enumerate(batch)
            ]
        )
        session.execute(stmt)

    session.commit()


# ---------------------------------------------------------------------------
# Documents et statut d'ingestion
# ---------------------------------------------------------------------------


def get_or_create_document(
    session: Session,
    source: str,
    owner_role: str,
    origin: str = "upload",
    uploaded_by: str | None = None,
    uploaded_by_role: str | None = None,
    file_hash: str | None = None,
) -> Document:
    """Crée ou réinitialise la fiche de statut d'un document."""
    stmt = (
        insert(Document)
        .values(
            source=source,
            owner_role=owner_role,
            origin=origin,
            status="en_cours",
            error=None,
            file_hash=file_hash,
            chunks_count=0,
            uploaded_by=uploaded_by,
            uploaded_by_role=uploaded_by_role,
        )
        .on_conflict_do_update(
            index_elements=["source", "owner_role"],
            set_={
                "origin": origin,
                "status": "en_cours",
                "error": None,
                "file_hash": file_hash,
                "chunks_count": 0,
                "uploaded_by": uploaded_by,
                "uploaded_by_role": uploaded_by_role,
                "updated_at": func.now(),
            },
        )
        .returning(Document.id)
    )
    document_id = session.execute(stmt).scalar_one()
    session.commit()
    return session.get(Document, document_id)


def set_document_status(
    session: Session,
    document_id: int,
    status: str,
    *,
    error: str | None = None,
    chunks_count: int | None = None,
    file_hash: str | None = None,
) -> None:
    values: dict = {"status": status, "error": error, "updated_at": func.now()}
    if chunks_count is not None:
        values["chunks_count"] = chunks_count
    if file_hash is not None:
        values["file_hash"] = file_hash
    session.execute(update(Document).where(Document.id == document_id).values(**values))
    session.commit()


def document_status(
    session: Session,
    document_id: int,
    owner_role: str | None = None,
) -> dict | None:
    """Statut + aperçu des 5 premiers chunks (pour vérifier les tableaux)."""
    document = session.get(Document, document_id)
    if document is None:
        return None
    if owner_role is not None and document.owner_role != owner_role:
        return None

    preview_rows = session.execute(
        select(
            DocChunk.chunk_index,
            DocChunk.section,
            DocChunk.chunk_type,
            DocChunk.content,
        )
        .where(
            DocChunk.source == document.source,
            DocChunk.owner_role == document.owner_role,
        )
        .order_by(DocChunk.chunk_index)
        .limit(5)
    )
    preview = [
        {
            "chunk_index": row.chunk_index,
            "section": row.section,
            "type": row.chunk_type or "text",
            "text": row.content,
        }
        for row in preview_rows
    ]

    return {
        "document_id": document.id,
        "source": document.source,
        "status": document.status,
        "error": document.error,
        "chunks_count": document.chunks_count,
        "file_hash": document.file_hash,
        "origin": document.origin,
        "uploaded_by": document.uploaded_by,
        "uploaded_by_role": document.uploaded_by_role,
        "created_at": document.created_at,
        "updated_at": document.updated_at,
        "preview": preview,
    }


def list_documents(session: Session, owner_role: str | None = None) -> list[dict]:
    """Documents uploadés visibles pour un rôle, avec leur statut d'ingestion."""
    document_stmt = select(Document).where(Document.origin == "upload")
    if owner_role is not None:
        document_stmt = document_stmt.where(Document.owner_role == owner_role)
    documents = list(session.scalars(document_stmt))

    counts_stmt = (
        select(
            DocChunk.source,
            DocChunk.owner_role,
            func.count(DocChunk.id).label("chunks_count"),
            func.max(DocChunk.created_at).label("created_at"),
        )
        .where(DocChunk.origin == "upload")
        .group_by(DocChunk.source, DocChunk.owner_role)
    )
    if owner_role is not None:
        counts_stmt = counts_stmt.where(DocChunk.owner_role == owner_role)
    counts = {
        (row.source, row.owner_role): row for row in session.execute(counts_stmt)
    }

    result: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for document in documents:
        seen.add((document.source, document.owner_role))
        count = counts.get((document.source, document.owner_role))
        result.append(
            {
                "document_id": document.id,
                "source": document.source,
                "chunks_count": document.chunks_count
                if document.status == "pret"
                else int(count.chunks_count if count else 0),
                "origin": document.origin or "upload",
                "status": document.status,
                "error": document.error,
                "uploaded_by": document.uploaded_by,
                "uploaded_by_role": document.uploaded_by_role,
                "created_at": document.created_at,
            }
        )

    # Anciens documents indexés avant l'ajout de la table `documents`.
    for (source, role), count in counts.items():
        if (source, role) in seen:
            continue
        result.append(
            {
                "document_id": None,
                "source": source,
                "chunks_count": int(count.chunks_count),
                "origin": "upload",
                "status": "pret",
                "error": None,
                "uploaded_by": None,
                "uploaded_by_role": role,
                "created_at": count.created_at,
            }
        )

    result.sort(
        key=lambda item: item["created_at"]
        or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    return result


def delete_document(session: Session, source: str, owner_role: str | None = None) -> int:
    """Supprime tous les chunks d'un document uploadé, puis sa fiche de statut."""
    stmt = delete(DocChunk).where(DocChunk.source == source, DocChunk.origin == "upload")
    doc_stmt = delete(Document).where(Document.source == source, Document.origin == "upload")
    if owner_role is not None:
        stmt = stmt.where(DocChunk.owner_role == owner_role)
        doc_stmt = doc_stmt.where(Document.owner_role == owner_role)
    result = session.execute(stmt)
    session.execute(doc_stmt)
    session.commit()
    return result.rowcount or 0


def delete_document_by_id(
    session: Session, document_id: int, owner_role: str | None = None
) -> int:
    document = session.get(Document, document_id)
    if document is None:
        return 0
    if owner_role is not None and document.owner_role != owner_role:
        return 0
    return delete_document(session, document.source, document.owner_role)


def prune_missing(session: Session, sources: set[str]) -> int:
    """Delete system chunks whose document is no longer in doc-plan-ia."""
    if not sources:
        return 0
    result = session.execute(
        delete(DocChunk).where(DocChunk.origin == "system", DocChunk.source.not_in(sources))
    )
    session.execute(
        delete(Document).where(Document.origin == "system", Document.source.not_in(sources))
    )
    session.commit()
    return result.rowcount or 0


# ---------------------------------------------------------------------------
# Recherche hybride
# ---------------------------------------------------------------------------


def _filtrer_perimetre(
    stmt,
    source: str | None,
    sources: list[str] | None,
    owner_role: str | None,
    depots_seuls: bool = False,
):
    """Apply the same source/role filters to the vector and lexical queries."""
    if depots_seuls:
        stmt = stmt.where(DocChunk.origin == "upload")
    if source is not None:
        stmt = stmt.where(
            or_(DocChunk.source == source, DocChunk.source.endswith("/" + source))
        )

    if owner_role is not None:
        system_cond = DocChunk.origin == "system"
        if sources is None:
            upload_cond = and_(DocChunk.origin == "upload", DocChunk.owner_role == owner_role)
            stmt = stmt.where(or_(system_cond, upload_cond))
        elif len(sources) == 0:
            stmt = stmt.where(system_cond)
        else:
            upload_cond = and_(
                DocChunk.origin == "upload",
                DocChunk.owner_role == owner_role,
                DocChunk.source.in_(sources),
            )
            stmt = stmt.where(or_(system_cond, upload_cond))
    elif sources is not None:
        stmt = stmt.where(DocChunk.source.in_(sources))

    return stmt


def _greatest(expressions: list):
    return expressions[0] if len(expressions) == 1 else func.greatest(*expressions)


def _query_variants(query: str) -> list[str]:
    """Question normalisée + variantes du dictionnaire de synonymes."""
    normalized = norm_ar(query)
    if not normalized:
        return []
    variants = [normalized]
    for term in expanded_terms(normalized, limit=10):
        normalized_term = norm_ar(term)
        if normalized_term and normalized_term not in variants:
            variants.append(normalized_term)
    return variants[:11]


def _rrf_merge(
    ranked_lists: list[tuple[str, float, list]],
    limit: int,
) -> list[dict]:
    """Fuse ranked lists with Reciprocal Rank Fusion (RRF).

    Each list contributes ``weight / (RRF_K + rank)``. RRF avoids comparing
    cosine distances with ts_rank or trigram scores directly, which are not on
    the same scale.
    """
    scores: dict[tuple[str, str, int], float] = {}
    infos: dict[tuple[str, str, int], dict] = {}

    for kind, weight, rows in ranked_lists:
        for rank, row in enumerate(rows, start=1):
            key = (row.source, row.owner_role, row.chunk_index)
            scores[key] = scores.get(key, 0.0) + weight / (HYBRID_RRF_K + rank)
            info = infos.setdefault(
                key,
                {
                    "source": row.source,
                    "chunk_index": row.chunk_index,
                    "section": row.section,
                    "content": row.content,
                    "type": getattr(row, "chunk_type", "text") or "text",
                    "distance": float(row.distance),
                    "lexical": False,
                    "trigram": False,
                },
            )
            if kind == "lexical":
                info["lexical"] = True
            elif kind == "trigram":
                info["trigram"] = True

    ordered = sorted(infos.items(), key=lambda item: scores[item[0]], reverse=True)
    return [
        {**info, "rrf_rank": rank}
        for rank, (_, info) in enumerate(ordered[:limit], start=1)
    ]


def a_des_depots(session: Session, owner_role: str) -> bool:
    """Ce rôle a-t-il déposé au moins un document ? (évite une recherche inutile à chaque question)"""
    requete = select(DocChunk.id).where(DocChunk.origin == "upload", DocChunk.owner_role == owner_role).limit(1)
    return session.execute(requete).first() is not None


def search(
    session: Session,
    query: str,
    k: int = RETRIEVAL_K,
    source: str | None = None,
    max_distance: float = MAX_DISTANCE,
    sources: list[str] | None = None,
    owner_role: str | None = None,
    depots_seuls: bool = False,
) -> list[dict]:
    """Return k chunks fused from vector, full-text and trigram searches.

    ``depots_seuls`` : seulement les documents déposés par le compte (l'assistant lit les lois et le guide ailleurs,
    voir ``textes_cadm``).

    La question est normalisée avant l'embedding et la recherche lexicale. Les
    variantes bilingues du dictionnaire de synonymes élargissent la recherche
    plein texte / trigrammes sans diluer l'embedding de la question d'origine.
    """
    if owner_role is None and sources is not None and len(sources) == 0:
        return []

    variants = _query_variants(query)
    if not variants:
        return []

    query_vector = embed(variants[0])
    distance = DocChunk.embedding.cosine_distance(query_vector).label("distance")
    columns = (
        DocChunk.source,
        DocChunk.owner_role,
        DocChunk.chunk_index,
        DocChunk.section,
        DocChunk.content,
        DocChunk.chunk_type,
        distance,
    )
    limit = max(k, RETRIEVAL_CANDIDATES)
    content_ref = func.coalesce(DocChunk.content_norm, DocChunk.content)

    # 1. Dense vector candidates. The distance is not filtered here: lexical
    # hits above the threshold can still be rescued by RRF.
    vector_stmt = select(*columns).order_by(distance).limit(limit)
    vector_stmt = _filtrer_perimetre(vector_stmt, source, sources, owner_role, depots_seuls)

    # Fusion désactivable : on garde alors le comportement « vecteurs seuls »,
    # avec le même seuil de distance et le même top_k.
    if not HYBRID_ENABLED:
        rows = [
            row
            for row in session.execute(vector_stmt)
            if float(row.distance) <= max_distance
        ][:k]
        return [
            {
                "source": row.source,
                "chunk_index": row.chunk_index,
                "section": row.section,
                "content": row.content,
                "type": getattr(row, "chunk_type", "text") or "text",
                "distance": float(row.distance),
            }
            for row in rows
        ]

    # 2. Exact-term search on the generated tsvector column (content_norm).
    # « simple » keeps Arabic words intact; the French expression keeps French
    # stemming for the administrative vocabulary.
    q_simple = [func.plainto_tsquery("simple", variant) for variant in variants]
    q_french = [func.plainto_tsquery("french", variant) for variant in variants]
    ts_french = func.to_tsvector("french", content_ref)
    lexical_rank = _greatest(
        [func.ts_rank_cd(DocChunk.search_vector, q) for q in q_simple]
    ) + _greatest([func.ts_rank_cd(ts_french, q) for q in q_french])
    lexical_rank = lexical_rank.label("lexical_rank")
    lexical_cond = or_(
        *[DocChunk.search_vector.op("@@")(q) for q in q_simple],
        *[ts_french.op("@@")(q) for q in q_french],
    )
    lexical_stmt = (
        select(*columns, lexical_rank)
        .where(lexical_cond)
        .order_by(lexical_rank.desc(), distance)
        .limit(limit)
    )
    lexical_stmt = _filtrer_perimetre(lexical_stmt, source, sources, owner_role, depots_seuls)

    # 3. Trigram candidates for Arabic (and spelling variants). word_similarity
    # compares the query to the best matching word sequence inside the chunk.
    trigram_score = _greatest(
        [func.word_similarity(variant, content_ref) for variant in variants]
    )
    trigram = trigram_score.label("trigram")
    trigram_stmt = (
        select(*columns, trigram)
        .where(trigram_score >= HYBRID_TRGM_THRESHOLD)
        .order_by(trigram.desc(), distance)
        .limit(limit)
    )
    trigram_stmt = _filtrer_perimetre(trigram_stmt, source, sources, owner_role, depots_seuls)

    fused = _rrf_merge(
        [
            ("vector", HYBRID_WEIGHT_VECTOR, list(session.execute(vector_stmt))),
            ("lexical", HYBRID_WEIGHT_LEXICAL, list(session.execute(lexical_stmt))),
            ("trigram", HYBRID_WEIGHT_TRIGRAM, list(session.execute(trigram_stmt))),
        ],
        limit,
    )
    if not fused:
        return []

    # Keep a chunk when it is close enough, or when an exact lexical/trigram
    # list ranked it high in the fusion: that is the "threshold OR RRF" rule.
    rows: list[dict] = []
    for item in fused:
        exact = item["lexical"] or item["trigram"]
        if item["distance"] <= max_distance or (
            exact and item["rrf_rank"] <= HYBRID_KEEP_TOP
        ):
            rows.append(item)
        if len(rows) >= k:
            break

    return [
        {
            "source": r["source"],
            "chunk_index": r["chunk_index"],
            "section": r["section"],
            "content": r["content"],
            "type": r.get("type", "text"),
            "distance": r["distance"],
        }
        for r in rows
    ]
