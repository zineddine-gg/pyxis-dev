"""L6 (EQ02-455), partie soumise à un ordre de changement : sites d'hébergement provisoire du module 7 (art. 16 ;
loi 24-04, art. 68). Fichier à part pour pouvoir retirer cette partie sans toucher au reste de L6."""

import pytest

from tests.conftest import auth, evac_decl

SITES = "/api/hebergement/sites"


@pytest.fixture(autouse=True)
def _date_fixe(jour):
    return jour


# ---------------------------------------------------------------------- hébergement provisoire (module 7, OC)


def _declencher(client, token: str, type_code: str) -> dict:
    res = client.post("/api/plans", headers=auth(token), json={**evac_decl(type_code), "type_code": type_code, "motif": "Crue de l'oued Soummam."})
    assert res.status_code == 201, res.text
    return res.json()


def test_sites_d_hebergement_recenses_puis_ouverts_pendant_le_plan(client, demo):
    pcf7, pco7, apc = demo("pcf.m7.elkseur"), demo("resp.m7.elkseur"), demo("apc.elkseur")
    # Rien n'est pré-rempli : sans document de la Protection civile, aucun site.
    assert client.get(SITES, headers=auth(apc)).json() == []
    site = {"nom": "Salle omnisports", "capacite": 120, "source_document": "Document de la Protection civile, réf. test"}
    assert client.post(SITES, headers=auth(pco7), json=site).status_code == 403
    assert client.post(SITES, headers=auth(demo("pcf.elkseur")), json=site).status_code == 403
    assert client.post(SITES, headers=auth(pcf7), json={**site, "source_document": ""}).status_code == 422
    res = client.post(SITES, headers=auth(pcf7), json=site)
    assert res.status_code == 201, res.text
    site_id = res.json()["id"]
    assert client.post(SITES, headers=auth(pcf7), json=site).status_code == 409
    assert [s["id"] for s in client.get(SITES, headers=auth(apc)).json()] == [site_id]

    plan = _declencher(client, apc, "C2")
    base = f"/api/plans/{plan['id']}/hebergement"
    assert client.put(f"{base}/{site_id}", headers=auth(pco7), json={"occupation": 10}).status_code == 409
    assert client.post(f"{base}/{site_id}/ouvrir", headers=auth(demo("resp.m1.elkseur"))).status_code == 403
    assert client.post(f"{base}/{site_id}/ouvrir", headers=auth(pco7)).status_code == 200
    assert client.post(f"{base}/{site_id}/ouvrir", headers=auth(pco7)).status_code == 409
    assert client.put(f"{base}/{site_id}", headers=auth(pco7), json={"occupation": 150}).status_code == 422
    res = client.put(f"{base}/{site_id}", headers=auth(pco7), json={"occupation": 40})
    assert res.status_code == 200 and res.json()["occupation"] == 40
    resume = client.get(base, headers=auth(apc)).json()
    assert resume["sites_ouverts"] == 1 and resume["occupation"] == 40 and resume["capacite_ouverte"] == 120
    assert client.post(f"{SITES}/{site_id}/retirer", headers=auth(pcf7), json={"motif": "ferme"}).status_code == 409
    assert client.post(f"{base}/{site_id}/fermer", headers=auth(pcf7)).status_code == 200
    assert client.get(base, headers=auth(apc)).json()["occupation"] == 0

    # Plan d'un type qui ne mobilise pas le module 7 : pas d'ouverture.
    autre = _declencher(client, apc, "C8")
    assert client.post(f"/api/plans/{autre['id']}/hebergement/{site_id}/ouvrir", headers=auth(pco7)).status_code == 409
    assert client.post(f"{SITES}/{site_id}/retirer", headers=auth(pcf7), json={"motif": "ferme"}).status_code == 200
    assert client.get(SITES, headers=auth(apc)).json() == []


def _notifs(client, token: str, evenement: str) -> list[dict]:
    res = client.get("/api/notifications", headers=auth(token), params={"limit": 100})
    assert res.status_code == 200, res.text
    return [n for n in res.json() if n["evenement"] == evenement]


def test_occupation_des_sites_reprise_dans_le_point_de_situation(client, demo):
    """Correction du 11/12 : l'occupation tenue par le PCO du module 7 est reprise dans le point de situation (formulaire
    du PCO du module 7, message au PCF, bilan du plan). Le chiffre « hébergés » reste saisi par le PCO."""
    pcf7, pco7, apc = demo("pcf.m7.elkseur"), demo("resp.m7.elkseur"), demo("apc.elkseur")
    site = {"nom": "Salle omnisports", "capacite": 120, "source_document": "Document de la Protection civile, réf. test"}
    site_id = client.post(SITES, headers=auth(pcf7), json=site).json()["id"]
    plan = _declencher(client, apc, "C2")
    pid = plan["id"]

    # Aucun site ouvert : rien n'est repris (rien d'inventé).
    assert client.get(f"/api/plans/{pid}/points-situation/options", headers=auth(pco7)).json()["hebergement"] is None
    assert client.get(f"/api/plans/{pid}/bilan", headers=auth(apc)).json()["hebergement"] is None

    base = f"/api/plans/{pid}/hebergement/{site_id}"
    assert client.post(f"{base}/ouvrir", headers=auth(pco7)).status_code == 200
    assert client.put(base, headers=auth(pco7), json={"occupation": 40}).status_code == 200

    options = client.get(f"/api/plans/{pid}/points-situation/options", headers=auth(pco7)).json()
    assert options["hebergement"]["sites_ouverts"] == 1
    assert (options["hebergement"]["occupation"], options["hebergement"]["capacite"]) == (40, 120)
    # Le PCO de la Protection civile n'a pas cette reprise : elle concerne le module 7.
    assert client.get(f"/api/plans/{pid}/points-situation/options", headers=auth(demo("resp.m1.elkseur"))).json()["hebergement"] is None

    res = client.post(f"/api/plans/{pid}/points-situation", headers=auth(pco7), json={"heberges": 40})
    assert res.status_code == 201, res.text
    assert res.json()["heberges"] == 40
    messages = [n["message"] for n in _notifs(client, pcf7, "POINT_SITUATION")]
    assert any("occupation 40 / 120" in m for m in messages), messages

    bilan = client.get(f"/api/plans/{pid}/bilan", headers=auth(apc)).json()
    assert bilan["hebergement"]["occupation"] == 40 and bilan["hebergement"]["sites_ouverts"] == 1
    assert [p["heberges"] for p in bilan["derniers_points"] if p["module_numero"] == 7] == [40]

    # Site fermé : plus rien d'ouvert, plus de reprise.
    assert client.post(f"{base}/fermer", headers=auth(pco7)).status_code == 200
    assert client.get(f"/api/plans/{pid}/bilan", headers=auth(apc)).json()["hebergement"] is None
