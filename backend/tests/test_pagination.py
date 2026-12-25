"""Pagination des listes : `?limit=` et `?offset=` sur les collections qui grandissent."""

from tests.conftest import auth, create_signalement, territoire_id


def _ids(client, url, token, **params):
    res = client.get(url, headers=auth(token), params=params)
    assert res.status_code == 200, res.text
    body = res.json()
    assert isinstance(body, list)
    return [row["id"] for row in body]


def test_signalements_mes_are_paginated(client, demo):
    citoyen = demo("citoyen.a")
    commune = territoire_id(client, citoyen, "Commune A (test)")
    ids = []
    for n in range(3):
        res = create_signalement(
            client, citoyen, categorie="incendie_foret", commune_id=str(commune),
            description=f"Feu de forêt numéro {n} au-dessus du village.",
        )
        assert res.status_code == 201, res.text
        ids.append(res.json()["id"])

    # Du plus récent au plus ancien : la pagination garde cet ordre.
    assert _ids(client, "/api/signalements/mes", citoyen) == ids[::-1]
    assert _ids(client, "/api/signalements/mes", citoyen, limit=2) == ids[::-1][:2]
    assert _ids(client, "/api/signalements/mes", citoyen, offset=2) == ids[::-1][2:]
    assert _ids(client, "/api/signalements/mes", citoyen, limit=1, offset=1) == [ids[::-1][1]]

    # Le paramètre `statut` reste combinable avec la pagination.
    assert _ids(client, "/api/signalements/mes", citoyen, statut="non_verifie", limit=1) == [ids[-1]]


def test_module_alerts_are_paginated(client, demo):
    citoyen = demo("citoyen.a")
    commune = territoire_id(client, citoyen, "Commune A (test)")
    ids = []
    for n in range(3):
        res = create_signalement(
            client, citoyen, categorie="incendie_foret", commune_id=str(commune),
            latitude=str(36.60 + n * 0.05), longitude="4.85",  # trois feux éloignés : trois cartes (25/12)
            description=f"Alerte feu numéro {n}, le front progresse.",
        )
        ids.append(res.json()["id"])

    pco = demo("resp.m1.a")
    assert _ids(client, "/api/module/alertes", pco, limit=2) == ids[::-1][:2]
    assert _ids(client, "/api/module/alertes", pco, limit=2, offset=2) == ids[::-1][2:]


def test_pagination_parameters_are_validated(client, demo):
    citoyen = demo("citoyen.a")
    url = "/api/signalements/mes"
    for params in ({"limit": 0}, {"limit": 201}, {"offset": -1}):
        res = client.get(url, headers=auth(citoyen), params=params)
        assert res.status_code == 422, params
    # Les bornes hautes sont acceptées.
    assert client.get(url, headers=auth(citoyen), params={"limit": 200}).status_code == 200


def test_users_and_plans_lists_are_paginated(client, demo, admin_token):
    premiere = client.get("/api/utilisateurs", headers=auth(admin_token), params={"limit": 5}).json()
    seconde = client.get("/api/utilisateurs", headers=auth(admin_token), params={"limit": 5, "offset": 5}).json()
    assert len(premiere) == 5 and len(seconde) == 5
    assert {u["id"] for u in premiere}.isdisjoint({u["id"] for u in seconde})

    assert client.get("/api/plans", headers=auth(demo("wali")), params={"limit": 1}).json() == []
    assert client.get("/api/plans", headers=auth(demo("wali")), params={"limit": 0}).status_code == 422
