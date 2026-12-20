"""Conversion d'un document déposé en blocs structurés.

Chaque bloc respecte la forme demandée par le pipeline d'ingestion :

    {"type": "text" | "row", "text": str, "section": str, "source": str}

Les tableaux ne sont plus aplatis : une ligne de tableau devient un bloc `row`
qui répète l'en-tête de colonne et, si elle existe, la section courante. Cela
préserve le lien entre un intitulé de mesure et le nom/téléphone du responsable
qui se trouve sur la même ligne.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Literal, TypedDict

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

BlockType = Literal["text", "row"]


class Block(TypedDict):
    """Unité de base produite par la conversion."""

    type: BlockType
    text: str
    section: str
    source: str


SUPPORTED = {".docx", ".doc", ".pdf", ".md", ".txt", ".xlsx"}

_HEADING_STYLE = re.compile(r"^(heading|titre)\s*\d*$", re.IGNORECASE)
_TITLE_STYLES = {"title", "titre", "titre du document"}


def _clean_inline(text: str | None) -> str:
    """Réduit les espaces/retours d'une cellule ou d'un paragraphe."""
    return " ".join((text or "").split())


def _source_name(path: Path) -> str:
    return path.name


def _make_block(
    block_type: BlockType,
    text: str,
    section: str,
    source: str,
) -> Block:
    return {
        "type": block_type,
        "text": text,
        "section": _clean_inline(section),
        "source": source,
    }


def convert(path: str | Path) -> list[Block]:
    """Convertit `path` en blocs `text` / `row`.

    Lève `FileNotFoundError` si le fichier n'existe pas et `ValueError` pour un
    format non pris en charge.
    """
    document = Path(path)
    if not document.is_file():
        raise FileNotFoundError(f"Document introuvable : {document}")

    suffix = document.suffix.lower()
    if suffix == ".docx":
        return _convert_docx(document)
    if suffix == ".doc":
        return _convert_doc(document)
    if suffix == ".pdf":
        return _convert_pdf(document)
    if suffix in {".md", ".txt"}:
        return _convert_plain_text(document)
    if suffix == ".xlsx":
        return _convert_xlsx(document)

    formats = ", ".join(sorted(SUPPORTED))
    raise ValueError(
        f"Format non supporté : '{suffix or '(sans extension)'}'. "
        f"Formats acceptés : {formats}."
    )


# ---------------------------------------------------------------------------
# DOCX
# ---------------------------------------------------------------------------


def _iter_docx_body(document) -> Iterable[Paragraph | Table]:
    """Parcourt paragraphes et tableaux dans l'ordre réel du document."""
    body = document.element.body
    for child in body.iterchildren():
        if child.tag == qn("w:p"):
            yield Paragraph(child, document)
        elif child.tag == qn("w:tbl"):
            yield Table(child, document)


def _is_heading(paragraph: Paragraph) -> bool:
    style = paragraph.style
    name = _clean_inline(getattr(style, "name", ""))
    style_id = _clean_inline(getattr(style, "style_id", ""))
    for candidate in (name, style_id):
        if not candidate:
            continue
        lowered = candidate.lower()
        if _HEADING_STYLE.match(lowered) or lowered in _TITLE_STYLES:
            return True
    return False


def _unique_cell_texts(row) -> list[str]:
    """Textes de cellule sans répétition des cellules fusionnées horizontalement."""
    values: list[str] = []
    seen: set[int] = set()
    for cell in row.cells:
        key = id(cell._tc)
        if key in seen:
            continue
        seen.add(key)
        value = _clean_inline(cell.text)
        if value:
            values.append(value)
    return values


def _header_index(rows: list[list[str]]) -> int | None:
    """Repère la ligne d'en-tête, en tolérant un titre fusionné au-dessus.

    Un tableau peut commencer par une ligne de titre fusionnée sur toute la
    largeur. On choisit donc, parmi les trois premières lignes, celle qui porte
    le plus de cellules distinctes. Une ligne d'un seul libellé est considérée
    comme un tableau sans en-tête.
    """
    candidates = rows[:3]
    if not candidates:
        return None
    best_index = max(
        range(len(candidates)),
        key=lambda index: (len(candidates[index]), -index),
    )
    if len(candidates[best_index]) < 2:
        return None
    return best_index


