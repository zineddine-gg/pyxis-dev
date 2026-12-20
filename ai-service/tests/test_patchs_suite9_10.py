"""Patchs IA appliqués le 19/12 : zone d'évacuation proposée (suite 10) et scénario d'exercice (suite 9, tâche 68).

Le modèle est remplacé par une réponse fixe : on vérifie les garde-fous, pas le modèle."""

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import exercices, zone_evacuation

FAITS = {
    "type_code": "C4", "type": "feu de forêt", "territoire": "El Kseur", "wilaya": "Béjaïa",
    "centre": {"latitude": 36.684, "longitude": 4.852, "source": "signalement"},
    "thinkhazard": {"aleas": {"WF": "HIG"}, "niveau_retenu": "HIG", "source": "ThinkHazard (GFDRR), données 2020"},
    "zones_risque": [{"id": 12, "libelle": "Forêt d'essai", "type_code": "C4", "niveau": "eleve",
                      "latitude": 36.7, "longitude": 4.8, "rayon_m": 900}],
    "cartes_ons": {"couvert": True, "cours_eau_m": 640, "constructions": 182, "equipements": {"education": 1},
                   "lieux": [{"nom": "Soummam", "distance_m": 650}]},
    "donnees_manquantes": ["relief", "foret"],
    "proposition_regles": {"mode": "cercle", "zone_id": None, "latitude": 36.684, "longitude": 4.852, "rayon_m": 1500},
    "bornes_rayon_m": [50, 20000],
}


def _client(router) -> TestClient:
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def _faux(monkeypatch, module, *reponses):
    restes = list(reponses)
    monkeypatch.setattr(module, "generate", lambda *a, **k: json.dumps(restes.pop(0) if len(restes) > 1 else restes[0]))


def test_zone_cercle_centre_force_et_rayon_borne(monkeypatch):
    _faux(monkeypatch, zone_evacuation, {
        "mode": "cercle", "zone_id": None, "rayon_m": 9000,
        "raison": "Feu de forêt, risque élevé à Béjaïa : la zone autour de El Kseur est élargie vers la Soummam.",
        "raison_ar": "حريق غابة، خطر مرتفع.", "donnees_manquantes": ["contour du massif forestier"]})
    r = _client(zone_evacuation.router).post("/proposer-zone-evacuation", json=FAITS)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["mode"] == "cercle" and (d["latitude"], d["longitude"]) == (36.684, 4.852)
    assert d["rayon_m"] == 3000  # double des règles au plus
    assert set(d["lieux_cites"]) == {"El Kseur", "Béjaïa", "Soummam"}
    assert d["raison_ar"]


def test_zone_inconnue_devient_cercle(monkeypatch):
    _faux(monkeypatch, zone_evacuation, {
        "mode": "zone", "zone_id": 99, "rayon_m": 1500,
        "raison": "Feu de forêt, risque élevé : cercle autour du lieu du signalement à El Kseur.",
        "raison_ar": "حريق", "donnees_manquantes": []})
    d = _client(zone_evacuation.router).post("/proposer-zone-evacuation", json=FAITS).json()
    assert d["mode"] == "cercle" and d["zone_id"] is None


def test_zone_recue_gardee(monkeypatch):
    _faux(monkeypatch, zone_evacuation, {
        "mode": "zone", "zone_id": 12, "rayon_m": 900,
        "raison": "La zone à risque saisie « Forêt d'essai » contient le lieu du signalement.",
        "raison_ar": "منطقة", "donnees_manquantes": []})
    d = _client(zone_evacuation.router).post("/proposer-zone-evacuation", json=FAITS).json()
    assert d["mode"] == "zone" and d["zone_id"] == 12 and d["rayon_m"] == 900


def test_nom_invente_refuse(monkeypatch):
    invente = {"mode": "cercle", "zone_id": None, "rayon_m": 1500,
               "raison": "Feu de forêt : évacuer le quartier de Tighilt et la cité Amrane à El Kseur.",
               "raison_ar": "حريق", "donnees_manquantes": []}
    _faux(monkeypatch, zone_evacuation, invente)
    r = _client(zone_evacuation.router).post("/proposer-zone-evacuation", json=FAITS)
    assert r.status_code == 502 and r.json()["detail"] == "nom_non_recu"


DEMANDE_68 = {
    "type_risque": "C4 - Feux de forêts", "territoire": "El Kseur", "niveau": "commune", "duree_heures": 3,
    "modules_cibles": [1, 2, 3, 4, 7, 8, 10, 12, 13], "langue": "fr", "type_code": "C4",
    "modules_par_phase": {"urgence": [1, 2, 3, 4, 7, 8, 10, 12, 13], "rehabilitation": [4, 7, 8, 12, 13]},
    "phases": ["urgence", "rehabilitation"],
    "natures": ["nouveau_signalement", "aggravation", "axe_coupe", "reseau_coupe"],
}

REPONSE_68 = {
    "titre": "Feu de forêt", "objectif_pedagogique": "o", "contexte_initial": "c",
    "deroule_minute": [{"horaire": "T+00:00", "phase": "Urgence", "evenement": "e",
                        "modules_impliques": ["M1 - Secours", "M6 - Énergie", "M9 - Eau"],
                        "actions_a_jouer": ["a"], "resultat_attendu": "r"}],
    "resultats_attendus_globaux": ["x"],
    "signalement_depart": {"nombre_personnes": 5000},
    "evenements": [
        {"nature": "aggravation", "phase": "urgence", "minutes": 30, "motif": "inconnu"},
        {"nature": "reseau_coupe", "phase": "urgence", "minutes": 60, "reseau": "electricite"},
        {"nature": "axe_coupe", "phase": "urgence", "minutes": 45},
        {"nature": "aggravation", "phase": "rehabilitation", "minutes": 30},
        {"nature": "axe_coupe", "phase": "rehabilitation", "minutes": 30},
        {"nature": "invente", "phase": "urgence", "minutes": 10},
    ],
}


@pytest.fixture()
def sans_rag(monkeypatch):
    monkeypatch.setattr(exercices, "search", lambda *a, **k: [])
    app = FastAPI()
    app.include_router(exercices.router)
    from app.core.db import get_db
    app.dependency_overrides[get_db] = lambda: None
    return TestClient(app)


def test_scenario_exercice_filtre(monkeypatch, sans_rag):
    _faux(monkeypatch, exercices, REPONSE_68)
    r = sans_rag.post("/scenarios/exercice", json=DEMANDE_68)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["signalement_depart"] == {"nombre_personnes": 1000}
    assert d["evenements"] == [
        {"nature": "aggravation", "phase": "urgence", "minutes": 30, "motif": "extension"},
        {"nature": "axe_coupe", "phase": "urgence", "minutes": 45},
        {"nature": "axe_coupe", "phase": "rehabilitation", "minutes": 30},
    ]  # C4 : pas de réseau (M6, M9, M11 absents), pas d'aggravation en relèvement, nature inconnue écartée
    assert d["deroule_minute"][0]["modules_impliques"] == ["M1 - Secours"]


def test_scenario_ia1_sans_natures_inchange(monkeypatch, sans_rag):
    reponse = {k: v for k, v in REPONSE_68.items() if k not in ("signalement_depart", "evenements")}
    _faux(monkeypatch, exercices, reponse)
    demande = {k: v for k, v in DEMANDE_68.items() if k not in ("natures", "modules_par_phase", "phases", "type_code")}
    d = sans_rag.post("/scenarios/exercice", json=demande).json()
    assert d["evenements"] is None and d["signalement_depart"] is None
