from unittest.mock import MagicMock, patch

from tests.conftest import auth, create_signalement, register


def _client(status_code: int, data: dict):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = data
    inst = MagicMock()
    inst.post.return_value = resp
    cm = MagicMock()
    cm.__enter__.return_value = inst
    return cm, inst


def test_actions_ia_non_authentifie_refuse(client):
    assert client.post("/api/signalements/1/actions-ia", json={}).status_code == 401


def test_actions_ia_citoyen_refuse(client):
    token = register(client, "citoyen.actions@test.dz")
    sid = create_signalement(client, token).json()["id"]
    assert client.post(f"/api/signalements/{sid}/actions-ia", headers=auth(token), json={}).status_code == 403


def test_actions_ia_pco_recoit_des_mesures_sourcees(client, demo):
    citoyen = register(client, "citoyen.actions@test.dz")
    sid = create_signalement(
        client,
        citoyen,
        description="L'eau monte et plusieurs habitations sont inondées.",
        nombre_personnes="34",
        degats="cultures",
    ).json()["id"]
    token = demo("resp.m1.elkseur")

    payload = {
        "mesures": [
            {"mesure": "Évacuer les habitations exposées.", "pertinence": "Met les familles à l'abri.", "source": "Plan inondation §13"},
            {"mesure": "Surveiller la montée des eaux.", "pertinence": "Anticipe l'aggravation.", "source": "Plan inondation §148"},
        ],
        "sources": ["Plan inondation §13", "Plan inondation §148"],
        "abstention": False,
    }
    cm, inst = _client(200, payload)
    with patch("app.modules.assistant_ia.service.httpx.Client", return_value=cm):
        res = client.post(
            f"/api/signalements/{sid}/actions-ia",
            headers=auth(token),
            json={"categorie": "inondation", "gravite": 3},
        )

    assert res.status_code == 200, res.text
    data = res.json()
    assert data["abstention"] is False
    assert [m["mesure"] for m in data["mesures"]] == [
        "Évacuer les habitations exposées.",
        "Surveiller la montée des eaux.",
    ]
    assert data["mesures"][0]["source"] == "Plan inondation §13"

    envoye = inst.post.call_args.kwargs["json"]
    assert envoye["type_catastrophe"] == "Inondation"
    assert envoye["gravite"] == 3
    assert envoye["nombre_personnes"] == 34
    assert envoye["lieu"] == "El Kseur"
    assert envoye["description"].startswith("L'eau monte")


def test_actions_ia_abstention_quand_l_ia_ne_propose_rien(client, demo):
    citoyen = register(client, "citoyen.actions@test.dz")
    sid = create_signalement(client, citoyen).json()["id"]
    token = demo("resp.m1.elkseur")

    cm, _ = _client(200, {"mesures": [], "sources": [], "abstention": True})
    with patch("app.modules.assistant_ia.service.httpx.Client", return_value=cm):
        res = client.post(f"/api/signalements/{sid}/actions-ia", headers=auth(token), json={})

    assert res.status_code == 200
    data = res.json()
    assert data["abstention"] is True and data["mesures"] == [] and data["sources"] == []


def test_actions_ia_signalement_invisible_reste_introuvable(client, demo):
    citoyen = register(client, "citoyen.actions@test.dz")
    sid = create_signalement(client, citoyen).json()["id"]
    # Le responsable du module 2 n'a pas reçu ce signalement routé vers la Protection civile.
    res = client.post(
        f"/api/signalements/{sid}/actions-ia",
        headers=auth(demo("resp.m2.elkseur")),
        json={},
    )
    assert res.status_code == 404
