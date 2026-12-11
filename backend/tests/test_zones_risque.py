"""Zones à risque (D15 ; canevas communal, fiches 01.ب et 11-01) : référentiel sourcé de la wilaya de Béjaïa,
consultation par tous les comptes de la wilaya, gestion par le secrétaire général seulement, contrôles."""

from sqlalchemy import select

from app.modules.journal.models import Journal
from app.modules.risques.referentiel import ZONES_BEJAIA, synchroniser_zones
from app.modules.risques.service import DISTANCE_MAX_KM, distance_km
from app.modules.territoires.repository import TerritoireRepository
from tests.conftest import auth, territoire_id

URL = "/api/zones-risque"


def _zone(client, token, **extra) -> dict:
    kseur = territoire_id(client, token, "El Kseur")
    data = {
        "territoire_id": kseur, "type_code": "C2", "niveau": "moyen", "libelle": "Oued Soummam — quartier bas",
        "description": "Crue de la Soummam en hiver : maisons du quartier bas inondées.",
        "latitude": 36.68, "longitude": 4.86, "rayon_m": 1200, "communes": ["El Kseur", "Oued Ghir"],
        "sources": [{"titre": "Étude hydrologique de la DRE", "url": "https://exemple.dz/etude.pdf"}],
    }
    data.update(extra)
    return client.post(URL, headers=auth(token), json=data)


def test_reference_zones_are_sourced_and_inside_their_territory(client, demo, db):
    zones = client.get(URL, headers=auth(demo("citoyen.elkseur"))).json()
    assert len(zones) == len(ZONES_BEJAIA) >= 80
    # Uniquement les documents remis par les autorités : plan inondation 2024-2025 et bilan feux 2024 de la DPC.
    assert {z["type_code"] for z in zones} == {"C2", "C4"}
    assert all(z["reference"] and z["actif"] and z["sources"] for z in zones)
    assert all(s["titre"].startswith(("Plan d'intervention « Inondation »", "Bilan de la campagne feux"))
               for z in zones for s in z["sources"])
    assert {z["territoire"] for z in zones} >= {"Béjaïa", "El Kseur", "Tichy", "Kherrata", "Akfadou", "Beni Ksila"}
    kseur = {z["libelle"] for z in zones if z["territoire"] == "El Kseur"}
    assert kseur == {"Cité des Martyrs (Berchiche)", "RN26 — sens unique", "Plaine de la Soummam à El Kseur"}
    # Tri : risques élevés d'abord ; un lieu non situé couvre toute sa commune (pas d'emprise).
    assert [z["niveau"] for z in zones] == sorted((z["niveau"] for z in zones), key=["eleve", "moyen", "faible"].index)
    assert any(z["rayon_m"] is None and z["territoire_type"] == "commune" for z in zones)
    repo = TerritoireRepository(db)
    for z in zones:
        if z["rayon_m"] is not None:
            t = repo.get(z["territoire_id"])
            assert distance_km(z["latitude"], z["longitude"], t.latitude, t.longitude) <= DISTANCE_MAX_KM[t.type], z["libelle"]
    # Synchronisation idempotente : rien n'est recréé.
    assert synchroniser_zones(db) == 0
    # Filtres.
    feux = client.get(URL, headers=auth(demo("citoyen.elkseur")), params={"type_code": "C4"}).json()
    assert feux and {z["type_code"] for z in feux} == {"C4"}
    assert all(z["niveau"] == "eleve" for z in client.get(URL, headers=auth(demo("wali")), params={"niveau": "eleve"}).json())


def test_every_account_of_the_wilaya_reads_the_zones_but_not_other_wilayas(client, demo):
    for name in ("agent.m1.elkseur", "resp.m4.bejaia", "pcf.elkseur", "apc.bejaia", "wali", "sg.elkseur", "ministre"):
        res = client.get(URL, headers=auth(demo(name)))
        assert res.status_code == 200 and len(res.json()) == len(ZONES_BEJAIA), name
        assert all(z["peut_gerer"] is False for z in res.json()) or name.startswith("sg"), name
    assert client.get(URL, headers=auth(demo("wali.15"))).json() == []  # wilaya de Tizi Ouzou
    zone = client.get(URL, headers=auth(demo("wali"))).json()[0]
    assert client.get(f"{URL}/{zone['id']}", headers=auth(demo("wali.15"))).status_code == 404
    assert client.get(URL).status_code == 401


