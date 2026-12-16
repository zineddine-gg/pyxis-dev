"""Suite 7, tâche 55 : numéros des tickets Jira des lots (L1 = EQ02-450 … L6 = EQ02-455).

Le test de la suite 3 (test_suite3_corrections.py) ne voyait que L4 ou L5 suivi d'une parenthèse ou d'une virgule. Celui-ci
contrôle chaque lot écrit à côté d'un numéro, dans les deux sens et avec n'importe quel séparateur, dans tout le dépôt
(code, tests, écrans, documents, CI, tests à l'écran, service IA). Seuls trois anciens rapports gardent l'ancienne
forme, parce qu'ils racontent l'erreur et sa correction.
"""

import re
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
BONS = {"L1": "EQ02-450", "L2": "EQ02-451", "L3": "EQ02-452", "L4": "EQ02-453", "L5": "EQ02-454", "L6": "EQ02-455"}
# Ces rapports citent l'erreur entre guillemets pour dire qu'elle a été corrigée.
HISTOIRE = {"taches/SUITE2-17_RAPPORT.md", "taches/SUITE3-18_RAPPORT.md", "taches/SUITE3-24_RAPPORT.md"}
SUFFIXES = {".py", ".ts", ".tsx", ".md", ".txt", ".yml", ".yaml", ".json", ".css", ".html"}
IGNORES = {"node_modules", ".git", "dist", "__pycache__", ".venv", "venv"}
LOT_PUIS_TICKET = re.compile(r"\b(L[1-6])\b[^\w\n]{0,6}(?:\d{1,2}/\d{1,2},\s*)?(?:Jira\s+)?(EQ02-45\d)\b")
# « EQ02-454 (L5) », « EQ02-454 | L5 » ; pas « EQ02-450, L2 EQ02-451 » (liste : le lot suivant a déjà son numéro).
TICKET_PUIS_LOT = re.compile(r"\b(EQ02-45\d)\b[\s(|=:]{0,4}(L[1-6])\b")


def _fichiers():
    for chemin in RACINE.rglob("*"):
        if chemin.suffix in SUFFIXES and chemin.is_file() and not IGNORES & set(chemin.relative_to(RACINE).parts):
            yield chemin


def _fautes(texte: str) -> list[tuple[int, str]]:
    fautes = []
    for n, ligne in enumerate(texte.splitlines(), 1):
        paires = [(m[1], m[2]) for m in LOT_PUIS_TICKET.finditer(ligne)]
        reste = LOT_PUIS_TICKET.sub(" ", ligne)
        paires += [(m[2], m[1]) for m in TICKET_PUIS_LOT.finditer(reste)]
        fautes += [(n, f"{lot} écrit {ticket}") for lot, ticket in paires if BONS[lot] != ticket]
    return fautes


def test_la_detection_voit_toutes_les_formes():
    # Formes fausses écrites en deux morceaux, pour ne pas faire échouer le test de la suite 3 qui relit ce fichier.
    l4, l5 = "L4", "L5"
    for faux in (f"{l4} (EQ02-454)", f"{l4} = EQ02-454", f"{l4} | EQ02-454", f"{l4}, Jira EQ02-454", f"EQ02-453 ({l5})",
                 f"{l5} EQ02-453", f"{l4} (11/12, Jira EQ02-454)"):
        assert _fautes(faux), faux
    for bon in ("L4 (EQ02-453)", "L5 = EQ02-454", "EQ02-455 (L6)", "L1 | EQ02-450", "L4 ; L5 (EQ02-454)",
                "L1 EQ02-450, L2 EQ02-451, L3 EQ02-452", "L5 (EQ02-454), L6 (EQ02-455)", "L3 (11/12, Jira EQ02-452)"):
        assert not _fautes(bon), bon


def test_chaque_lot_porte_son_numero_partout():
    fautes = [f"{c.relative_to(RACINE)}:{n} {quoi}" for c in _fichiers()
              if c.relative_to(RACINE).as_posix() not in HISTOIRE and c.name != Path(__file__).name
              for n, quoi in _fautes(c.read_text(encoding="utf-8", errors="replace"))]
    assert not fautes, fautes
