"""Recherche dans les textes officiels (17/12) : loi 24-04, décret 19-59, loi 25-11 (données personnelles, texte consolidé).

Les fichiers de `textes_officiels/` portent sur chaque ligne la référence de l'article, par exemple
« [Loi 24-04, art. 69] Art. 69. — Les plans ORSEC… » (texte du Journal officiel, en-têtes de page retirés).
On renvoie les articles qui répondent le mieux à la question, mot pour mot, sans modèle d'IA : la réponse
part en moins d'une seconde et c'est le texte qui fait foi. Classement BM25 sur des mots simplifiés
(accents, pluriels), avec quelques synonymes du domaine (choix de l'application).
"""
from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DOSSIER = Path(__file__).parent / "textes_officiels"
LIGNE = re.compile(r"^\[((?:Loi|Décret) [\d-]+), (art\. (?:1er|\d+(?: bis(?: \d+)?)?)|visas)\]\s?(.*)$")
MAX_ARTICLES = 3
MAX_CARACTERES = 1200

MOTS_VIDES = set(
    "les des une un le la du de et en au aux pour par sur dans avec sans que qui quoi quel quelle quels quelles "
    "est sont etre ete doit doivent faut peut peuvent selon lors lorsque leur leurs ses son sa ces cet cette "
    "plus moins tout tous toute toutes ainsi comme ont avoir fait faire dit dire dont elle elles ils lui nous vous "
    "article articles art loi decret texte textes alors donc aussi chaque quand comment combien pourquoi".split()
)

# Mot de la question -> mots qui veulent dire la même chose dans les textes (choix de l'application).
SYNONYMES = {
    "avertir": ["alerte", "informer", "information"],
    "prevenir": ["alerte", "informer", "information"],
    "aviser": ["alerte", "informer"],
    "alerter": ["alerte", "informer"],
    "citoyen": ["population", "citoyen"],
    "habitant": ["population", "citoyen"],
    "gens": ["population", "citoyen"],
    "designe": ["designe", "responsable"],
    "nomme": ["designe"],
    "responsable": ["responsable", "designe"],
    "chef": ["responsable", "direction"],
    "declencher": ["declenche"],
    "declenchement": ["declenche"],
    "evacuer": ["evacuation"],
    "phase": ["phase"],
    "etape": ["phase"],
    "module": ["module"],
    "approuve": ["approuve", "approbation"],
    "valide": ["approuve", "approbation"],
    "donnee": ["donnee", "caractere", "personnel"],
    "personnelle": ["caractere", "personnel"],
    "garder": ["conservation", "conserve"],
    "conserver": ["conservation", "conserve"],
    "temps": ["duree"],
    "duree": ["duree"],
}


@dataclass(frozen=True)
class Article:
    reference: str
    article: str
    texte: str
    mots: tuple[str, ...]


