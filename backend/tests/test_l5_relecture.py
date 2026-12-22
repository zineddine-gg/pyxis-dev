"""Relecture du lot L5 (12/12) : une correction, un test.

1. Les 4 mesures de relèvement sont celles des textes (décret 19-59, art. 18 ; loi 24-04, art. 80).
2. Le module 3 (santé), absent de la table du relèvement, suit le soutien psychologique s'il a été engagé sur le plan ;
   jamais engagé, il n'a pas de ligne (une ligne que personne ne peut remplir n'est pas comptée).
3. Un module « en attente » (L1) ne déclare pas une mesure « en cours » ou « faite ».
4. Page citoyenne : un cercle de la wilaya posé dans une commune sans couvrir son centre y apparaît (même règle que
   `SurveillanceZoneService.communes_de_la_zone`).
"""

from sqlalchemy import select

from app.modules.releve.referentiel import MESURES
from app.modules.risques.models import ZoneRisque
from app.modules.risques.surveillance import SurveillanceZoneService
from app.modules.territoires.models import Territoire
from tests.conftest import EVAC_DECL, auth


def _feu(client, demo) -> int:
    res = client.post("/api/plans", headers=auth(demo("apc.elkseur")),
                      json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Feux de forêt sur Djebel Arbalou."})
    assert res.status_code in (200, 201), res.text
    return res.json()["id"]


def _releve(client, demo, pid: int) -> None:
    res = client.post(f"/api/plans/{pid}/phase", headers=auth(demo("apc.elkseur")), json={"phase": "rehabilitation"})
    assert res.status_code == 200, res.text


def _engager(client, token, pid: int, numero: int):
    return client.post(f"/api/plans/{pid}/modules/{numero}/engager", headers=auth(token), json={"motif_code": "besoin_pc"})


def test_les_quatre_mesures_sont_celles_des_textes():
    assert list(MESURES) == ["services_essentiels", "vie_normale", "reprise_economique", "soutien_psy_sante"]
    libelles = " ".join(m["libelle"].casefold() for m in MESURES.values())
    for mot in ("services essentiels", "vie normale", "activités économiques", "soutien psychologique"):
        assert mot in libelles
    assert MESURES["soutien_psy_sante"]["modules"] == (3,)
    # Chaque mesure a au moins un module, et seulement des numéros des 13 modules.
    assert all(m["modules"] and set(m["modules"]) <= set(range(1, 14)) for m in MESURES.values())


def test_module3_engage_suit_le_soutien_psychologique(client, demo, db):
    pid = _feu(client, demo)
    pcf3 = demo("pcf.m3.elkseur")
    url = f"/api/plans/{pid}/releve"
    # Engagé pendant l'urgence (C4 : le module 3 est dans l'urgence, pas dans le relèvement).
    assert _engager(client, pcf3, pid, 3).status_code == 200
    _releve(client, demo, pid)
    lu = client.get(url, headers=auth(pcf3))
    assert lu.status_code == 200, lu.text
    sante = next(m for m in lu.json()["mesures"] if m["code"] == "soutien_psy_sante")
    ligne = sante["modules"][0]
    assert (ligne["numero"], ligne["mobilise"], ligne["peut_modifier"], ligne["peut_avancer"]) == (3, False, True, True)
    res = client.put(f"{url}/soutien_psy_sante", headers=auth(pcf3), json={"etat": "fait", "commentaire": "Cellule d'écoute."})
    assert res.status_code == 200, res.text
    sante = next(m for m in res.json()["mesures"] if m["code"] == "soutien_psy_sante")
    assert (sante["faits"], sante["total"]) == (1, 1)
    # Le module 3 d'une autre commune ne touche pas à ce plan.
    assert client.put(f"{url}/soutien_psy_sante", headers=auth(demo("pcf.m3.bejaia")), json={"etat": "fait"}).status_code in (403, 404)


def test_module3_jamais_engage_n_a_pas_de_ligne(client, demo, db):
    pid = _feu(client, demo)
    _releve(client, demo, pid)
    pcf3 = demo("pcf.m3.elkseur")
    lu = client.get(f"/api/plans/{pid}/releve", headers=auth(demo("apc.elkseur"))).json()
    # Suite 13, tâche 104 : la mesure des textes reste montrée, « non attribuée », sans ligne de module.
    sante = next(m for m in lu["mesures"] if m["code"] == "soutien_psy_sante")
    assert sante["attribuee"] is False and sante["modules"] == [] and sante["total"] == 0
    # Le total ne compte que des lignes que quelqu'un peut remplir.
    assert all(s["mobilise"] or s["peut_avancer"] for m in lu["mesures"] for s in m["modules"])
    res = client.put(f"/api/plans/{pid}/releve/soutien_psy_sante", headers=auth(pcf3), json={"etat": "en_cours"})
    assert res.status_code == 409


def test_module_en_attente_ne_declare_pas_fait(client, demo, db):
    pid = _feu(client, demo)
    _releve(client, demo, pid)
    pcf7 = demo("pcf.m7.elkseur")
    url = f"/api/plans/{pid}/releve/vie_normale"
    etats = {m["numero"]: m["etat"] for m in client.get(f"/api/plans/{pid}", headers=auth(demo("apc.elkseur"))).json()["modules"]
             if "etat" in m}
    assert etats.get(7) == "attente"
    for etat in ("en_cours", "fait"):
        res = client.put(url, headers=auth(pcf7), json={"etat": etat})
        assert res.status_code == 409 and "engag" in res.json()["detail"]
    # « Non commencée » avec une précision reste possible ; puis, une fois engagé, le module avance.
    assert client.put(url, headers=auth(pcf7), json={"etat": "non_commence", "commentaire": "Recensement des familles."}).status_code == 200
    assert _engager(client, pcf7, pid, 7).status_code == 200
    assert client.put(url, headers=auth(pcf7), json={"etat": "fait"}).status_code == 200


def test_cercle_de_wilaya_proche_du_centre_sur_la_page_citoyen(client, demo, db):
    elkseur = db.scalar(select(Territoire).where(Territoire.nom == "El Kseur", Territoire.type == "commune"))
    assert elkseur.latitude is not None
    # Cercle de 1 km dont le centre est à environ 1,5 km du centre d'El Kseur : ne couvre pas son centre.
    zone = ZoneRisque(territoire_id=elkseur.parent_id, type_code="C4", libelle="Petit cercle de test près d'El Kseur",
                      niveau="moyen", latitude=elkseur.latitude + 0.0135, longitude=elkseur.longitude, rayon_m=1000)
    db.add(zone)
    db.commit()
    attendues = SurveillanceZoneService(db).communes_de_la_zone(zone)
    assert elkseur.id in attendues
    zones = client.get(f"/api/public/risques-commune/{elkseur.id}").json()["zones"]
    assert any(z["id"] == zone.id and z["portee"] == "cercle" for z in zones)
    # Même règle partout : chaque commune de la wilaya voit le cercle si et seulement si elle est « concernée ».
    communes = db.scalars(select(Territoire).where(Territoire.parent_id == elkseur.parent_id, Territoire.type == "commune",
                                                   Territoire.actif.is_(True))).all()
    for commune in communes:
        vue = zone.id in {z["id"] for z in client.get(f"/api/public/risques-commune/{commune.id}").json()["zones"]}
        assert vue == (commune.id in attendues), commune.nom
