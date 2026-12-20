"""Suite 5, tâche 32 : la CI surveille les branches suite5-* et lance les tests du module de vision (ai-service/)."""

import subprocess
from pathlib import Path

import pytest

import yaml

RACINE = Path(__file__).resolve().parents[2]
AI = RACINE / "ai-service"


def _ci() -> dict:
    return yaml.safe_load((RACINE / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))


def test_ci_branches_suite5():
    ci = _ci()
    # PyYAML lit la clé « on » comme le booléen True.
    declencheurs = ci.get("on") or ci.get(True)
    assert "suite5-*" in declencheurs["push"]["branches"]


def test_ci_lance_les_tests_du_module_de_vision():
    job = _ci()["jobs"]["ai-service"]
    assert job["defaults"]["run"]["working-directory"] == "ai-service"
    etapes = "\n".join(str(e.get("run", "")) for e in job["steps"])
    assert "requirements-vision.txt" in etapes
    assert "pytest tests" in etapes


def _fichiers_suivis_ai() -> set[str]:
    """Fichiers de ai-service/ suivis par git (un poste de l'équipe peut avoir le service IA complet sur disque)."""
    sortie = subprocess.run(
        ["git", "ls-files", "ai-service"], cwd=RACINE, capture_output=True, text=True, check=False
    )
    if sortie.returncode != 0:
        pytest.skip("git indisponible")
    return {ligne.removeprefix("ai-service/") for ligne in sortie.stdout.splitlines() if ligne}


def test_module_de_vision_seulement_des_fichiers_nouveaux():
    """20/12 (déploiement) : tout le service d'IA est désormais suivi ; on vérifie que la vision et le conseiller y
    sont, et qu'aucune donnée d'évaluation de l'équipe (vrais noms et numéros) ni résultat de mesure n'y est."""
    fichiers = _fichiers_suivis_ai()
    if not fichiers:
        pytest.skip("service d'IA pas encore ajouté à git sur ce poste")
    assert "app/api/vision.py" in fichiers and "tests/test_vision.py" in fichiers
    for f in fichiers:
        assert not f.startswith(("eval/data/", "eval/results/", "eval/conseil/resultats/", "uploads/")), f
        assert f != ".env", f


def test_gitignore_garde_le_reste_du_service_ia_hors_du_depot():
    """20/12 (déploiement) : le service d'IA entier est suivi ; seules ses données réelles restent hors du dépôt."""
    for chemin, suivi in [
        ("ai-service/app/main.py", True),
        ("ai-service/app/__init__.py", True),
        ("ai-service/requirements.txt", True),
        ("ai-service/tests/conftest.py", True),
        ("ai-service/eval/data/questions_benchmark.json", False),
        ("ai-service/eval/results/v0.7.json", False),
        ("ai-service/.env", False),
        ("ai-service/app/vision/schema.py", True),
        ("ai-service/eval/vision/evaluer.py", True),
        ("ai-service/eval/vision/preparer_medic.py", True),
        ("ai-service/tests/test_vision_eval.py", True),
    ]:
        ignore = subprocess.run(["git", "check-ignore", "-q", chemin], cwd=RACINE, check=False).returncode == 0
        assert ignore is not suivi, chemin


def test_aucune_adresse_exterieure_dans_le_module_de_vision():
    """Règle 3 de la suite 5 : aucune photo ne part vers un service extérieur. Le seul hôte écrit dans le code est
    le défaut local d'Ollama ; l'adresse réelle vient de OLLAMA_HOST."""
    import re

    for fichier in list((AI / "app").rglob("*.py")):
        texte = fichier.read_text(encoding="utf-8")
        for url in re.findall(r"https?://[^\s\"')]+", texte):
            assert url.startswith(("http://localhost", "http://127.0.0.1")), (fichier.name, url)


def test_aucune_image_ni_resultat_de_mesure_dans_le_depot():
    """Suite 5, tâche 35 : aucune image de MEDIC (licence CC BY-NC-SA 4.0) ni d'ailleurs, et aucun résultat de mesure
    (on n'invente aucun chiffre de précision : la vraie mesure se fait sur le PC du chef de projet)."""
    for chemin in [
        "ai-service/eval/vision/images/seisme_1.jpg",
        "ai-service/eval/vision/medic/x.png",
        "ai-service/eval/vision/a.webp",
        "ai-service/eval/vision/MEDIC.tar.gz",
        "ai-service/eval/vision/resultats/resultats-qwen.jsonl",
        "ai-service/eval/vision/resultats/rapport.md",
        "ai-service/eval/vision/resultats/rapport.json",
        "ai-service/eval/conseil/resultats/rapport.md",
        "ai-service/eval/conseil/resultats/resultats.json",
    ]:
        assert subprocess.run(["git", "check-ignore", "-q", chemin], cwd=RACINE, check=False).returncode == 0, chemin
    suivis = _fichiers_suivis_ai()
    for f in suivis:
        if f.startswith("eval/"):
            # Suite 6, tâche 45 : les situations d'essai et le catalogue du conseiller sont des entrées (JSON),
            # pas des résultats ; ceux-ci vont dans eval/conseil/resultats/, hors du dépôt.
            json_d_entree = f in {"eval/conseil/catalogue.json", "eval/conseil/situations.json"}
            assert Path(f).suffix in {".py", ".md", ".csv"} or json_d_entree, f
