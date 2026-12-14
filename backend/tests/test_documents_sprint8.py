"""Suite 2, tâche 17 : les documents du sprint 8 restent vrais.

Chaque fichier de tests et chaque test cité dans `docs-projet/sprint08/` doit exister dans `backend/tests/`, et aucun
mot de passe n'y est écrit.
"""

import re
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
DOSSIER = RACINE / "docs-projet" / "sprint08"
TESTS = RACINE / "backend" / "tests"
DOCUMENTS = ("PLAN_DE_TEST_SPRINT8.md", "RAPPORT_TESTS_AUTOMATISES_SPRINT8.md", "OBJECTIFS_REALISES_SEMAINE_10.md")


def _texte(nom: str) -> str:
    return (DOSSIER / nom).read_text(encoding="utf-8")


def test_les_trois_documents_existent_en_markdown_hors_de_docs():
    for nom in DOCUMENTS:
        assert (DOSSIER / nom).is_file(), nom
    # docs/ est ignoré par Git : les brouillons n'y sont pas.
    assert not list(DOSSIER.glob("*.docx")) and not list(DOSSIER.glob("*.pdf"))


def test_chaque_fichier_et_chaque_test_cite_existe():
    for nom in DOCUMENTS:
        fichier = None  # « ::test_x » seul reprend le dernier fichier cité plus haut (lignes d'un même tableau).
        for ligne in _texte(nom).splitlines():
            for m in re.finditer(r"(test_[a-z0-9_]+\.py)?::(test_[a-z0-9_]+)(\*)?|(test_[a-z0-9_]+\.py)", ligne):
                if m.group(4):
                    fichier = m.group(4)
                    assert (TESTS / fichier).is_file(), f"{nom} : {fichier}"
                    continue
                fichier = m.group(1) or fichier
                assert fichier, f"{nom} : test sans fichier ({m.group(2)})"
                source = (TESTS / fichier).read_text(encoding="utf-8")
                if m.group(3):
                    assert f"def {m.group(2)}" in source, f"{nom} : {fichier}::{m.group(2)}*"
                else:
                    assert f"def {m.group(2)}(" in source, f"{nom} : {fichier}::{m.group(2)}"


def test_aucun_mot_de_passe_dans_les_documents():
    for nom in DOCUMENTS:
        texte = _texte(nom)
        assert not re.search(r"(mot de passe|password|pwd)\s*[:=]\s*\S", texte, re.IGNORECASE), nom
