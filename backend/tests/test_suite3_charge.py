"""Suite 3, tâche 23 : outils des essais de charge (préparation, scénario, résumé des mesures).

Les mesures elles-mêmes sont faites avec Locust contre un serveur lancé (docs-projet/TESTS_DE_CHARGE.md, job « charge »
de la CI) ; ici, on vérifie que la préparation marche sur l'application et que les corps envoyés sont acceptés.
"""

import json
import random
import re
from pathlib import Path

import pytest

from charge import resume, scenario
from tests.conftest import DEMO, auth

RACINE = Path(__file__).resolve().parents[2]


def test_points_dans_le_rayon_autour_du_centre():
    alea = random.Random(1)
    centre = (36.684, 4.852)
    distances = [scenario.distance_m(centre, scenario.point_autour(centre, 400, alea)) for _ in range(500)]
    assert max(distances) <= 401
    assert min(distances) < 100 and max(distances) > 300  # répartis dans tout le disque


def test_corps_sans_texte_libre_invente():
    alea = random.Random(2)
    corps = scenario.corps_signalement((36.684, 4.852), alea)
    assert corps["categorie"] in scenario.CATEGORIES
    assert corps["description"] == scenario.DESCRIPTION
    position = scenario.corps_position((36.684, 4.852), "gps", alea)["positions"][0]
    assert position["source"] == "gps" and position["precision_m"] == 15


def test_categories_du_referentiel_des_signalements():
    from app.modules.signalements.referentiels import EVENEMENTS

    assert set(scenario.CATEGORIES) <= set(EVENEMENTS)


def test_adresses_d_essai_reconnaissables():
    assert scenario.email_citoyen(7) == "citoyen0007@essai-charge.dz"
    assert scenario.email_demo("apc.elkseur") == "apc.elkseur@cadm.dz"


@pytest.fixture
def essai(client, demo):
    demo("apc.elkseur")  # charge le jeu de démonstration
    return scenario.preparer(client, DEMO, citoyens=4)


def test_preparation_declenche_plusieurs_plans_et_cree_les_comptes(client, essai):
    plans = [p for c in essai["communes"].values() for p in c["plans"]]
    assert len(plans) == 4 and len(set(plans)) == 4
    assert [c["commune"] for c in essai["citoyens"]] == ["elkseur", "bejaia", "elkseur", "bejaia"]
    for commune in essai["communes"].values():
        assert commune["en_service"] and commune["lecteurs"]
    # Rien de secret dans la description de l'essai.
    texte = json.dumps(essai)
    assert DEMO not in texte and "access_token" not in texte and "Bearer" not in texte


def test_preparation_relancee_sur_la_meme_base(client, essai):
    # Les citoyens existent déjà : la préparation se reconnecte au lieu d'échouer.
    autre = scenario.preparer(client, DEMO, citoyens=4)
    assert [c["email"] for c in autre["citoyens"]] == [c["email"] for c in essai["citoyens"]]


def test_les_corps_du_scenario_sont_acceptes(client, essai):
    alea = random.Random(3)
    for slug, commune in essai["communes"].items():
        centre = tuple(commune["centre"])
        citoyen = next(c["email"] for c in essai["citoyens"] if c["commune"] == slug)
        jeton = scenario.connexion(client, citoyen, DEMO)
        for categorie in scenario.CATEGORIES:
            corps = {**scenario.corps_signalement(centre, alea), "categorie": categorie}
            res = client.post("/api/signalements", headers=auth(jeton), data=corps)
            assert res.status_code == 201, (categorie, res.text)
        assert client.get("/api/signalements/mes", headers=auth(jeton)).status_code == 200
        assert client.get("/api/situation", headers=auth(jeton)).status_code == 200
        compte = commune["en_service"][0]
        jeton = scenario.connexion(client, compte["email"], DEMO)
        res = client.post("/api/suivi/positions", headers=auth(jeton),
                          json=scenario.corps_position(centre, compte["source"], alea))
        assert res.status_code == 200, res.text
        # Un compte en service sur plusieurs plans de sa commune : une position par plan.
        assert res.json()["enregistrees"] >= 1 and set(res.json()["plans"]) <= set(commune["plans"])
        lecteur = scenario.connexion(client, commune["lecteurs"][0], DEMO)
        for pid in commune["plans"]:
            assert client.get(f"/api/plans/{pid}/suivi", headers=auth(lecteur)).status_code in (200, 403, 404)
        assert client.get(f"/api/plans/{commune['plans'][0]}/suivi", headers=auth(lecteur)).status_code == 200


def test_preparation_echoue_proprement_sans_jeu_de_demonstration(client):
    with pytest.raises(scenario.ErreurPreparation):
        scenario.preparer(client, DEMO, citoyens=1)


def test_resume_des_mesures_et_seuils(tmp_path):
    stats = tmp_path / "essai_stats.csv"
    stats.write_text(
        "Type,Name,Request Count,Failure Count,Median Response Time,Average Response Time,Min Response Time,"
        "Max Response Time,Average Content Size,Requests/s,Failures/s,50%,66%,75%,80%,90%,95%,98%,99%,99.9%,"
        "99.99%,100%\n"
        "POST,signalement,120,0,45,52.1,20,300,400,2.0,0,45,50,55,60,80,95,150,200,300,300,300\n"
        "GET,flux,10,1,900,950,800,1200,0,0.2,0.02,900,950,1000,1000,1100,1200,1200,1200,1200,1200,1200\n"
        ",Aggregated,130,1,50,60,20,1200,380,2.2,0.02,50,55,60,65,90,120,900,1100,1200,1200,1200\n",
        encoding="utf-8")
    lignes = resume.lire(stats)
    assert [ligne.nom for ligne in lignes] == ["signalement", "flux", "Aggregated"]
    tableau = resume.tableau(lignes)
    assert "| POST | signalement | 120 | 0 | 45 | 95 | 300 | 2.0 |" in tableau
    assert resume.ecarts(lignes, max_echecs=0) == ["flux : 1 échec(s) sur 10"]
    assert resume.ecarts(lignes, max_echecs=1) == []


def test_ci_a_un_passage_court():
    ci = (RACINE / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "\n  charge:\n" in ci
    job = ci.split("\n  charge:\n", 1)[1]
    assert "locust" in job and "--run-time" in job and "charge/resume.py" in job


def test_passage_de_la_ci_dure_quelques_secondes():
    ci = (RACINE / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    job = ci.split("\n  charge:\n", 1)[1]
    duree = re.search(r"--run-time (\d+)s", job)
    assert duree and int(duree.group(1)) <= 20
