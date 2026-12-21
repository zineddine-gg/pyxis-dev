"""Index the corpus into pgvector. Run with: python -m scripts.ingest

Suite 12, tâche 94 (Docker) : ``python -m scripts.ingest --si-vide`` n'indexe que si aucun texte officiel (origine
« system ») n'est encore en base ; utilisé à chaque démarrage par le service « ia-textes » de docker-compose.yml.
"""

import sys
import traceback

from sqlalchemy import text

from app.core.config import CORPUS_DIR
from app.core.db import SessionLocal, init_db
from app.rag.ingestion import ingest_file
from app.rag.store import prune_missing
from ingest.converters import SUPPORTED


def textes_officiels_indexes() -> int:
    """Nombre de morceaux de textes officiels déjà en base (0 si la table n'existe pas encore)."""
    init_db()
    with SessionLocal() as session:
        return session.execute(
            text("SELECT COUNT(*) FROM doc_chunks WHERE origin = 'system'")
        ).scalar_one()


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--si-vide" in argv:
        deja = textes_officiels_indexes()
        if deja:
            print(f"Textes officiels déjà indexés ({deja} morceaux) : rien à faire.")
            return 0
    files = [p for p in sorted(CORPUS_DIR.rglob("*")) if p.is_file() and p.suffix.lower() in SUPPORTED]
    if not files:
        print(f"No supported files in {CORPUS_DIR} ({', '.join(sorted(SUPPORTED))})")
        return 1

    init_db()
    ok, failed = 0, 0
    seen: set[str] = set()

    for path in files:
        source = str(path.relative_to(CORPUS_DIR))
        seen.add(source)
        try:
            result = ingest_file(path, source=source, origin="system")
        except Exception as exc:
            failed += 1
            print(f"Failed to ingest {source}: {exc}")
            traceback.print_exc(limit=1)
            continue

        ok += 1
        print(f"Ingested {source}: {result['chunks_count']} chunks")

    with SessionLocal() as session:
        pruned = prune_missing(session, seen) if ok else 0

    print(f"\nDone: {ok} file(s) ingested, {failed} failed, {len(files)} seen.")
    if pruned:
        print(f"Removed {pruned} chunk(s) from documents no longer in {CORPUS_DIR}.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