def _simple(texte: str) -> str:
    texte = unicodedata.normalize("NFD", texte.lower())
    texte = "".join(c for c in texte if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", texte)


def _racine(mot: str) -> str:
    """Racine grossière : « désignés », « désigne », « désignation » donnent tous « design »."""
    for fin in ("s", "x"):
        if len(mot) > 4 and mot.endswith(fin):
            mot = mot[:-1]
            break
    for fin in ("ements", "ement", "ations", "ation", "ees", "ee", "es", "e"):
        if len(mot) > len(fin) + 3 and mot.endswith(fin):
            return mot[: -len(fin)]
    return mot


def _mots(texte: str) -> list[str]:
    return [_racine(m) for m in _simple(texte).split() if len(m) >= 3 and m not in MOTS_VIDES]


@lru_cache(maxsize=1)
def articles() -> tuple[Article, ...]:
    groupes: dict[tuple[str, str], list[str]] = {}
    for fichier in sorted(DOSSIER.glob("*.txt")):
        for ligne in fichier.read_text(encoding="utf-8").splitlines():
            m = LIGNE.match(ligne.strip())
            if not m or m.group(2) == "visas" or not m.group(3).strip():
                continue
            groupes.setdefault((m.group(1), m.group(2)), []).append(m.group(3).strip())
    return tuple(Article(ref, art, "\n".join(lignes), tuple(_mots(" ".join(lignes)))) for (ref, art), lignes in groupes.items())


@lru_cache(maxsize=1)
def _synonymes() -> dict[str, list[str]]:
    return {_racine(cle): mots for cle, mots in SYNONYMES.items()}


@lru_cache(maxsize=1)
def _index() -> tuple[dict[str, float], float]:
    tous = articles()
    df: dict[str, int] = {}
    for a in tous:
        for m in set(a.mots):
            df[m] = df.get(m, 0) + 1
    n = len(tous)
    idf = {m: math.log(1 + (n - d + 0.5) / (d + 0.5)) for m, d in df.items()}
    moyenne = sum(len(a.mots) for a in tous) / max(n, 1)
    return idf, moyenne


def _reference_demandee(question: str) -> tuple[str | None, str | None]:
    simple = _simple(question)
    ref = None
    for nom, motif in (("Loi 24-04", r"24 04"), ("Décret 19-59", r"19 59"), ("Loi 25-11", r"25 11")):
        if re.search(rf"\b{motif}\b", simple):
            ref = nom
    m = re.search(r"\b(?:article|art)\s+(\d+(?: bis(?: \d+)?)?|1er)\b", simple)
    return ref, (f"art. {m.group(1)}" if m else None)


def chercher(question: str, limite: int = MAX_ARTICLES) -> list[dict]:
    """Articles des textes officiels qui répondent le mieux à la question (aucun si rien ne correspond)."""
    tous = articles()
    if not tous or not question.strip():
        return []
    ref_demandee, art_demande = _reference_demandee(question)
    if ref_demandee and art_demande:
        exact = [a for a in tous if a.reference == ref_demandee and a.article == art_demande]
        if exact:
            return [_sortie(exact[0])]
    # Loi 25-11 (données personnelles) : seulement quand la question en parle, sinon elle brouille les réponses.
    if ref_demandee != "Loi 25-11" and not re.search(r"\b(donnee|personnel|prive|confidentialite|consentement)", _simple(question)):
        tous = tuple(a for a in tous if a.reference != "Loi 25-11")
    idf, moyenne = _index()
    poids: dict[str, float] = {}
    for mot in _mots(question):
        poids[mot] = max(poids.get(mot, 0), 1.0)
        for syn in _synonymes().get(mot, []):
            r = _racine(syn)
            poids[r] = max(poids.get(r, 0), 0.7)
    if not poids:
        return []
    notes = []
    for a in tous:
        compte: dict[str, int] = {}
        for m in a.mots:
            if m in poids:
                compte[m] = compte.get(m, 0) + 1
        if not compte:
            continue
        note = 0.0
        for m, tf in compte.items():
            note += poids[m] * idf.get(m, 0) * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * len(a.mots) / moyenne))
        # La première phrase dit de quoi parle l'article : ses mots comptent plus que ceux du détail.
        ouverture = set(_mots(a.texte.split("\n")[0][:260]))
        note += sum(poids[m] * idf.get(m, 0) for m in compte if m in ouverture)
        if ref_demandee and a.reference == ref_demandee:
            note *= 1.5
        notes.append((note, a))
    notes.sort(key=lambda x: -x[0])
    if not notes:
        return []
    seuil = notes[0][0] * 0.45
    return [_sortie(a) for note, a in notes[:limite] if note >= seuil]


def _sortie(a: Article) -> dict:
    texte = a.texte
    coupe = len(texte) > MAX_CARACTERES
    if coupe:
        texte = texte[:MAX_CARACTERES].rstrip() + " …"
    return {"reference": a.reference, "article": a.article, "texte": texte, "complet": not coupe}