def test_only_the_secretary_general_manages_zones_of_his_territory(client, demo, db):
    for name in ("apc.elkseur", "wali", "pcf.elkseur", "resp.m1.elkseur", "citoyen.elkseur"):
        assert _zone(client, demo(name)).status_code == 403, name
    sg = demo("sg.elkseur")
    assert [t["nom"] for t in client.get(f"{URL}/territoires", headers=auth(sg)).json()] == ["El Kseur"]
    assert client.get(f"{URL}/territoires", headers=auth(demo("apc.elkseur"))).json() == []
    res = _zone(client, sg)
    assert res.status_code == 201, res.text
    zone = res.json()
    assert zone["reference"] is False and zone["cree_par"].startswith("Secrétaire général") and zone["peut_gerer"] is True
    assert db.scalar(select(Journal).where(Journal.action == "ZONE_RISQUE_CREEE")) is not None
    # Le SG de la commune ne place rien chez la voisine ; celui de la wilaya place partout dans la wilaya.
    bejaia = territoire_id(client, sg, "Béjaïa")
    assert _zone(client, sg, territoire_id=bejaia, latitude=36.75, longitude=5.06).status_code == 403
    sg_w = demo("sg.wilaya")
    assert len(client.get(f"{URL}/territoires", headers=auth(sg_w)).json()) >= 17
    assert _zone(client, sg_w, territoire_id=bejaia, latitude=36.75, longitude=5.06, libelle="Quartier de la gare").status_code == 201
    # Le SG de Béjaïa ne modifie ni ne retire une zone d'El Kseur ; celui d'El Kseur, oui.
    assert client.patch(f"{URL}/{zone['id']}", headers=auth(demo("sg.bejaia")), json={"niveau": "eleve"}).status_code == 403
    maj = client.patch(f"{URL}/{zone['id']}", headers=auth(sg), json={"niveau": "eleve", "latitude": None, "longitude": None, "rayon_m": None})
    assert maj.status_code == 200 and maj.json()["niveau"] == "eleve" and maj.json()["rayon_m"] is None
    assert client.post(f"{URL}/{zone['id']}/retirer", headers=auth(sg), json={}).status_code == 400  # motif exigé
    retiree = client.post(f"{URL}/{zone['id']}/retirer", headers=auth(sg), json={"motif": "Travaux de recalibrage de l'oued terminés."})
    assert retiree.status_code == 200 and retiree.json()["actif"] is False
    assert zone["id"] not in [z["id"] for z in client.get(URL, headers=auth(demo("citoyen.elkseur"))).json()]
    assert client.get(f"{URL}/{zone['id']}", headers=auth(demo("citoyen.elkseur"))).status_code == 404
    assert zone["id"] in [z["id"] for z in client.get(URL, headers=auth(sg), params={"retirees": True}).json()]
    assert client.patch(f"{URL}/{zone['id']}", headers=auth(sg), json={"niveau": "faible"}).status_code == 409
    # Une zone du référentiel peut être retirée par le SG de sa commune (avec motif).
    ref = next(z for z in client.get(URL, headers=auth(sg)).json() if z["territoire"] == "El Kseur")
    assert ref["peut_gerer"] is True
    assert client.post(f"{URL}/{ref['id']}/retirer", headers=auth(sg), json={"motif": "Zone déplacée après étude."}).status_code == 200


def test_zone_input_is_checked(client, demo):
    sg = demo("sg.elkseur")
    cas = [
        {"type_code": "C99"},  # type inconnu
        {"niveau": "extreme"},
        {"libelle": "Oued"},  # trop court
        {"description": "Court"},
        {"latitude": 36.0, "longitude": 3.0},  # à plus de 20 km d'El Kseur
        {"latitude": 36.68, "longitude": None},  # emprise incomplète
        {"rayon_m": 50},
        {"rayon_m": 50_000},
        {"sources": []},
        {"sources": [{"titre": "Article", "url": "ftp://exemple.dz"}]},
        {"sources": [{"titre": "x", "url": ""}]},
        {"communes": ["<script>alert(1)</script>"]},
        {"communes": [f"Commune {chr(65 + i)}" for i in range(11)]},
    ]
    for extra in cas:
        res = _zone(client, sg, **extra)
        assert res.status_code == 422, (extra, res.text)
    loin = _zone(client, sg, latitude=36.0, longitude=3.0)
    assert "km" in loin.json()["detail"]
    assert _zone(client, sg).status_code == 201
    assert _zone(client, sg).status_code == 409  # même libellé, même type, même commune
    assert _zone(client, sg, type_code="C4", libelle="Oued Soummam — quartier bas").status_code == 201  # autre type
    # Toute la commune : ni centre ni rayon ; communes en double fusionnées.
    entiere = _zone(client, sg, libelle="Commune entière", latitude=None, longitude=None, rayon_m=None, communes=["El Kseur", "el kseur"])
    assert entiere.status_code == 201 and entiere.json()["rayon_m"] is None and entiere.json()["communes"] == ["El Kseur"]
