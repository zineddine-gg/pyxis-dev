"""Configuration of the AI service, read from environment variables."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]  # ai-service/


def _path(name: str, default: Path) -> Path:
    raw = os.getenv(name)
    return Path(raw).expanduser() if raw else default


def _bool(name: str, default: bool) -> bool:
    """Lit un booléen d'environnement (1/true/yes/on, insensible à la casse)."""
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on", "oui"}


DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://cadm:changer-moi@localhost:5432/cadm_ai",
)

OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
EMBED_MODEL = os.getenv("EMBED_MODEL", "bge-m3")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen2.5:3b")

# Must match the vector(N) column in migrations/001_init.sql.
EMBED_DIM = int(os.getenv("EMBED_DIM", "1024"))

CORPUS_DIR = _path("CORPUS_DIR", BASE_DIR.parent / "doc-plan-ia")
MIGRATIONS_DIR = _path("MIGRATIONS_DIR", BASE_DIR / "migrations")
# Fichiers déposés depuis l'application, conservés pour la ré-ingestion.
UPLOADS_DIR = _path("UPLOADS_DIR", BASE_DIR / "uploads")

LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "180"))
LLM_CONCURRENCY = int(os.getenv("LLM_CONCURRENCY", "1"))
# Fenêtre de lecture minimale, la même pour toutes les fonctions : Ollama recharge le modèle quand elle change. Sur une
# petite carte (6 Go), 4096 ; l'assistant lit alors deux fois moins de texte (TEXTES_BUDGET).
LLM_NUM_CTX = int(os.getenv("LLM_NUM_CTX", "8192"))

# Textes de l'assistant (lois, guide, consignes) : voir textes/LISEZMOI.md et app/rag/textes_cadm.py.
# TEXTES_RECHERCHE=false : l'assistant reprend la recherche dans la base.
TEXTES_RECHERCHE = _bool("TEXTES_RECHERCHE", True)
TEXTES_DIR = _path("TEXTES_DIR", BASE_DIR / "textes")
INDEX_DIR = _path("INDEX_DIR", BASE_DIR / "index")
TEXTES_BUDGET = int(os.getenv("TEXTES_BUDGET", "7000" if LLM_NUM_CTX >= 8192 else "3500"))

RETRIEVAL_K = int(os.getenv("TOP_K", os.getenv("RETRIEVAL_K", "6")))
# Alias explicite pour la documentation : nombre d'extraits renvoyés/analysés.
TOP_K = RETRIEVAL_K
MAX_DISTANCE = float(os.getenv("MAX_DISTANCE", "0.78"))

# Hybrid retrieval: vector search + PostgreSQL full-text + trigrams (Arabic).
# Each list is fused with Reciprocal Rank Fusion. HYBRID_ENABLED=false restores
# a pure vector search (useful for comparison or when pg_trgm is unavailable).
HYBRID_ENABLED = _bool("HYBRID_ENABLED", True)
RETRIEVAL_CANDIDATES = int(os.getenv("RETRIEVAL_CANDIDATES", "40"))
HYBRID_RRF_K = int(os.getenv("HYBRID_RRF_K", "60"))
HYBRID_WEIGHT_VECTOR = float(os.getenv("HYBRID_WEIGHT_VECTOR", "1.0"))
HYBRID_WEIGHT_LEXICAL = float(os.getenv("HYBRID_WEIGHT_LEXICAL", "1.0"))
HYBRID_WEIGHT_TRIGRAM = float(os.getenv("HYBRID_WEIGHT_TRIGRAM", "1.0"))
HYBRID_TRGM_THRESHOLD = float(os.getenv("HYBRID_TRGM_THRESHOLD", "0.30"))
# A chunk above MAX_DISTANCE is still kept if a lexical/trigram list ranks it
# this high in the fused result (exact names, rare Arabic terms...).
HYBRID_KEEP_TOP = int(os.getenv("HYBRID_KEEP_TOP", "4"))
