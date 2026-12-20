"""Read the text of the corpus documents (PDF, DOCX, plain text) in AR/FR/EN."""

from io import BytesIO
from pathlib import Path
import unicodedata

from docx import Document
from pypdf import PdfReader

from app.rag.chunker import Chunk, split_text

try:
    import fitz  # PyMuPDF: cleaner extraction for Arabic RTL, French accents and English
except ImportError:
    fitz = None

SUPPORTED = {".pdf", ".docx", ".txt", ".md"}


def _normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", text).strip()


def _extract_pdf_bytes(data: bytes) -> str:
    if fitz is not None:
        with fitz.open(stream=data, filetype="pdf") as pdf:
            pages = [page.get_text("text", sort=True) or "" for page in pdf]
        return _normalize("\n\n".join(pages))
    reader = PdfReader(BytesIO(data))
    return _normalize("\n\n".join(page.extract_text() or "" for page in reader.pages))


def _extract_docx_bytes(data: bytes) -> str:
    doc = Document(BytesIO(data))
    parts = [p.text for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            cells = [" ".join(cell.text.split()) for cell in row.cells]
            line = " | ".join(c for c in cells if c)
            if line:
                parts.append(line)
    return _normalize("\n\n".join(parts))


def read_bytes(filename: str, data: bytes) -> str:
    """Extract normalized text from uploaded document bytes."""
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED:
        raise ValueError(f"Format non supporté ({suffix}). Formats acceptés : {', '.join(sorted(SUPPORTED))}")
    if suffix == ".pdf":
        return _extract_pdf_bytes(data)
    if suffix == ".docx":
        return _extract_docx_bytes(data)
    return _normalize(data.decode("utf-8", errors="ignore"))


def read_path(path: Path) -> str:
    """Extract normalized text from a file on disk."""
    return read_bytes(path.name, path.read_bytes())


def chunk_bytes(filename: str, data: bytes) -> list[Chunk]:
    """Chunk a document: table-aware for DOCX, plain overlapping text otherwise."""
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED:
        raise ValueError(f"Format non supporté ({suffix}). Formats acceptés : {', '.join(sorted(SUPPORTED))}")
    if suffix == ".docx":
        from app.rag.docx_chunker import chunk_docx

        return chunk_docx(data)
    return split_text(read_bytes(filename, data))


def chunk_path(path: Path) -> list[Chunk]:
    """Chunk a file on disk with the same rules as an upload."""
    return chunk_bytes(path.name, path.read_bytes())
