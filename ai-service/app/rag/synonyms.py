"""Dictionnaire de synonymes bilingues (arabe/français).

Le fichier ``config/synonyms.yaml`` est la source unique : il sert à la fois à
enrichir les chunks de mesure (intitulé officiel + variantes) et à élargir la
question avant la recherche lexicale.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import yaml

from app.core.config import BASE_DIR
from app.rag.arabic import fold_for_matching, norm_ar

SYNONYMS_PATH = BASE_DIR / "config" / "synonyms.yaml"

_WORD_CHAR = re.compile(r"[a-z0-9]")


def _term_matches(term: str, folded_text: str) -> bool:
    if len(term) < 3:
        return False
    if _WORD_CHAR.search(term):
        # Terme latin : éviter que « eau » matche « beaucoup ».
        pattern = rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])"
        return re.search(pattern, folded_text) is not None
    return term in folded_text


@lru_cache(maxsize=1)
def synonym_groups() -> tuple[dict, ...]:
    """Charge et normalise les groupes de synonymes (une seule fois)."""
    with SYNONYMS_PATH.open(encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}

    groups: list[dict] = []
    for key, value in raw.items():
        value = value or {}
        terms = [value.get("fr", ""), value.get("ar", ""), *value.get("terms", [])]
        unique = list(dict.fromkeys(term.strip() for term in terms if term and term.strip()))
        groups.append(
            {
                "key": key,
                "fr": value.get("fr", key),
                "ar": value.get("ar", ""),
                "terms": unique,
                "folded": [fold_for_matching(term) for term in unique],
            }
        )
    return tuple(groups)


def matched_groups(text: str | None) -> list[dict]:
    """Groupes dont au moins un terme apparaît dans ``text``."""
    folded = fold_for_matching(text)
    if not folded:
        return []
    return [
        group
        for group in synonym_groups()
        if any(_term_matches(term, folded) for term in group["folded"])
    ]


def expand_query(query: str) -> str:
    """Ajoute les variantes arabes/françaises des groupes présents dans la question."""
    additions: list[str] = []
    for group in matched_groups(query):
        additions.extend(group["terms"])
    return " ".join(dict.fromkeys([query, *additions]))


def expanded_terms(query: str, limit: int = 10) -> list[str]:
    """Termes additionnels utilisables dans des requêtes lexicales séparées.

    ``limit`` borne le nombre total de termes (pas le nombre de groupes) pour
    éviter qu'une question sur la santé ne déclenche quinze requêtes SQL.
    """
    terms: list[str] = []
    seen: set[str] = set()
    folded_query = fold_for_matching(query)

    # Entrelace les groupes pour qu'une question qui mentionne « mesure » et
    # « responsable » reçoive les variantes des deux concepts, sans qu'un long
    # groupe (santé, 15 termes) n'épuise la limite à lui seul.
    queues: list[list[str]] = []
    for group in matched_groups(query):
        canonical = [group.get("fr", ""), group.get("ar", "")]
        rest = sorted(
            (term for term in group["terms"] if term not in canonical),
            key=len,
            reverse=True,
        )
        queue = [
            term
            for term in [*canonical, *rest]
            if term
            and fold_for_matching(term)
            and fold_for_matching(term) != folded_query
        ]
        if queue:
            queues.append(queue)
    while queues and len(terms) < limit:
        for queue in list(queues):
            if not queue:
                queues.remove(queue)
                continue
            term = queue.pop(0)
            folded = fold_for_matching(term)
            if folded in seen:
                continue
            seen.add(folded)
            terms.append(norm_ar(term))
            if len(terms) >= limit:
                break
    return terms


def bilingual_header(text: str | None, extra: str | None = None) -> str:
    """Ligne de synonymes affichée en tête d'un chunk de mesure."""
    combined = " ".join(part for part in (text, extra) if part)
    labels = [
        f"{group['fr']} / {group['ar']}"
        for group in matched_groups(combined)
        if group["ar"]
    ]
    if not labels:
        return ""
    return "Synonymes bilingues : " + " | ".join(dict.fromkeys(labels))


def enrich_measure(title: str, body: str | None = None) -> str:
    """En-tête d'un chunk de mesure : intitulé officiel, libellés et variantes.

    Le chunk final commence toujours par l'intitulé officiel (voir
    ``app.rag.ingestion``), suivi de cet en-tête bilingue. Les variantes
    (arabe et français) rendent la ligne du responsable retrouvable même si
    l'utilisateur emploie un autre mot que celui du document.
    """
    combined = " ".join(part for part in (title, body) if part)
    groups = matched_groups(combined)
    lines: list[str] = []

    labels = [f"{group['fr']} / {group['ar']}" for group in groups if group["ar"]]
    if labels:
        lines.append("Synonymes bilingues : " + " | ".join(dict.fromkeys(labels)))

    variants: list[str] = []
    for group in groups:
        for term in group["terms"]:
            if term and term not in variants:
                variants.append(term)
    if variants:
        lines.append("Variantes : " + ", ".join(variants))

    return "\n".join(lines)
