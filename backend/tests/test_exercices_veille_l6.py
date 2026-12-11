"""L6 (EQ02-455) : programme annuel des exercices (décret 19-59, art. 47), cellule de veille de la wilaya (art. 21) et
sites d'hébergement provisoire du module 7 (art. 16 ; loi 24-04, art. 68 ; partie soumise à un OC).

Jeu de démonstration (El Kseur, Béjaïa) ; date du jour fixée au 29/11/2026 (fixture `jour`)."""

from datetime import date

import pytest

from app.core import database
from app.modules.exercices.service import ExerciceService
from tests.conftest import auth, territoire_id
from tests.oc10 import Scene

EX = "/api/exercices"
BV = "/api/veille/bulletins"


@pytest.fixture(autouse=True)
def _date_fixe(jour):
    return jour


def _notifs(client, token: str, evenement: str) -> list[dict]:
    res = client.get("/api/notifications", headers=auth(token), params={"limit": 100})
    assert res.status_code == 200, res.text
    return [n for n in res.json() if n["evenement"] == evenement]


def _rappeler() -> int:
    with database.new_session() as session:
        return len(ExerciceService(session).rappeler())


# ---------------------------------------------------------------------- exercices (art. 47)


def test_exercice_programme_rappele_puis_lance_en_plan_d_exercice(client, demo, jour):
    apc = demo("apc.elkseur")
    corps = {"date_prevue": "2026-12-01", "type_code": "C2"}
    assert client.post(EX, headers=auth(demo("citoyen.elkseur")), json=corps).status_code == 403
    assert client.post(EX, headers=auth(demo("sg.elkseur")), json=corps).status_code == 403
    assert client.post(EX, headers=auth(apc), json={**corps, "date_prevue": "2026-11-01"}).status_code == 422
    res = client.post(EX, headers=auth(apc), json=corps)
    assert res.status_code == 201, res.text
    ex = res.json()
    assert ex["statut"] == "prevu" and ex["territoire_nom"] == "El Kseur" and ex["plan_id"] is None
    assert client.post(EX, headers=auth(apc), json=corps).status_code == 409

    # Moins de 7 jours avant la date : rappel tout de suite, une seule fois (autorité et SG).
    assert _notifs(client, demo("sg.elkseur"), "EXERCICE_PROGRAMME")
    assert len(_notifs(client, apc, "EXERCICE_RAPPEL")) == 1
    assert len(_notifs(client, demo("sg.elkseur"), "EXERCICE_RAPPEL")) == 1
    assert _rappeler() == 0

    # Lecture : l'autorité, le SG, le wali (communes de sa wilaya) ; pas les modules ni une autre commune.
    assert [e["id"] for e in client.get(EX, headers=auth(demo("sg.elkseur"))).json()] == [ex["id"]]
    assert ex["id"] in [e["id"] for e in client.get(EX, headers=auth(demo("wali"))).json()]
    assert client.get(EX, headers=auth(demo("apc.bejaia"))).json() == []
    assert client.get(EX, headers=auth(demo("resp.m1.elkseur"))).status_code == 403

    # Lancement à partir de la date prévue seulement ; il déclenche le plan en exercice.
    assert client.post(f"{EX}/{ex['id']}/lancer", headers=auth(apc), json={}).status_code == 422
    jour(date(2026, 12, 1))
    assert client.post(f"{EX}/{ex['id']}/lancer", headers=auth(demo("wali")), json={}).status_code == 403
    res = client.post(f"{EX}/{ex['id']}/lancer", headers=auth(apc), json={})
    assert res.status_code == 200, res.text
    lance = res.json()
    assert lance["statut"] == "lance" and lance["plan_id"] is not None and lance["plan_actif"]
    plan = client.get(f"/api/plans/{lance['plan_id']}", headers=auth(apc)).json()
    assert plan["exercice"] is True and plan["type"]["code"] == "C2"
    assert client.post(f"{EX}/{ex['id']}/lancer", headers=auth(apc), json={}).status_code == 409


