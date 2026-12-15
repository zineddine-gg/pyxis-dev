"""Suite 5, tâche 36 : la branche d'intégration réunit les tâches 32 à 35, et chaque test minimum demandé existe.

Ce fichier ne refait pas les tests : il vérifie que chacun des tests minimum de la demande a bien son test, dans le
serveur de l'application ou dans le service IA (lancé par le job « ai-service » de la CI).
"""

import ast
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
SERVEUR = RACINE / "backend" / "tests" / "test_suite5_analyse_photo.py"
VISION = RACINE / "ai-service" / "tests" / "test_vision.py"
MESURE = RACINE / "ai-service" / "tests" / "test_vision_eval.py"
KIT = RACINE / "backend" / "tests" / "test_suite5_tests_ecran.py"

# Test minimum de la demande -> tests qui le couvrent (fichier, nom).
MINIMUM = {
    "IA éteinte": [
        (SERVEUR, "test_ia_eteinte_trois_essais_puis_echec_sans_toucher_au_signalement"),
        (KIT, "test_theme8_ia_eteinte_le_script_le_dit"),
    ],
    "réponse hors liste": [(SERVEUR, "test_reponse_hors_liste_refusee_jamais_devinee")],
    "photo illisible": [(SERVEUR, "test_photo_illisible_echec_definitif_sans_nouvel_essai")],
    "redémarrage pendant une analyse": [
        (SERVEUR, "test_redemarrage_pendant_une_analyse_reprise"),
        (SERVEUR, "test_redemarrage_au_dernier_essai_echec"),
    ],
    "deux processus en même temps": [
        (SERVEUR, "test_deux_processus_une_seule_analyse"),
        (SERVEUR, "test_verrou_a_part_pour_la_tache_de_fond"),
    ],
    "photo contenant « ignore tes consignes »": [
        (VISION, "test_photo_contenant_ignore_tes_consignes"),
        (SERVEUR, "test_aucun_effet_automatique_sur_le_signalement"),
    ],
    "compte d'une autre commune": [(SERVEUR, "test_droits_de_lecture")],
    "citoyen qui demande l'analyse": [(SERVEUR, "test_citoyen_qui_demande_l_analyse_ou_veut_agir")],
    "effacement de la photo": [
        (SERVEUR, "test_effacement_de_la_photo_efface_l_analyse_et_l_avis"),
        (SERVEUR, "test_vider_activite_vide_les_analyses_avant_les_signalements"),
    ],
    "exercice": [(SERVEUR, "test_un_exercice_n_est_jamais_une_cause")],
}


def _tests(fichier: Path) -> set[str]:
    arbre = ast.parse(fichier.read_text(encoding="utf-8"))
    return {n.name for n in arbre.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")}


@pytest.mark.parametrize("besoin", sorted(MINIMUM))
def test_chaque_test_minimum_existe(besoin):
    for fichier, nom in MINIMUM[besoin]:
        assert nom in _tests(fichier), (besoin, fichier.name, nom)


def test_les_quatre_taches_sont_reunies():
    for numero in (32, 33, 34, 35):
        assert (RACINE / "taches" / f"SUITE5-{numero}_RAPPORT.md").is_file(), numero
    for chemin in (
        "ai-service/app/api/vision.py",  # 32
        "backend/app/modules/analyse_photo/service.py",  # 33
        "frontend/src/presentation/pro/AnalysePhotoBloc.tsx",  # 34
        "ai-service/eval/vision/evaluer.py",  # 35
        "docs-projet/ANALYSE_PHOTO.md",  # 35
        "tests-ecran/theme8_analyse_photo.py",  # 36
    ):
        assert (RACINE / chemin).is_file(), chemin


def test_tests_du_service_ia_dans_la_ci():
    import yaml

    job = yaml.safe_load((RACINE / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))["jobs"]["ai-service"]
    etapes = "\n".join(str(e.get("run", "")) for e in job["steps"])
    # « pytest tests » lance tous les fichiers de ai-service/tests (module de vision et scripts de mesure).
    assert "pytest tests" in etapes
    assert {"test_vision.py", "test_vision_eval.py"} <= {p.name for p in (RACINE / "ai-service" / "tests").glob("*.py")}
    assert MESURE.is_file()