def _row_pairs(header_row, row) -> list[str]:
    """Construit `en-tête: valeur` en ignorant les cellules fusionnées vides."""
    pairs: list[str] = []
    seen: set[int] = set()
    for header_cell, data_cell in zip(header_row.cells, row.cells):
        key = id(data_cell._tc)
        if key in seen:
            continue
        seen.add(key)
        value = _clean_inline(data_cell.text)
        if not value:
            continue
        header = _clean_inline(header_cell.text)
        pair = f"{header}: {value}" if header else value
        if pairs and pairs[-1] == pair:
            continue
        pairs.append(pair)
    return pairs


def _row_block(
    pairs: list[str],
    section: str,
    source: str,
) -> Block | None:
    parts = ([section] if section else []) + pairs
    text = " | ".join(part for part in parts if part)
    if not text:
        return None
    return _make_block("row", text, section, source)


def _table_blocks(table: Table, section: str, source: str) -> list[Block]:
    rows = [row for row in table.rows if _unique_cell_texts(row)]
    if not rows:
        return []

    scored = [_unique_cell_texts(row) for row in rows]
    header_index = _header_index(scored)
    blocks: list[Block] = []

    if header_index is None:
        for row in rows:
            block = _row_block(_unique_cell_texts(row), section, source)
            if block:
                blocks.append(block)
        return blocks

    header_row = rows[header_index]
    for row in rows[header_index + 1 :]:
        block = _row_block(_row_pairs(header_row, row), section, source)
        if block:
            blocks.append(block)
    return blocks


def _convert_docx(path: Path, source: str | None = None) -> list[Block]:
    document = Document(str(path))
    source = source or _source_name(path)
    section = ""
    blocks: list[Block] = []

    for item in _iter_docx_body(document):
        if isinstance(item, Paragraph):
            text = _clean_inline(item.text)
            if not text:
                continue
            if _is_heading(item):
                section = text
            blocks.append(_make_block("text", text, section, source))
        else:
            blocks.extend(_table_blocks(item, section, source))

    return blocks


def convert_docx(path: str | Path, source: str | None = None) -> list[Block]:
    """Point d'entrée public pour les tests et les conversions DOCX directes."""
    return _convert_docx(Path(path), source)


# ---------------------------------------------------------------------------
# DOC (LibreOffice)
# ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def _soffice_binary() -> str | None:
    for candidate in ("soffice", "libreoffice"):
        found = shutil.which(candidate)
        if found:
            return found
    return None