def test_exercice_rappel_periodique_et_annulation(client, demo, jour):
    wali = demo("wali")
    res = client.post(EX, headers=auth(wali), json={"date_prevue": "2026-12-20", "type_code": "C4"})
    assert res.status_code == 201, res.text
    ex = res.json()
    assert not _notifs(client, wali, "EXERCICE_RAPPEL")
    assert _rappeler() == 0
    jour(date(2026, 12, 14))
    assert _rappeler() == 1 and _rappeler() == 0
    assert len(_notifs(client, wali, "EXERCICE_RAPPEL")) == 1

    url = f"{EX}/{ex['id']}/annuler"
    assert client.post(url, headers=auth(demo("apc.elkseur")), json={"motif": "meteo"}).status_code == 404
    assert client.post(url, headers=auth(wali), json={"motif": "autre"}).status_code == 422
    res = client.post(url, headers=auth(wali), json={"motif": "meteo"})
    assert res.status_code == 200 and res.json()["statut"] == "annule"
    assert res.json()["motif_annulation_libelle"] == "Conditions météorologiques"
    assert client.post(url, headers=auth(wali), json={"motif": "meteo"}).status_code == 409
    assert client.post(f"{EX}/{ex['id']}/lancer", headers=auth(wali), json={}).status_code == 409


# ---------------------------------------------------------------------- cellule de veille (art. 21)


def test_bulletin_de_veille_previent_les_autorites_concernees(client, demo, admin_token):
    s = Scene(client, admin_token)
    s.creer("veille", "Cellule de veille de Béjaïa", "veille", "Béjaïa", "wilaya")
    elkseur = territoire_id(client, admin_token, "El Kseur")
    corps = {"type_code": "C2", "niveau": "danger", "source": "meteo", "commune_ids": [elkseur], "duree_heures": 24}

    assert client.post(BV, headers=auth(demo("wali")), json=corps).status_code == 403
    assert client.post(BV, headers=s.h("veille"), json={**corps, "duree_heures": 5}).status_code == 422
    assert client.post(BV, headers=s.h("veille"), json={**corps, "source": "autre"}).status_code == 422
    choix = client.get("/api/veille/choix", headers=s.h("veille")).json()
    assert elkseur in [c["id"] for c in choix["communes"]]
    zones = [z["id"] for z in choix["zones"]][:1]
    res = client.post(BV, headers=s.h("veille"), json={**corps, "zone_ids": zones})
    assert res.status_code == 201, res.text
    b = res.json()
    assert b["etat"] == "en_cours" and b["niveau_libelle"] == "Danger" and b["reference"].startswith("BV-")
    # Le bulletin ne change pas l'état des zones citées : la Protection civile décide de leur surveillance.
    assert all(z["etat_surveillance"] == "normale" for z in b["zones"])

    for qui in ("wali", "apc.elkseur", "sg.elkseur", "resp.m1.elkseur"):
        assert _notifs(client, demo(qui), "BULLETIN_VEILLE"), qui
    assert not _notifs(client, demo("apc.bejaia"), "BULLETIN_VEILLE")
    assert not _notifs(client, demo("resp.m7.elkseur"), "BULLETIN_VEILLE")
    assert [x["id"] for x in client.get(BV, headers=auth(demo("apc.elkseur"))).json()] == [b["id"]]
    assert client.get(BV, headers=auth(demo("apc.bejaia"))).json() == []
    assert client.get(f"{BV}/{b['id']}", headers=auth(demo("apc.bejaia"))).status_code == 404
    assert client.get(BV, headers=auth(demo("citoyen.elkseur"))).status_code == 403

    url = f"{BV}/{b['id']}/lever"
    assert client.post(url, headers=auth(demo("wali")), json={"motif": "fin_menace"}).status_code == 403
    res = client.post(url, headers=s.h("veille"), json={"motif": "fin_menace"})
    assert res.status_code == 200 and res.json()["etat"] == "levee"
    assert client.post(url, headers=s.h("veille"), json={"motif": "fin_menace"}).status_code == 409
    assert _notifs(client, demo("apc.elkseur"), "BULLETIN_VEILLE_LEVE")
    assert client.get(BV, headers=auth(demo("wali")), params={"en_cours": True}).json() == []
