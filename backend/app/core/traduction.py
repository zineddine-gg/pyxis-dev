"""Version arabe des textes du serveur (suite 2, tâche 15).

Le serveur écrit ses messages en français et les garde tels quels (base de données, journaux, anciens clients). Pour
l'écran en arabe, il renvoie à côté la version arabe trouvée dans `MESSAGES_AR` :
- texte exact (« Plan introuvable. ») ;
- ou modèle dont les {n} sont des valeurs insérées (« Le module {0} n'est pas mobilisé sur ce plan. »).
Les valeurs insérées restent telles quelles, sauf si elles ont elles-mêmes une version arabe (un libellé fixe).
Un texte sans version arabe donne None : l'écran garde le français. Les notifications déjà en base sont traduites à
la lecture, sans changer la base.
"""

from __future__ import annotations

import re
from functools import lru_cache

from app.core.messages_ar import MESSAGES_AR

PREFIXE_EXERCICE = "[EXERCICE] "
PREFIXE_EXERCICE_AR = "[تمرين] "
_TROU = re.compile(r"\{(\d+)\}")
_LETTRE = re.compile(r"[^\W\d_]")


def _litteral(texte: str) -> str:
    return texte.replace("{{", "{").replace("}}", "}")


@lru_cache(maxsize=1)
def _exacts() -> dict[str, str]:
    return {_litteral(fr): _litteral(ar) for fr, ar in MESSAGES_AR.items() if not _TROU.search(fr)}


@lru_cache(maxsize=1)
def _modeles() -> list[tuple[re.Pattern[str], str]]:
    """Modèles avec valeurs insérées, du plus long texte fixe au plus court (le plus précis d'abord). Les modèles sans
    aucune lettre (« {0} : {1} ») ne servent pas : ils ne changeraient que la ponctuation. Une valeur insérée peut
    être vide (suite 4, tâche 25 : « …hébergés.{9} » sans précision restait en français)."""
    modeles = []
    for fr, ar in MESSAGES_AR.items():
        if not _TROU.search(fr):
            continue
        morceaux = _TROU.split(fr)
        fixe = "".join(morceaux[0::2])
        if not _LETTRE.search(fixe):
            continue
        motif = ""
        for i, morceau in enumerate(morceaux):
            motif += re.escape(_litteral(morceau)) if i % 2 == 0 else f"(?P<v{morceau}>.*?)"
        modeles.append((len(fixe), re.compile(motif, re.S), ar))
    modeles.sort(key=lambda m: -m[0])
    return [(rx, ar) for _, rx, ar in modeles]


# Nom d'un plan inséré dans un message (« Plan communal — El Kseur » ; minuscule au milieu d'une phrase).
_NOM_PLAN = re.compile(r"[Pp]lan (communal|de wilaya|national) — ([^:.;(]+)")
_NOM_PLAN_AR = {"communal": "المخطط البلدي", "de wilaya": "مخطط الولاية", "national": "المخطط الوطني"}


def _valeur(valeur: str, profondeur: int) -> str:
    """Une valeur insérée garde son texte, sauf si c'est un libellé fixe (ou un message) qui a sa version arabe, ou une
    liste de libellés fixes séparés par « ; » (consignes d'une évacuation)."""
    if " ; " in valeur:
        parties = [_exacts().get(p) for p in valeur.split(" ; ")]
        if all(parties):
            return "؛ ".join(p for p in parties if p)
    plan = _NOM_PLAN.fullmatch(valeur)
    if plan:
        return f"{_NOM_PLAN_AR[plan[1]]} — {plan[2]}"
    # Un libellé fixe inséré au milieu d'une phrase commence par une minuscule (« siège de la daïra »).
    return _traduire(valeur, profondeur + 1) or _exacts().get(valeur[:1].upper() + valeur[1:]) or valeur


def _traduire(texte: str, profondeur: int = 0) -> str | None:
    exact = _exacts().get(texte)
    if exact is not None:
        return exact
    if profondeur > 1:
        return None
    for rx, ar in _modeles():
        m = rx.fullmatch(texte)
        if m:
            valeurs = {k[1:]: _valeur(v, profondeur) for k, v in m.groupdict().items()}
            return _TROU.sub(lambda t: valeurs.get(t.group(1), t.group(0)), ar.replace("{{", "\0").replace("}}", "\1")) \
                .replace("\0", "{").replace("\1", "}")
    return None


def traduire_ar(texte: str | None) -> str | None:
    """Version arabe d'un texte du serveur, ou None s'il n'en a pas (l'écran garde alors le français)."""
    if not texte:
        return None
    prefixe = ""
    if texte.startswith(PREFIXE_EXERCICE):
        texte, prefixe = texte[len(PREFIXE_EXERCICE):], PREFIXE_EXERCICE_AR
    ar = _traduire(texte.strip())
    return prefixe + ar if ar is not None else None
