"""Split a document into overlapping chunks, keeping the current section title.

Les blocs ``row`` produits par ``ingest.converters`` ne passent jamais par ce
module : une ligne de tableau (un responsable) est toujours conservée entière.
Seul le texte libre est découpé, avec 900 caractères et 120 de recouvrement.
"""

import re
from typing import NamedTuple

MAX_CHARS = 900
OVERLAP = 120


class Chunk(NamedTuple):
    section: str | None
    text: str
    # Numéro de la mesure ORSEC (ex. « 09-08 »), None pour le texte libre.
    measure_number: str | None = None
    # « row » pour une ligne de tableau (jamais coupée), « text » sinon.
    chunk_type: str = "text"


def _heading(block: str) -> str | None:
    match = re.match(r"^(#{1,6})\s+(.+)$", block)
    return match.group(2).strip() if match else None


def split_text(text: str, max_chars: int = MAX_CHARS, overlap: int = OVERLAP) -> list[Chunk]:
    chunks: list[Chunk] = []
    section: str | None = None
    buffer = ""

    for block in re.split(r"\n\s*\n", text):
        lines = [" ".join(line.split()) for line in block.splitlines()]
        block = "\n".join(line for line in lines if line)
        if not block:
            continue

        heading = _heading(block)
        if heading:
            section = heading
            continue

        if len(buffer) + len(block) + 1 <= max_chars:
            buffer = f"{buffer}\n{block}".strip()
            continue

        if buffer:
            chunks.append(Chunk(section, buffer))

        # Carry the end of the previous chunk so a sentence split across
        # two chunks is still understandable on its own.
        tail = buffer[-overlap:] if buffer else ""
        while len(block) > max_chars:
            chunks.append(Chunk(section, block[:max_chars]))
            block = block[max_chars - overlap :]
        buffer = f"{tail}\n{block}".strip()

    if buffer:
        chunks.append(Chunk(section, buffer))

    return chunks
