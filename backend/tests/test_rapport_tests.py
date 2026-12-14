"""Suite 2, tâche 17 : script du rapport des tests (JUnit XML de pytest vers Markdown) et sa publication par la CI."""

import subprocess
import sys
from pathlib import Path

from scripts import rapport_tests

RACINE = Path(__file__).resolve().parents[2]

XML = """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest" errors="1" failures="1" skipped="2" tests="6" time="3.5">
  <testcase classname="tests.test_auth" name="test_login" time="0.50"/>
  <testcase classname="tests.test_auth" name="test_register" time="0.25"/>
  <testcase classname="tests.test_auth.TestClasse" name="test_methode" time="0.25">
    <failure message="assert 1 == 2">détail long</failure>
  </testcase>
  <testcase classname="tests.test_dictee" name="test_modele" time="0.00">
    <skipped type="pytest.skip" message="modèle de dictée absent">raison</skipped>
  </testcase>
  <testcase classname="tests.test_dictee" name="test_gpu" time="0.00">
    <skipped type="pytest.skip" message="pas de carte | graphique"/>
  </testcase>
  <testcase classname="tests.test_kpi" name="test_erreur" time="2.50">
    <error message="fixture introuvable"/>
  </testcase>
</testsuite></testsuites>
"""


def _xml(tmp_path: Path) -> Path:
    chemin = tmp_path / "rapport.xml"
    chemin.write_text(XML, encoding="utf-8")
    return chemin


def test_lecture_par_fichier_et_totaux(tmp_path):
    res = rapport_tests.lire(_xml(tmp_path))
    auth = res.fichiers["tests/test_auth.py"]
    assert (auth.reussis, auth.echoues, auth.sautes) == (2, 1, 0) and abs(auth.duree - 1.0) < 1e-9
    assert (res.fichiers["tests/test_dictee.py"].sautes, res.fichiers["tests/test_kpi.py"].echoues) == (2, 1)
    assert (res.total("total"), res.total("reussis"), res.total("echoues"), res.total("sautes")) == (6, 2, 2, 2)
    assert [n for _, n, _ in res.echecs] == ["test_methode", "test_erreur"]
    assert res.sautes[0] == ("tests/test_dictee.py", "test_modele", "modèle de dictée absent")


def test_markdown_totaux_detail_sautes_et_execution(tmp_path):
    texte = rapport_tests.markdown(
        rapport_tests.lire(_xml(tmp_path)),
        {"GITHUB_RUN_NUMBER": "12", "GITHUB_REF_NAME": "suite2-17-documents", "GITHUB_SHA": "abcdef0123456"},
    )
    assert "- Exécution de la CI : n° 12" in texte and "`suite2-17-documents`" in texte and "`abcdef0`" in texte
    assert "| 6 | 2 | 2 | 2 | 50.0 % | 3.5 s |" in texte
    assert "| `tests/test_auth.py` | 2 | 1 | 0 | 1.0 s |" in texte
    assert "| `tests/test_dictee.py` | `test_modele` | modèle de dictée absent |" in texte
    # Une barre verticale dans une raison ne casse pas le tableau.
    assert "pas de carte / graphique" in texte
    assert "Fichiers de tests : 3." in texte


def test_markdown_sans_echec_ni_saut(tmp_path):
    chemin = tmp_path / "ok.xml"
    chemin.write_text('<testsuite><testcase classname="tests.test_a" name="test_x" time="61"/></testsuite>', encoding="utf-8")
    texte = rapport_tests.markdown(rapport_tests.lire(chemin), {})
    assert "Exécution de la CI" not in texte
    assert "| 1 | 1 | 0 | 0 | 100.0 % | 1 min 01.0 s |" in texte
    assert texte.count("Aucun.") == 2


def test_ligne_de_commande_ecrit_le_fichier(tmp_path):
    sortie = tmp_path / "rapport.md"
    res = subprocess.run(
        [sys.executable, "scripts/rapport_tests.py", str(_xml(tmp_path)), "-o", str(sortie)],
        cwd=RACINE / "backend", capture_output=True, text=True,
    )
    assert res.returncode == 0, res.stderr
    assert sortie.read_text(encoding="utf-8").startswith("# Rapport des tests automatisés (backend)")


def test_la_ci_produit_et_publie_le_rapport():
    ci = (RACINE / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "pytest -q --junitxml=rapport-tests.xml" in ci
    assert "python scripts/rapport_tests.py rapport-tests.xml -o rapport-tests.md" in ci
    assert "actions/upload-artifact@v5" in ci and "backend/rapport-tests.md" in ci and "backend/rapport-tests.xml" in ci
    assert "GITHUB_STEP_SUMMARY" in ci
