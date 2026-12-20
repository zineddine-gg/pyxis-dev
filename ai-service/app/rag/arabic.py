"""Normalisation du texte arabe utilisée à l'indexation et à la recherche.

La normalisation est volontairement légère : elle ne modifie que les variantes
typographiques qui n'ont pas de sens pour la recherche (tatweel, diacritiques,
formes de la hamza, alif maqsoura). Le texte original reste intact pour
l'affichage et pour le contexte transmis au LLM.
"""

from __future__ import annotations

import re
import unicodedata

TATWEEL = "\u0640"
# Diacritiques arabes usuels : fatha, damma, kasra, sukun, shadda, tanwin...
_DIACRITICS = re.compile(r"[\u064B-\u0652\u0670]")

_ALIF = str.maketrans({"إ": "ا", "أ": "ا", "آ": "ا"})
_ALIF_MAQSURA = str.maketrans({"ى": "ي"})


def norm_ar(text: str | None) -> str:
    """Supprime tatweel/diacritiques, unifie les alif et `ى`, compacte les espaces.

    >>> norm_ar("التكفـــل")
    'التكفل'
    >>> norm_ar("مَن إِلى")
    'من الي'
    """
    if not text:
        return ""
    value = unicodedata.normalize("NFKC", text)
    value = value.replace(TATWEEL, "")
    value = _DIACRITICS.sub("", value)
    value = value.translate(_ALIF)
    value = value.translate(_ALIF_MAQSURA)
    return " ".join(value.split())


def fold_for_matching(text: str | None) -> str:
    """Normalisation plus agressive réservée à la comparaison de synonymes."""
    value = unicodedata.normalize("NFKD", norm_ar(text).lower())
    value = "".join(char for char in value if not unicodedata.combining(char))
    return " ".join(value.split())
