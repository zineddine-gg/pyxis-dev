"""Chunking DOCX table-aware, pour ne pas perdre l'intitulé d'une mesure.

Les tableaux Word des plans ORSEC contiennent les responsables, suppléants,
fonctions et téléphones. Les aplatir puis les découper sépare l'intitulé de la
mesure de ses lignes. Ici, chaque ligne de responsable devient un chunk
autonome qui répète l'intitulé de la mesure, avec un en-tête bilingue de
synonymes (arabe/français). Les autres tableaux sont regroupés par blocs
cohérents. Le texte libre reste découpé par `split_text` avec recouvrement.
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from io import BytesIO

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.rag.chunker import MAX_CHARS, Chunk, split_text
from app.rag.synonyms import synonym_groups

_TATWEEL = "\u0640"
_ARABIC_DIACRITICS = re.compile(r"[\u0617-\u061A\u064B-\u0652\u0670\u06D6-\u06ED]")
# Le mot « بطاقة » contient souvent des tatweels : on repère donc « رقم ».
_MEASURE_NUMBER = re.compile(r"رقم\s*([0-9٠-٩]+(?:[-–][0-9٠-٩]+)*)")
_PERSON_PREFIX = re.compile(
    r"^(?:ال)?(مسؤول|مستخلف|responsable|suppléant|suppleant|adjoint)"
    r"(?:\s*[0-9٠-٩]+)?\s*[:\-–]?\s*(.*)$",
    re.IGNORECASE,
)
_PHONE_CHARS = re.compile(r"[^0-9٠-٩/+ ().-]")


def _normalize(text: str) -> str:
    """Normalisation pour la recherche de synonymes uniquement."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.replace(_TATWEEL, "")
    text = _ARABIC_DIACRITICS.sub("", text)
    text = (
        text.replace("أ", "ا")
        .replace("إ", "ا")
        .replace("آ", "ا")
        .replace("ى", "ي")
        .replace("ة", "ه")
    )
    return " ".join(text.lower().split())


@lru_cache(maxsize=1)
def _synonyms() -> list[dict]:
    """Groupes du fichier de configuration unique `config/synonyms.yaml`."""
    return [
        {
            "key": group["key"],
            "fr": group["fr"],
            "ar": group["ar"],
            "terms": [_normalize(term) for term in group["terms"]],
        }
        for group in synonym_groups()
    ]


def _clean(text: str) -> str:
    return " ".join((text or "").split())


def _clean_row(row) -> list[str]:
    return [_clean(cell.text) for cell in row.cells]


def _is_phone(value: str) -> bool:
    if not value:
        return False
    digits = _PHONE_CHARS.sub("", value)
    return sum(ch.isdigit() or "\u0660" <= ch <= "\u0669" for ch in digits) >= 6


def _value(row: list[str], index: int | None) -> str:
    if index is None or index < 0 or index >= len(row):
        return ""
    return row[index].strip()


def _header_row_count(rows: list[list[str]]) -> int:
    """Repère les 1 à 3 lignes d'en-tête (certains tableaux ont des sous-en-têtes)."""
    markers = (
        "الاسم و اللقب",
        "المنصب في المقياس",
        "الوحدة او المؤسسة",
        "عنوان المسؤول",
        "هاتف المكتب",
        "الهاتف النقال",
    )
    sub_markers = ("المكتب", "النقال", "البريد الالكتروني", "عنوان المسؤول")
    count = 0
    for index in range(min(3, len(rows))):
        text = _normalize(" ".join(rows[index]))
        if any(marker in text for marker in markers):
            count = index + 1
        elif count and any(marker in text for marker in sub_markers):
            count = index + 1
        else:
            break
    return count


def _columns(rows: list[list[str]], header_count: int) -> dict[str, int | None]:
    width = max((len(row) for row in rows[:header_count]), default=0)
    headers = [
        _normalize(" ".join(rows[r][c] for r in range(header_count) if c < len(rows[r])))
        for c in range(width)
    ]

    def find(*patterns: str, exclude: tuple[str, ...] = ()) -> int | None:
        normalized = [_normalize(pattern) for pattern in patterns]
        excluded = tuple(_normalize(pattern) for pattern in exclude)
        for index, header in enumerate(headers):
            if any(pattern in header for pattern in normalized) and not any(
                pattern in header for pattern in excluded
            ):
                return index
        return None

    return {
        "name": find("الاسم و اللقب", "الاسم"),
        "role": find("المنصب في المقياس", "المنصب"),
        "function": find("الوظيفة", "وظيفة"),
        "unit": find("الوحدة أو المؤسسة", "الوحدة", exclude=("عنوان",)),
        "entity": find("الهيئة", "الهيئـة"),
        "address_unit": find("عنوان الوحدة"),
        "address_resp": find("عنوان المسؤول", "عنوان المستخلف"),
        "address": find("العنوان", exclude=("عنوان الوحدة", "عنوان المسؤول")),
        "mobile": find("النقال", "الشخصي"),
        "office": find("المكتب"),
        "email": find("البريد"),
    }


