"""Suite 7, tâche 53 : réunion des tâches 49 à 52 et étapes à l'écran (tests-ecran/consignes_9.txt)."""

import re
from pathlib import Path

import yaml

RACINE = Path(__file__).resolve().parents[2]
DOSSIER = RACINE / "tests-ecran"


def test_les_etapes_a_l_ecran_des_taches_49_50_51_sont_documentees():
    readme = (DOSSIER / "README.md").read_text(encoding="utf-8")
    assert "consignes_9.txt" in readme
    consignes = (DOSSIER / "consignes_9.txt").read_text(encoding="utf-8")
    for texte in ("TÂCHE 49", "TÂCHE 50", "TÂCHE 51", "COMPTES À OUVRIR", "theme8_analyse_photo.py",
                  "theme5_plan_orsec.py", "Aide à la décision : c'est vous qui décidez", "Sans IA",
                  "PROPOSITION_IA_ACTIVE", "EXERCICE", "Mon cachet et ma signature", "الختم والإمضاء", "التأشيرة",
                  "(ar)"):
        assert texte in consignes, texte


def test_les_comptes_des_etapes_existent_dans_la_demonstration(client, demo):
    consignes = (DOSSIER / "consignes_9.txt").read_text(encoding="utf-8")
    comptes = set(re.findall(r"^- ([a-z0-9.]+)@cadm\.dz", consignes, re.M))
    assert {"resp.m1.elkseur", "pcf.elkseur", "apc.elkseur", "wali", "citoyen.elkseur"} <= comptes
    for compte in comptes:
        assert demo(compte), compte


def test_la_ci_surveille_les_branches_de_la_suite7():
    ci = yaml.safe_load((RACINE / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    assert "suite7-*" in ci.get("on", ci.get(True))["push"]["branches"]
