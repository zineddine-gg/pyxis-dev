"""Tests de non-régression de l'IA (Sprint 5).

Ces tests verrouillent les comportements corrigés pendant le sprint et les
seuils déjà atteints. Ils s'exécutent hors ligne, en complément de la phase 1.

Anomalies historiquement corrigées et couvertes ici :
- refus strict hors corpus et suppression des sources en cas de non-correspondance
  (commit bbed8f0) ;
- application du prompt système pour le refus strict (commit 7fb564b) ;
- classification D10 sur les 40 signalements étiquetés (concordance ≥ 70 %).
"""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.suggestion import router as suggestion_router
from app.llm.classifier import classifier_texte
from app.llm.generator import MESSAGE_REFUS_DOCUMENTS, _message_refus, repondre_question
from app.schemas.scenario import DemandeQuestion

RACINE_PROJET = Path(__file__).resolve().parents[2]

with open(RACINE_PROJET / "signalements_eval.json", encoding="utf-8") as _f:
    SIGNALEMENTS = json.load(_f)["signalements"]

with open(RACINE_PROJET / "questions_benchmark.json", encoding="utf-8") as _f:
    QUESTIONS_PIEGES = [
        q for q in json.load(_f)["questions"] if q["type"] == "out_of_corpus"
    ]


def _extraits() -> list[dict]:
    return [
        {
            "source": "Exemple_scenario_ORSEC_inondation.pdf",
            "chunk_index": 1,
            "section": "Consignes",
            "content": "Ouvrir le poste de commandement et alerter la population.",
            "distance": 0.18,
        }
    ]


def _suggerer(description: str) -> dict:
    return classifier_texte(description, degats=[], nombre_personnes=0)


@pytest.mark.non_regression
def test_regression_refus_strict_hors_corpus_sans_source():
    """Un refus ne doit jamais laisser fuiter une source ou un passage."""
    with (
        patch("app.llm.generator._retrieve", return_value=_extraits()),
        patch(
            "app.llm.generator.generate",
            return_value="Je ne peux pas répondre : cette information n'est pas mentionnée.",
        ),
    ):
        resultat = repondre_question(
            MagicMock(),
            DemandeQuestion(question="Quel est le salaire d'un ingénieur en 1998 ?"),
        )

    assert resultat.reponse == MESSAGE_REFUS_DOCUMENTS
    assert resultat.sources == []
    assert resultat.passages == []


@pytest.mark.non_regression
@pytest.mark.parametrize("question", QUESTIONS_PIEGES, ids=lambda q: f"Q{q['id']}")
def test_regression_les_questions_pieges_sont_refusees(question):
    """Chaque question hors corpus doit être refusée, même si la recherche renvoie un extrait."""
    with (
        patch("app.llm.generator._retrieve", return_value=_extraits()),
        patch(
            "app.llm.generator.generate",
            return_value="Cette information n'est pas documentée dans les extraits ORSEC.",
        ),
    ):
        resultat = repondre_question(
            MagicMock(), DemandeQuestion(question=question["question"])
        )

    assert resultat.reponse == _message_refus(question["question"])
    assert resultat.sources == []


@pytest.mark.non_regression
def test_regression_prompt_systeme_transmis_au_modele():
    with (
        patch("app.llm.generator._retrieve", return_value=_extraits()),
        patch("app.llm.generator.generate", return_value="Réponse.") as generation,
    ):
        repondre_question(MagicMock(), DemandeQuestion(question="Que faire en cas de crue ?"))

    system = generation.call_args.kwargs["system"]
    assert "uniquement les informations contenues dans les extraits" in system
    assert "réponds exactement : refus" in system.lower()


@pytest.mark.non_regression
def test_regression_classification_d10_sur_les_40_signalements():
    """La classification locale doit rester au-dessus du seuil de 70 %."""
    resultats = [
        classifier_texte(
            s["description"],
            degats=s.get("degats_attendus", []),
            nombre_personnes=s.get("nombre_personnes", 0),
        )
        for s in SIGNALEMENTS
    ]

    categories = sum(
        r["categorie"] == s["categorie_attendue"]
        for r, s in zip(resultats, SIGNALEMENTS)
    )
    gravites = sum(
        r["gravite"] == s["gravite_attendue"] for r, s in zip(resultats, SIGNALEMENTS)
    )
    globales = sum(
        r["categorie"] == s["categorie_attendue"]
        and r["gravite"] == s["gravite_attendue"]
        for r, s in zip(resultats, SIGNALEMENTS)
    )

    assert len(resultats) == 40
    assert categories / len(resultats) * 100 >= 97.5
    assert gravites / len(resultats) * 100 >= 95.0
    assert globales / len(resultats) * 100 >= 97.0


@pytest.mark.non_regression
@pytest.mark.parametrize(
    "description,categorie,gravite",
    [
        (
            "Crue brutale et catastrophique de l'oued Soummam, maisons inondées "
            "avec 10 personnes sur le toit, risque de noyade et décès.",
            "inondation",
            4,
        ),
        (
            "Légère fumée blanche au fond d'un maquis isolé, aucun arbre en flamme, "
            "situation surveillée sans danger.",
            "incendie_foret",
            1,
        ),
        (
            "Grave collision frontale entre un bus et un camion, plusieurs blessés "
            "graves incarcérés et circulation bloquée.",
            "accident_route",
            3,
        ),
        (
            "Fuite de gaz de ville avec odeur persistante et bonbonne endommagée.",
            "fuite_gaz",
            2,
        ),
    ],
)
def test_regression_cas_sensibles_de_classification(description, categorie, gravite):
    resultat = _suggerer(description)
    assert resultat["categorie"] == categorie
    assert resultat["gravite"] == gravite
    assert 0.5 <= resultat["confiance"] <= 0.99
    assert resultat["explication"]


@pytest.mark.non_regression
def test_regression_contrat_http_de_la_suggestion():
    app = FastAPI()
    app.include_router(suggestion_router)
    client = TestClient(app)

    res = client.post(
        "/suggest",
        json={
            "description": "Important feu de forêt avec flammes visibles dans le maquis.",
            "degats": [],
            "nombre_personnes": 0,
        },
    )

    assert res.status_code == 200
    data = res.json()
    assert set(data) == {"categorie", "gravite", "confiance", "explication"}
    assert data["categorie"] == "incendie_foret"
    assert 1 <= data["gravite"] <= 4


@pytest.mark.non_regression
def test_regression_validation_entree_suggestion():
    app = FastAPI()
    app.include_router(suggestion_router)
    client = TestClient(app)

    res = client.post("/suggest", json={"description": "abc"})
    assert res.status_code == 422
