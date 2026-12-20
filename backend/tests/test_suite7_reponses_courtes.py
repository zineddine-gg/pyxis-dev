"""Suite 7, tâche 52 : correctif à reporter à la main pour des réponses courtes, et script de mesure avant / après.

Les fichiers de l'équipe IA (ai-service/app/llm/) ne sont pas dans ce dépôt et ne sont pas modifiés : on vérifie
ici le texte du correctif et le script de mesure, avec un faux service (ni Ollama ni réseau).
"""

import importlib.util
import json
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
TACHES = RACINE / "taches"


def _script():
    spec = importlib.util.spec_from_file_location("mesure_reponses_ia", TACHES / "mesure_reponses_ia.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_le_correctif_donne_la_regle_et_les_deux_budgets():
    texte = (TACHES / "patch_ai_service_reponses_courtes.md").read_text(encoding="utf-8")
    assert "Rédige une réponse claire, structurée (avec des points si utile)" in texte  # avant
    assert "Réponds en 2 ou 3 phrases courtes." in texte  # après
    assert "6 lignes au plus" in texte and "Pas d'introduction ni de conclusion" in texte
    assert "num_predict=320 if demande_une_liste(question) else 160" in texte
    assert "n'est pas dans le dépôt" in texte


def test_les_donnees_du_service_ia_ne_sont_pas_dans_le_depot():
    # 20/12 : le service IA de l'équipe est dans le dépôt (déploiement complet) ; ses données d'évaluation
    # (vrais noms et numéros) et ses dépôts de fichiers restent ignorés par git.
    ignore = (RACINE / ".gitignore").read_text(encoding="utf-8").splitlines()
    for ligne in ("ai-service/eval/data/", "ai-service/eval/results/", "ai-service/uploads/", "ai-service/.env"):
        assert ligne in ignore, ligne


def test_meme_liste_de_mots_dans_le_correctif_et_le_script():
    mesure = _script()
    texte = (TACHES / "patch_ai_service_reponses_courtes.md").read_text(encoding="utf-8")
    for mot in mesure.MOTS_LISTE:
        assert f'"{mot}"' in texte, mot


def test_detection_des_questions_qui_demandent_une_liste():
    mesure = _script()
    assert mesure.demande_une_liste("Quelles sont les étapes d'une évacuation ?")
    assert mesure.demande_une_liste("LISTE les missions du module 1")
    assert mesure.demande_une_liste("ما هي مراحل الإجلاء؟")
    assert not mesure.demande_une_liste("Qui déclenche le plan ORSEC communal ?")
    assert not mesure.demande_une_liste("من يعلن تفعيل المخطط؟")
    assert mesure.budget("Liste les abris") == 320
    assert mesure.budget("Qui valide un renfort ?") == 160


def test_dix_questions_par_defaut_dont_trois_listes():
    mesure = _script()
    assert len(mesure.QUESTIONS_PAR_DEFAUT) == 10
    assert sum(mesure.demande_une_liste(q) for q in mesure.QUESTIONS_PAR_DEFAUT) == 3


def test_mesure_avec_un_faux_service():
    mesure = _script()
    reponses = {
        "Q1 ?": "Le PCO dirige les opérations sur place. Il rend compte au PCF.",
        "Quelles sont les étapes ?": "- alerter\n- évacuer\n- héberger",
    }
    temps = iter([0.0, 2.0, 10.0, 13.5, 20.0, 20.1])

    def envoyer(question):
        if question == "panne ?":
            raise OSError("service injoignable")
        return reponses[question]

    lignes = mesure.mesurer(["Q1 ?", "Quelles sont les étapes ?", "panne ?"], envoyer, horloge=lambda: next(temps))
    assert [ligne["mots"] for ligne in lignes] == [12, 3, 0]
    assert lignes[0]["secondes"] == 2.0 and lignes[1]["secondes"] == 3.5
    assert lignes[1]["lignes_de_liste"] == 3 and lignes[1]["budget"] == 320
    assert lignes[2]["erreur"] == "service injoignable"
    r = mesure.resume(lignes)
    assert r["erreurs"] == 1 and r["mots_max"] == 12 and r["secondes_max"] == 3.5


def test_comparaison_avant_apres(tmp_path, capsys):
    mesure = _script()
    avant = [{"question": "Q ?", "mots": 180, "secondes": 15.0, "erreur": None}]
    apres = [{"question": "Q ?", "mots": 45, "secondes": 6.2, "erreur": None}]
    fa, fb = tmp_path / "avant.json", tmp_path / "apres.json"
    fa.write_text(json.dumps({"lignes": avant}), encoding="utf-8")
    fb.write_text(json.dumps({"lignes": apres}), encoding="utf-8")
    assert mesure.main(["--comparer", str(fa), str(fb)]) == 0
    sortie = capsys.readouterr().out
    assert "| Q ? | 180 | 45 | 15.0 | 6.2 |" in sortie
    assert "mots_mediane : 180 → 45" in sortie
