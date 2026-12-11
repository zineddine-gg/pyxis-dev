"""Tests de l'API de suggestion automatique de type et gravité (D10)."""

from tests.conftest import auth


def test_suggestion_inondation_critique(client, demo):
    token = demo("citoyen.elkseur")
    res = client.post(
        "/api/signalements/suggerer",
        headers=auth(token),
        json={
            "description": "Crue brutale et catastrophique de l'oued Soummam suite aux orages, maisons inondées avec 10 personnes sur le toit, risque de noyade et deces.",
            "degats": [],
            "nombre_personnes": 10,
        },
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["categorie"] == "inondation"
    assert data["gravite"] == 4
    assert data["confiance"] >= 0.7


def test_suggestion_incendie_foret(client, demo):
    token = demo("citoyen.elkseur")
    res = client.post(
        "/api/signalements/suggerer",
        headers=auth(token),
        json={
            "description": "Important feu de forêt avec fumée épaisse et flammes visibles dans le maquis au-dessus du village.",
            "degats": [],
            "nombre_personnes": 0,
        },
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["categorie"] == "incendie_foret"
    assert data["gravite"] in (2, 3, 4)