def _convert_doc(path: Path) -> list[Block]:
    binary = _soffice_binary()
    if binary is None:
        raise RuntimeError(
            "Conversion .doc impossible : LibreOffice ('soffice') est introuvable. "
            "Installer LibreOffice ou enregistrer le document au format .docx."
        )

    with tempfile.TemporaryDirectory(prefix="cadm-doc-") as directory:
        output_dir = Path(directory)
        environment = {**os.environ, "HOME": str(output_dir)}
        try:
            subprocess.run(
                [
                    binary,
                    "--headless",
                    "--norestore",
                    "--nolockcheck",
                    "--convert-to",
                    "docx",
                    "--outdir",
                    str(output_dir),
                    str(path),
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=180,
                env=environment,
            )
        except subprocess.CalledProcessError as exc:
            detail = _clean_inline(exc.stderr or exc.stdout or str(exc))
            raise RuntimeError(f"Échec de la conversion .doc via LibreOffice : {detail}") from exc
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("La conversion .doc via LibreOffice a dépassé 180 secondes.") from exc

        converted = output_dir / f"{path.stem}.docx"
        if not converted.exists():
            candidates = sorted(output_dir.glob("*.docx"))
            if not candidates:
                raise RuntimeError("LibreOffice n'a produit aucun fichier .docx.")
            converted = candidates[0]

        return _convert_docx(converted, source=_source_name(path))


# ---------------------------------------------------------------------------
# PDF (+ OCR si page sans texte)
# ---------------------------------------------------------------------------


def _pymupdf():
    try:
        import pymupdf  # type: ignore
    except ImportError:  # PyMuPDF < 1.24 expose encore `fitz`
        import fitz as pymupdf  # type: ignore
    return pymupdf


@lru_cache(maxsize=1)
def _tesseract_languages() -> set[str]:
    binary = shutil.which("tesseract")
    if binary is None:
        return set()
    try:
        result = subprocess.run(
            [binary, "--list-langs"],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return set()
    return {
        line.strip()
        for line in result.stdout.splitlines()
        if line.strip() and not line.lower().startswith("list of available")
    }


def _ocr_page(page) -> str:
    binary = shutil.which("tesseract")
    if binary is None:
        return ""

    languages = _tesseract_languages()
    selected = [language for language in ("ara", "fra") if language in languages]
    command = [binary, "", "stdout"]
    if selected:
        command.extend(["-l", "+".join(selected)])

    with tempfile.TemporaryDirectory(prefix="cadm-ocr-") as directory:
        image = Path(directory) / "page.png"
        pixmap = page.get_pixmap(dpi=300)
        pixmap.save(str(image))
        command[1] = str(image)
        try:
            result = subprocess.run(
                command,
                check=True,
                capture_output=True,
                text=True,
                timeout=180,
            )
        except (OSError, subprocess.SubprocessError):
            return ""
    return result.stdout or ""


def _convert_pdf(path: Path) -> list[Block]:
    pymupdf = _pymupdf()
    source = _source_name(path)
    blocks: list[Block] = []

    with pymupdf.open(str(path)) as document:
        for number, page in enumerate(document, start=1):
            text = page.get_text("text", sort=True) or ""
            if not text.strip():
                text = _ocr_page(page)
            text = text.strip()
            if not text:
                continue
            blocks.append(_make_block("text", text, f"Page {number}", source))

    return blocks


# ---------------------------------------------------------------------------
# Markdown / texte
# ---------------------------------------------------------------------------


def _convert_plain_text(path: Path) -> list[Block]:
    text = path.read_text(encoding="utf-8", errors="ignore").strip()
    if not text:
        return []
    return [_make_block("text", text, "", _source_name(path))]


# ---------------------------------------------------------------------------
# XLSX
# ---------------------------------------------------------------------------


def _cell_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return _clean_inline(str(value))


def _sheet_rows(sheet) -> list[list[str]]:
    rows: list[list[str]] = []
    for values in sheet.iter_rows(values_only=True):
        row = [_cell_text(value) for value in values]
        if any(row):
            while row and not row[-1]:
                row.pop()
            rows.append(row)
    return rows


def _convert_xlsx(path: Path) -> list[Block]:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:  # pragma: no cover - dépendance déclarée
        raise RuntimeError("openpyxl est requis pour convertir les fichiers .xlsx.") from exc

    source = _source_name(path)
    blocks: list[Block] = []
    workbook = load_workbook(str(path), read_only=True, data_only=True)
    try:
        for sheet in workbook.worksheets:
            rows = _sheet_rows(sheet)
            if not rows:
                continue
            header_index = _header_index(rows)
            if header_index is None:
                for row in rows:
                    block = _row_block(row, sheet.title, source)
                    if block:
                        blocks.append(block)
                continue

            header = rows[header_index]
            for row in rows[header_index + 1 :]:
                pairs = [
                    f"{header[index]}: {value}" if index < len(header) and header[index] else value
                    for index, value in enumerate(row)
                    if value
                ]
                block = _row_block(pairs, sheet.title, source)
                if block:
                    blocks.append(block)
    finally:
        workbook.close()
    return blocks
