import json
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.llm.client import LLMError
from app.main import app


client = TestClient(app)


def test_brouillon_compte_rendu_retourne_les_5_champs():
    fake_json = json.dumps(
        {
            "actions": "Déploiement des équipes de pompage sur la zone basse.",
            "ressources_humaines": "2 agents mobilisés.",
            "moyens_materiels": "1 motopompe engagée.",
            "bilan": "Zone sécurisée sans victime.",
            "difficultes": "Accès ralenti par la montée des eaux.",
        }
    )
    with patch("app.api.rapports.generate", return_value=fake_json):
        res = client.post(
            "/rapports/brouillon-compte-rendu",
            json={
                "plan_reference": "PLAN-0001",
                "plan_libelle": "Inondation El Kseur",
                "territoire": "El Kseur",
                "niveau": "commune",
                "phase": "urgence",
                "phase_libelle": "Phase d'urgence",
                "module_numero": 1,
                "module_nom": "Secours et sauvetage",
                "faits": {"interventions": [{"titre": "Pompage"}]},
                "langue": "fr",
            },
        )
    assert res.status_code == 200
    data = res.json()
    assert data["actions"].startswith("Déploiement")
    assert data["moyens_materiels"] == "1 motopompe engagée."


def test_brouillon_compte_rendu_repli_factuel_si_ollama_indisponible():
    # 20/12 : le service renvoie un brouillon factuel (données de la base) quand Ollama ne répond pas.
    with patch("app.api.rapports.generate", side_effect=LLMError("Ollama down")):
        res = client.post(
            "/rapports/brouillon-compte-rendu",
            json={
                "plan_reference": "PLAN-0001",
                "plan_libelle": "Inondation El Kseur",
                "module_numero": 1,
                "module_nom": "Secours",
                "faits": {},
            },
        )
    assert res.status_code == 200
    assert isinstance(res.json(), dict)


def test_synthese_rapport_retourne_structure():
    fake_json = json.dumps(
        {
            "synthese": "Le plan communal a été levé après sécurisation complète.",
            "points_cles": ["2 modules engagés", "Aucune victime"],
            "recommandations": ["Renforcer le stock de motopompes"],
        }
    )
    with patch("app.api.rapports.generate", return_value=fake_json):
        res = client.post(
            "/rapports/synthese-rapport",
            json={
                "reference": "RAP-0001",
                "plan_libelle": "Inondation El Kseur",
                "destinataire": "Wali — Béjaïa",
                "contenu": {},
                "comptes_rendus": [{"phase": "urgence", "module_numero": 1, "module_nom": "Secours", "actions": "Pompage"}],
            },
        )
    assert res.status_code == 200
    data = res.json()
    assert len(data["points_cles"]) == 2
    assert len(data["recommandations"]) == 1