def _strip_page_number(text: str) -> str:
    """Les titres Word finissent parfois par le numéro de page (ex. « ... 116 »)."""
    return re.sub(r"\s+[0-9٠-٩]{1,3}$", "", text).strip()


def _measure_title(text: str) -> tuple[str | None, str | None]:
    """Retourne (intitulé de mesure, numéro) si le paragraphe est un titre de mesure."""
    normalized = _normalize(text)
    # Tableaux récapitulatifs : ils couvrent tous les mesures, pas seulement la
    # dernière mesure rencontrée. Sans cela, un récapitulatif hériterait du titre
    # de la mesure précédente et induirait le lecteur en erreur.
    if (
        "من طرف كل مقياس" in normalized
        or "لكافة المقاييس" in normalized
        or "لكافه المقاييس" in normalized
    ):
        return "Tableau récapitulatif des mesures", None
    if not (
        "الموارد المسخرة من طرف مقياس" in normalized
        or "الموارد المسخره من طرف مقياس" in normalized
    ):
        return None, None
    match = _MEASURE_NUMBER.search(text)
    number = None
    if match:
        number = _normalize(match.group(1)).translate(
            str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
        )
    return _strip_page_number(_clean(text)), number


def _split_role_and_name(name: str, role: str) -> tuple[str, str]:
    name = _clean(name)
    role = _clean(role)
    match = _PERSON_PREFIX.match(name)
    if match:
        inferred = match.group(1)
        rest = match.group(2).strip()
        if not role:
            low = inferred.lower()
            role = "مستخلف" if low.startswith(("مستخلف", "suppl", "adjoint")) else "مسؤول"
        if rest:
            name = rest
    return role, name


def _bilingual_header(title: str, fields: dict[str, str]) -> str:
    text = _normalize(" ".join([title, *fields.values()]))
    labels: list[str] = []
    if title:
        labels.append("mesure / مقياس")
    for group in _synonyms():
        if group["key"] == "mesure":
            continue
        if any(term and term in text for term in group["terms"]):
            labels.append(f"{group['fr']} / {group['ar']}")
    # Le rôle est la source la plus fiable pour responsable/suppléant.
    role = _normalize(fields.get("role", ""))
    if "مسؤول" in role or "responsable" in role:
        labels.append("responsable / مسؤول")
    if "مستخلف" in role or "suppl" in role or "adjoint" in role:
        labels.append("suppléant / مستخلف")
    unique = list(dict.fromkeys(labels))
    return "Synonymes bilingues : " + " | ".join(unique) if unique else ""


def _measure_chunk(
    title: str,
    number: str | None,
    section: str | None,
    fields: dict[str, str],
) -> Chunk:
    parts = [f"Mesure : {title}"]
    labels = (
        ("Rôle", "role"),
        ("Nom", "name"),
        ("Fonction", "function"),
        ("Tél", "tel"),
        ("Mob", "mobile"),
        ("Unité", "unit"),
    )
    for label, key in labels:
        value = fields.get(key, "").strip()
        if value:
            parts.append(f"{label} : {value}")
    header = _bilingual_header(title, fields)
    text = " | ".join(parts)
    if header:
        text = f"{header}\n{text}"
    return Chunk(section or title, text, number)


