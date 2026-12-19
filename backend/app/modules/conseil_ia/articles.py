"""Articles que le conseiller peut citer : seulement ceux des textes de `references/textes` (branche references-textes).

`articles.json` est produit par `generer()` à partir des PDF du Journal officiel (pdftotext) et rangé avec
le code, car l'image du serveur ne contient pas le dossier `references`. Un test vérifie qu'il est à jour. Une référence
s'écrit « decret_19-59:12 ». Ce qui n'est pas dans ces textes est un « choix de l'application », jamais « la loi dit ».
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

FICHIER = Path(__file__).with_name("articles.json")
TITRES = {
    "decret_19-59": ("Décret exécutif n° 19-59 (plans ORSEC)", "المرسوم التنفيذي رقم 19-59 (مخططات تنظيم النجدة)"),
    "loi_24-04": ("Loi n° 24-04 (risques majeurs et catastrophes)", "القانون رقم 24-04 (الأخطار الكبرى والكوارث)"),
    "decret_25-63": ("Décret exécutif n° 25-63", "المرسوم التنفيذي رقم 25-63"),
    # Identifiant interne gardé (contrat avec le service d'IA de l'équipe) ; affiché : la loi 25-11, texte consolidé.
    "loi_18-07": ("Loi n° 25-11 (données personnelles, texte consolidé)",
                  "القانون رقم 25-11 (المعطيات الشخصية، النص المعدَّل والمتمَّم)"),
}
# Suite 10 : articles abrogés par la loi 25-11 (art. 7) : jamais cités.
ABROGES = {"loi_18-07": {"10", "11"}}
_ARTICLE = re.compile(r"^\s*Art(?:icle|\.)\s*(\d+)\s*(?:er|bis|ter)?\s*\.?\s*[—\-–]\s*(.*)$")
EXTRAIT_MAX = 280
FIN = "sera publié au Journal officiel"


def _texte_pdf(pdf: Path) -> str:
    """Texte du PDF dans l'ordre de lecture (pdftotext sans mise en page : les deux colonnes ne sont pas mêlées)."""
    import subprocess

    return subprocess.run(["pdftotext", str(pdf), "-"], check=True, capture_output=True, text=True).stdout


def _articles(lignes: list[str]) -> dict[str, str]:
    articles: dict[str, list[str]] = {}
    courant = None
    for ligne in lignes:
        m = _ARTICLE.match(ligne)
        if m and not articles and m.group(1) != "1":
            continue  # avant l'article 1 du texte : colonne d'un autre texte
        if m:
            if m.group(1) in articles:  # un autre texte commence (autre « Article 1er ») : fin du texte cherché
                break
            courant = m.group(1)
            articles[courant] = [m.group(2)]
            if FIN in ligne:
                break
            continue
        if courant is not None:
            articles[courant].append(ligne.strip())
            if FIN in " ".join(articles[courant][-2:]):
                break
    return {n: " ".join(" ".join(t).split())[:EXTRAIT_MAX] for n, t in articles.items()}


def generer(dossier: Path) -> dict[str, dict[str, str]]:
    """{texte: {numéro: début de l'article}} pour chaque PDF de `dossier`. Le Journal officiel contient d'autres textes
    autour : on garde le bloc qui suit le titre du texte (« n° 19-59 du ») et qui a le plus d'articles."""
    resultat: dict[str, dict[str, str]] = {}
    for pdf in sorted(dossier.glob("*.pdf")):
        code = pdf.stem
        numero = code.split("_", 1)[1]
        lignes = _texte_pdf(pdf).splitlines()
        meilleur: dict[str, str] = {}
        for i, ligne in enumerate(lignes):
            if re.search(rf"n°\s*{re.escape(numero)}\s+du", ligne):
                bloc = _articles(lignes[i + 1:])
                if len(bloc) > len(meilleur):
                    meilleur = bloc
        resultat[code] = meilleur
    return resultat


@lru_cache(maxsize=1)
def tous() -> dict[str, dict[str, str]]:
    return json.loads(FICHIER.read_text(encoding="utf-8"))


def references() -> list[str]:
    return [f"{texte}:{n}" for texte, arts in tous().items() for n in arts if n not in ABROGES.get(texte, set())]


def decrire(reference: str, langue: str = "fr") -> dict | None:
    texte, _, numero = (reference or "").partition(":")
    extrait = tous().get(texte, {}).get(numero)
    if extrait is None or numero in ABROGES.get(texte, set()):
        return None
    titre = TITRES.get(texte, (texte, texte))[1 if langue == "ar" else 0]
    return {"reference": reference, "titre": titre, "article": numero, "extrait": extrait}


if __name__ == "__main__":  # python -m app.modules.conseil_ia.articles ../references/textes
    import sys

    FICHIER.write_text(json.dumps(generer(Path(sys.argv[1])), ensure_ascii=False, indent=0, sort_keys=True),
                       encoding="utf-8")
