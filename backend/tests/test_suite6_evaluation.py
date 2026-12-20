"""Suite 6, tâche 45 : mesure.

- La copie du catalogue du conseiller utilisée par la mesure (`ai-service/eval/conseil/catalogue.json`) est celle du
  serveur : mêmes actions, mêmes décideurs, mêmes références d'articles.
- La CI surveille les branches suite6-* et les fichiers du conseiller du service IA sont suivis par git.
- Résultat réel de la recherche dans la base sur les phrases de test (taux de bonnes réponses et temps). Avec
  `MESURE_RECHERCHE_SORTIE=fichier.json`, le détail est écrit dans ce fichier.
"""

from __future__ import annotations

import json
import os
import statistics
import time
from pathlib import Path

import yaml

from app.modules.conseil_ia import actions, articles
from tests.suite6_phrases import PHRASES
from tests.test_suite6_recherche import conversation, verifier

RACINE = Path(__file__).resolve().parents[2]
EVAL = RACINE / "ai-service" / "eval" / "conseil"


def test_catalogue_de_la_mesure_a_jour():
    cat = json.loads((EVAL / "catalogue.json").read_text(encoding="utf-8"))
    attendu = [{"code": a.code, "libelle": a.fr, "qui": list(a.qui), "module": a.module, "plan_orsec": a.plan_orsec}
               for a in actions.ACTIONS]
    assert cat["actions"] == attendu, "catalogue.json à régénérer (voir ai-service/eval/conseil/README.md)"
    assert cat["articles"] == articles.references()


def test_situations_de_la_mesure_n_utilisent_que_des_actions_du_serveur():
    situations = json.loads((EVAL / "situations.json").read_text(encoding="utf-8"))["situations"]
    for s in situations:
        for a in s["doit"] + s["ne_doit_pas"]:
            assert a["action"] in actions.PAR_CODE, (s["id"], a)


def test_ci_surveille_suite6_et_fichiers_du_conseiller_suivis():
    ci = yaml.safe_load((RACINE / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    assert "suite6-*" in ci.get("on", ci.get(True))["push"]["branches"]
    # 20/12 : tout le service IA est suivi (déploiement complet) ; seuls ses résultats et données restent ignorés.
    ignore = (RACINE / ".gitignore").read_text(encoding="utf-8").splitlines()
    for ligne in ("ai-service/eval/data/", "ai-service/eval/results/", "ai-service/eval/conseil/resultats/"):
        assert ligne in ignore, ligne
    for fichier in ("app/conseil/service.py", "app/api/conseil.py", "tests/test_conseil.py",
                    "eval/conseil/evaluer_conseil.py"):
        assert (RACINE / "ai-service" / fichier).is_file(), fichier


def test_mesure_de_la_recherche_sur_les_phrases(demo, db):
    """Recherche dans la base (sans modèle) : chaque phrase est chronométrée. Toutes doivent donner la réponse
    attendue ; une réponse prend moins d'une seconde dans 95 % des cas (base de test SQLite en mémoire)."""
    lignes = []
    for compte, commune, phrase, attendu in PHRASES:
        tours = phrase if isinstance(phrase, list) else [phrase]
        debut = time.perf_counter()
        reponse = conversation(db, compte, tours)
        duree = (time.perf_counter() - debut) * 1000 / len(tours)
        try:
            verifier(reponse, attendu, phrase)
            bon = True
        except AssertionError:
            bon = False
        lignes.append({"compte": compte, "phrase": tours[-1], "tours": len(tours), "bon": bon, "ms_par_tour": round(duree, 1)})
    durees = sorted(x["ms_par_tour"] for x in lignes)
    resume = {"phrases": len(lignes), "bonnes": sum(x["bon"] for x in lignes),
              "mediane_ms": round(statistics.median(durees), 1),
              "p95_ms": durees[int(round(0.95 * (len(durees) - 1)))], "max_ms": durees[-1]}
    sortie = os.environ.get("MESURE_RECHERCHE_SORTIE")
    if sortie:
        Path(sortie).write_text(json.dumps({"resume": resume, "lignes": lignes}, ensure_ascii=False, indent=1),
                                encoding="utf-8")
    assert resume["phrases"] >= 150
    assert resume["bonnes"] == resume["phrases"], [x for x in lignes if not x["bon"]]
    assert resume["p95_ms"] < 1000, resume
