"""Suite 6, tâche 38 : mise en forme des phrases avant la recherche (sans modèle).

Minuscules, accents retirés, arabe normalisé (alef, ta marbouta, alef maqsoura, hamza portée, signes voyelles, tatouil),
chiffres arabes en chiffres latins, ponctuation retirée. Les fautes de frappe sont rattrapées par une distance d'édition
(Damerau-Levenshtein restreinte), avec une tolérance qui dépend de la longueur du mot.
"""

from __future__ import annotations

import re
import unicodedata

_ARABE = re.compile(r"[؀-ۿ]")
_CHIFFRES = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_LETTRES_AR = str.maketrans({
    "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ة": "ه", "ى": "ي", "ؤ": "و", "ئ": "ي", "ـ": "",
    "؟": " ", "،": " ", "؛": " ",
})
_PONCTUATION = re.compile(r"[^\w\s]", re.UNICODE)
_ESPACES = re.compile(r"\s+")
# Numéro de téléphone (8 chiffres ou plus, espaces, points ou tirets permis) : masqué dans l'historique (loi 25-11).
_TELEPHONE = re.compile(r"(?<!\d)(?:\+?\d[\s.\-]?){8,14}\d(?!\d)")


def contient_arabe(texte: str) -> bool:
    return bool(_ARABE.search(texte or ""))


def normaliser(texte: str) -> str:
    """« C'est quoi les Numéros du PCF d'El-Kseur ? » → « c est quoi les numeros du pcf d el kseur »."""
    t = (texte or "").translate(_CHIFFRES).translate(_LETTRES_AR).lower()
    t = t.replace("’", " ").replace("'", " ").replace("-", " ").replace("_", " ")
    # Accents latins et signes voyelles arabes (marques combinantes).
    t = "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))
    t = _PONCTUATION.sub(" ", t)
    return _ESPACES.sub(" ", t).strip()


def mots(texte_normalise: str) -> list[str]:
    return texte_normalise.split() if texte_normalise else []


def sans_article(mot: str) -> str:
    """Arabe : « والحمايه » → « حمايه », « بالقصر » → « قصر » (préfixes و، ف، ب، ل، ك puis ال)."""
    if not contient_arabe(mot) or len(mot) < 4:
        return mot
    m = mot
    if m[0] in "وفبلك" and len(m) > 4 and m[1:3] == "ال":
        m = m[1:]
    if m.startswith("ال") and len(m) > 3:
        m = m[2:]
    elif m.startswith("لل") and len(m) > 3:
        m = m[2:]
    return m


def distance(a: str, b: str, maximum: int = 3) -> int:
    """Distance d'édition (insertion, suppression, substitution, inversion de deux lettres voisines)."""
    if a == b:
        return 0
    if abs(len(a) - len(b)) > maximum:
        return maximum + 1
    precedente = None
    ligne = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        courante = [i] + [0] * len(b)
        meilleur = courante[0]
        for j, cb in enumerate(b, 1):
            cout = 0 if ca == cb else 1
            courante[j] = min(ligne[j] + 1, courante[j - 1] + 1, ligne[j - 1] + cout)
            if precedente is not None and i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                courante[j] = min(courante[j], precedente[j - 2] + 1)
            meilleur = min(meilleur, courante[j])
        if meilleur > maximum:
            return maximum + 1
        precedente, ligne = ligne, courante
    return ligne[-1]


def tolerance(mot: str) -> int:
    """Fautes admises selon la longueur : aucune jusqu'à 3 lettres, une jusqu'à 6, deux au-delà."""
    n = len(mot)
    if n <= 3:
        return 0
    if n <= 6:
        return 1
    return 2


def proche(mot: str, reference: str) -> int | None:
    """Distance si le mot est assez proche de la référence (selon la tolérance), sinon None."""
    if mot == reference:
        return 0
    if mot[:1] != reference[:1] and len(reference) <= 5:
        return None
    tol = min(tolerance(mot), tolerance(reference))
    if tol == 0:
        return None
    d = distance(mot, reference, tol)
    return d if d <= tol else None


def masquer_telephones(texte: str, remplacement: str = "[numéro masqué]") -> str:
    """Historique sans numéro (loi 25-11) : « 0555 74 17 05 » → « [numéro masqué] »."""
    return _TELEPHONE.sub(remplacement, texte or "")