def _person_chunks(
    rows: list[list[str]],
    header_count: int,
    columns: dict[str, int | None],
    title: str,
    number: str | None,
    section: str | None,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for row in rows[header_count:]:
        row = [_clean(cell) for cell in row]
        if not any(row):
            continue
        role, name = _split_role_and_name(
            _value(row, columns["name"]), _value(row, columns["role"])
        )
        function = _value(row, columns["function"])
        office = _value(row, columns["office"])
        mobile = _value(row, columns["mobile"])
        unit = _value(row, columns["unit"]) or _value(row, columns["entity"])
        address = (
            _value(row, columns["address_unit"])
            or _value(row, columns["address_resp"])
            or _value(row, columns["address"])
        )
        # Certains tableaux décalent le téléphone fixe dans la colonne adresse.
        if _is_phone(address):
            if not office:
                office = address
            address = ""
        unite = " ; ".join(dict.fromkeys(part for part in (unit, address) if part))

        # Les lignes « المستخلف 1 ... » sans nom sont des emplacements vides :
        # les inclure ajoute du bruit sans information exploitable.
        if not name:
            continue
        fields = {
            "role": role,
            "name": name,
            "function": function,
            "tel": office,
            "mobile": mobile,
            "unit": unite,
        }
        chunks.append(_measure_chunk(title, number, section, fields))
    return chunks


def _generic_table_chunks(
    rows: list[list[str]],
    title: str | None,
    number: str | None,
    section: str | None,
    max_chars: int = MAX_CHARS,
) -> list[Chunk]:
    """Regroupe les autres tableaux en blocs lisibles, en-tête répété."""
    cleaned = [[_clean(cell) for cell in row] for row in rows]
    header_count = _header_row_count(cleaned)
    header = ""
    for index in range(header_count - 1, -1, -1):
        line = " | ".join(cell for cell in cleaned[index] if cell)
        if line:
            header = line
            break
    data_rows = cleaned[header_count:] if header_count else cleaned

    prefix_parts = []
    if title:
        prefix_parts.append(f"Mesure : {title}")
        bilingual = _bilingual_header(title, {})
        if bilingual:
            prefix_parts.append(bilingual)
    elif section:
        prefix_parts.append(f"Section : {section}")
    if header:
        prefix_parts.append(f"En-tête : {header}")
    prefix = "\n".join(prefix_parts)

    chunks: list[Chunk] = []
    buffer: list[str] = []

    def flush() -> None:
        if not buffer:
            return
        text = "\n".join(part for part in (prefix, *buffer) if part)
        chunks.append(Chunk(section or title, text, number))
        buffer.clear()

    for row in data_rows:
        line = " | ".join(cell for cell in row if cell)
        if not line:
            continue
        projected = len(prefix) + 1 + sum(len(item) + 1 for item in buffer) + len(line)
        if buffer and projected > max_chars:
            flush()
        buffer.append(line)
    flush()
    return chunks


def _is_person_table(columns: dict[str, int | None]) -> bool:
    return columns["name"] is not None and any(
        columns[key] is not None for key in ("role", "office", "mobile")
    )


def _chunks_from_table(
    table: Table,
    title: str | None,
    number: str | None,
    section: str | None,
) -> list[Chunk]:
    rows = [_clean_row(row) for row in table.rows]
    if not rows:
        return []
    header_count = _header_row_count(rows)
    columns = _columns(rows, header_count)
    measure = title or section or "tableau sans intitulé"
    if _is_person_table(columns):
        return _person_chunks(rows, header_count, columns, measure, number, section)
    return _generic_table_chunks(rows, title, number, section)


def _is_heading(paragraph: Paragraph) -> bool:
    style = (paragraph.style.name or "").lower() if paragraph.style is not None else ""
    if style.startswith(("heading", "titre")):
        return True
    text = _clean(paragraph.text)
    return bool(re.match(r"^(الباب|الفصل|المحور|المرحلة|المبحث)\b", text))


def chunk_docx(data: bytes) -> list[Chunk]:
    """Découpe un DOCX en gardant l'intitulé de mesure avec chaque ligne utile."""
    doc = Document(BytesIO(data))
    chunks: list[Chunk] = []
    text_blocks: list[str] = []
    section: str | None = None
    measure_number: str | None = None
    last_measure_title: str | None = None
    seen: set[tuple[str | None, str]] = set()

    def flush_text() -> None:
        if not text_blocks:
            return
        for chunk in split_text("\n\n".join(text_blocks)):
            key = (chunk.section, chunk.text)
            if key not in seen:
                seen.add(key)
                chunks.append(chunk)
        text_blocks.clear()

    for child in doc.element.body.iterchildren():
        tag = child.tag.split("}")[-1]
        if tag == "p":
            paragraph = Paragraph(child, doc)
            text = _clean(paragraph.text)
            if not text:
                continue
            if _is_heading(paragraph):
                section = text
                text_blocks.append(f"# {text}")
            else:
                text_blocks.append(text)
            found_title, found_number = _measure_title(text)
            if found_title:
                last_measure_title = found_title
                if found_title == "Tableau récapitulatif des mesures":
                    measure_number = None
                else:
                    measure_number = found_number or measure_number
        elif tag == "tbl":
            flush_text()
            table = Table(child, doc)
            table_section = last_measure_title or section
            for chunk in _chunks_from_table(
                table, last_measure_title, measure_number, table_section
            ):
                key = (chunk.measure_number, _normalize(chunk.text))
                if key not in seen:
                    seen.add(key)
                    chunks.append(chunk)

    flush_text()
    return chunks
