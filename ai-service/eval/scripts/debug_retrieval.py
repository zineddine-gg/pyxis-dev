#!/usr/bin/env python3
"""Diagnostic de la recherche documentaire ORSEC.

Affiche les meilleurs chunks pour une question, leur distance cosine, leur
document source et leur texte, puis indique si le seuil de distance les filtre.

Le script ne modifie rien : il interroge la base telle qu'elle est ingérée.

Utilisation (depuis la racine du dépôt) :

    python ai-service/eval/scripts/debug_retrieval.py "مسؤول مقياس الأشغال العمومية"
    python ai-service/eval/scripts/debug_retrieval.py "responsable mesure travaux publics" -k 10

Dans le conteneur ai-service :

    docker compose exec ai-service python /app/scripts_dbg/debug_retrieval.py "..."

Ou avec le script monté :

    docker compose run --rm --no-deps \
        -v "$PWD/ai-service/eval/scripts:/app/scripts_dbg:ro" \
        ai-service python /app/scripts_dbg/debug_retrieval.py "..."
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

# Permet d'exécuter le script depuis la racine du dépôt avec le venv local,
# ou depuis un montage /app/scripts_dbg dans le conteneur ai-service.
_here = Path(__file__).resolve()
_candidates = [_here.parents[2], _here.parents[1], Path("/app")]
AI_SERVICE_DIR = next(
    (p for p in _candidates if (p / "app" / "core").is_dir()), _here.parents[2]
)
if str(AI_SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(AI_SERVICE_DIR))


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Diagnostic de la recherche RAG ORSEC")
    parser.add_argument("question", nargs="+", help="Question à tester (entre guillemets)")
    parser.add_argument("-k", "--k", type=int, default=8, help="Nombre de chunks à afficher (défaut : 8)")
    parser.add_argument(
        "--max-distance",
        type=float,
        default=None,
        help="Seuil de distance (défaut : MAX_DISTANCE de la configuration)",
    )
    parser.add_argument("--source", default=None, help="Filtrer sur un document source")
    parser.add_argument("--owner-role", default=None, help="Rôle pour isoler les uploads")
    parser.add_argument(
        "--no-search",
        action="store_true",
        help="Ne pas exécuter app.rag.store.search (montre uniquement les distances brutes)",
    )
    return parser.parse_args()


def _run(question: str, args: argparse.Namespace) -> None:
    from sqlalchemy import select

    from app.core.config import MAX_DISTANCE
    from app.core.db import SessionLocal
    from app.models.scenario import DocChunk
    from app.rag.embeddings import embed

    max_distance = MAX_DISTANCE if args.max_distance is None else args.max_distance
    vector = embed(question)
    distance = DocChunk.embedding.cosine_distance(vector).label("distance")

    stmt = select(
        DocChunk.source,
        DocChunk.chunk_index,
        DocChunk.section,
        DocChunk.content,
        distance,
    ).order_by(distance).limit(args.k)
    if args.source:
        stmt = stmt.where(DocChunk.source.endswith(args.source))

    print("=" * 100)
    print(f"QUESTION : {question}")
    print(f"Seuil MAX_DISTANCE : {max_distance:.4f}   top_k affiché : {args.k}")
    print("=" * 100)

    with SessionLocal() as session:
        rows = list(session.execute(stmt))
        if not rows:
            print("Aucun chunk en base. Lancer : docker compose run --rm ingest")
            return

        retenus = 0
        for rank, row in enumerate(rows, start=1):
            d = float(row.distance)
            passed = d <= max_distance
            retenus += int(passed)
            marker = "RETENU " if passed else "FILTRÉ "
            print(
                f"\n#{rank:02d} [{marker}] distance={d:.4f}  source={row.source}  "
                f"chunk={row.chunk_index}  section={row.section or '-'}"
            )
            print("-" * 100)
            print(row.content)

        print("\n" + "=" * 100)
        print(
            f"BILAN DISTANCE : {retenus}/{len(rows)} chunks passent le seuil "
            f"{max_distance:.4f} (sur les {len(rows)} plus proches)."
        )
        if retenus == 0:
            print("=> Le bon chunk est peut-être présent mais FILTRÉ par le seuil.")
        elif retenus < len(rows):
            print("=> Certains chunks proches sont filtrés par le seuil ; vérifier s'ils sont utiles.")
        else:
            print("=> Aucun des chunks affichés n'est filtré par le seuil.")

        if not args.no_search:
            from app.rag.store import search

            print("\n" + "=" * 100)
            print("RÉSULTAT DE app.rag.store.search() (seuil + fusion lexicale)")
            print("=" * 100)
            kwargs: dict = {"k": args.k, "source": args.source, "max_distance": max_distance}
            if args.owner_role:
                kwargs["owner_role"] = args.owner_role
            results = search(session, question, **kwargs)
            if not results:
                print("search() ne retourne AUCUN chunk (seuil trop strict ou pas de correspondance).")
            else:
                for rank, chunk in enumerate(results, start=1):
                    print(
                        f"\n#{rank:02d} distance={chunk.get('distance', 0):.4f}  "
                        f"source={chunk['source']}  chunk={chunk['chunk_index']}  "
                        f"section={chunk.get('section') or '-'}"
                    )
                    print("-" * 100)
                    print(chunk["content"])


def main() -> int:
    args = _parse_args()
    question = " ".join(args.question)
    # Le script est aussi exécutable depuis ai-service/ : la config pointe alors
    # sur ../doc-plan-ia, ce qui n'a pas d'incidence pour une simple recherche.
    if "DATABASE_URL" not in os.environ:
        print(
            "Attention : DATABASE_URL n'est pas défini. Utiliser le conteneur ai-service "
            "ou exporter DATABASE_URL.",
            file=sys.stderr,
        )
    _run(question, args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
