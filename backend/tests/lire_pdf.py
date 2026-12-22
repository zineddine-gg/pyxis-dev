"""Relire le texte d'un PDF du serveur (suite 13, tâche 98).

Les lettres d'un PDF en police TrueType sont des numéros de dessins : ce lecteur les ramène au texte par la table
« ToUnicode » du fichier, celle qu'utilisent aussi le copier-coller et la recherche d'un lecteur de PDF. Un dessin absent
de la police (carré vide) ressort en « \\ufffd ». Les mots arabes, dessinés de gauche à droite, sont remis à l'endroit."""

from __future__ import annotations

import re
import unicodedata
import zlib

_ECHAPPES = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f"}


def _flux(corps: bytes) -> bytes:
    m = re.search(rb"stream\r?\n(.*)\r?\nendstream", corps, re.S)
    if m is None:
        return b""
    return zlib.decompress(m.group(1)) if b"/FlateDecode" in corps[: m.start()] else m.group(1)


def _table(flux: bytes) -> dict[int, str]:
    table = {}
    for bloc in re.findall(rb"beginbfchar(.*?)endbfchar", flux, re.S):
        for code, texte in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", bloc):
            table[int(code, 16)] = bytes.fromhex(texte.decode()).decode("utf-16-be")
    return table


def _arabe(dessin: str) -> bool:
    return any(unicodedata.bidirectional(c) in ("R", "AL", "NSM") for c in dessin)


def _suit_l_arabe(dessin: str) -> bool:
    """Espace ou ponctuation : reste dans le morceau arabe s'il continue après."""
    return all(unicodedata.bidirectional(c) not in ("L", "EN", "AN") for c in dessin)


def _a_l_endroit(dessins: list[str]) -> str:
    sortie, i = [], 0
    while i < len(dessins):
        if not _arabe(dessins[i]):
            sortie.append(dessins[i])
            i += 1
            continue
        fin = dernier = i
        while fin < len(dessins) and _suit_l_arabe(dessins[fin]):
            dernier = fin if _arabe(dessins[fin]) else dernier
            fin += 1
        sortie += reversed(dessins[i : dernier + 1])
        i = dernier + 1
    return "".join(sortie)


def texte_du_pdf(pdf: bytes) -> str:
    """Le texte de toutes les pages, une ligne par bloc de texte."""
    objets = {int(n): corps for n, corps in re.findall(rb"(?:^|\n)(\d+) 0 obj\r?\n(.*?)\r?\nendobj", pdf, re.S)}
    tables = {}
    for corps in objets.values():
        for nom, ref in re.findall(rb"/(F\d+) (\d+) 0 R", corps.split(b"stream", 1)[0]):
            unicode_ = re.search(rb"/ToUnicode (\d+) 0 R", objets[int(ref)])
            tables[nom] = _table(_flux(objets[int(unicode_.group(1))])) if unicode_ else None
    lignes = []
    for corps in objets.values():
        flux = _flux(corps) if b"/Font" not in corps[:200] and b"stream" in corps else b""
        if b" Tf" not in flux:
            continue
        table, dessins = None, []
        for m in re.finditer(rb"/(F\d+) [\d.]+ Tf|\(((?:\\.|[^\\()])*)\) Tj|\bET\b", flux, re.S):
            if m.group(1):
                table = tables[m.group(1)]
            elif m.group(2) is not None:
                brut = re.sub(rb"\\(.)", lambda e: _ECHAPPES.get(e.group(1), e.group(1)), m.group(2), flags=re.S)
                if table is None:
                    dessins += brut.decode("latin-1")
                else:
                    codes = [int.from_bytes(brut[i : i + 2], "big") for i in range(0, len(brut), 2)]
                    dessins += [table.get(c, "\ufffd") if c else "\ufffd" for c in codes]
            elif dessins:
                lignes.append(_a_l_endroit(dessins))
                dessins = []
    texte = "\n".join(lignes)
    return "".join(c for c in texte if c not in "\u200e\u200f\u2066\u2067\u2069")


def texte_continu(pdf: bytes) -> str:
    """Le même texte sur une seule ligne : une phrase coupée par la mise en page se retrouve entière."""
    return " ".join(texte_du_pdf(pdf).split())
