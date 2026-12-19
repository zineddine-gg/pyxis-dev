"""L6 (EQ02-455) : programme annuel des exercices (décret 19-59, art. 47), cellule de veille de la wilaya (art. 21) et
sites d'hébergement provisoire du module 7 (art. 16 ; loi 24-04, art. 68 ; partie soumise à un OC).

Jeu de démonstration (El Kseur, Béjaïa) ; date du jour fixée au 29/11/2026 (fixture `jour`)."""

from datetime import UTC, date, datetime, timedelta

import pytest

from app.core import database
from app.core.access.permissions import PERMISSIONS, ROLE_PERMISSIONS, Perm, RoleCode
from app.modules.exercices.models import ExerciceProgramme
from app.modules.exercices.service import ExerciceService
from tests.conftest import auth, territoire_id
from tests.exercice_circuit import plan_par_le_circuit
from tests.levee import remettre_comptes_rendus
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

    # Correction du 11/12 (art. 47) : avis de la Protection civile, puis arrêt par l'autorité, avant le lancement.
    assert client.post(f"{EX}/{ex['id']}/avis", headers=auth(demo("pcf.elkseur")), json={"avis": "favorable"}).status_code == 200
    assert client.post(f"{EX}/{ex['id']}/arreter", headers=auth(apc)).status_code == 200

    # Lot 1 (18/12) : le pilote (SG par défaut) lance à partir de la date prévue seulement, SANS plan ; le plan
    # d'exercice vient du vrai circuit, à partir du signalement de départ.
    sg = demo("sg.elkseur")
    assert client.post(f"{EX}/{ex['id']}/lancer", headers=auth(sg), json={}).status_code == 422
    jour(date(2026, 12, 1))
    assert client.post(f"{EX}/{ex['id']}/lancer", headers=auth(demo("wali")), json={}).status_code == 403
    assert client.post(f"{EX}/{ex['id']}/lancer", headers=auth(apc), json={}).status_code == 403
    res = client.post(f"{EX}/{ex['id']}/lancer", headers=auth(sg), json={})
    assert res.status_code == 200, res.text
    lance = res.json()
    assert lance["statut"] == "lance" and lance["plan_id"] is None and lance["en_cours"]
    pid, _, _ = plan_par_le_circuit(client, demo, ex["id"], "C2")
    lance = client.get(f"{EX}/{ex['id']}", headers=auth(apc)).json()
    assert lance["plan_id"] == pid and lance["plan_actif"]
    plan = client.get(f"/api/plans/{lance['plan_id']}", headers=auth(apc)).json()
    assert plan["exercice"] is True and plan["type"]["code"] == "C2"
    assert client.post(f"{EX}/{ex['id']}/lancer", headers=auth(sg), json={}).status_code == 409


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
    # Lot 1 : le pilote d'un exercice de wilaya est le SG de la wilaya.
    assert client.post(f"{EX}/{ex['id']}/lancer", headers=auth(demo("sg.wilaya")), json={}).status_code == 409


def test_avis_de_la_protection_civile_puis_arret_et_rapport_de_l_exercice(client, demo, jour):
    """Correction du 11/12 : art. 47 (« en concertation avec les services de la protection civile ») et art. 48 (rapport
    détaillé à l'issue de chaque simulation)."""
    apc, pcf_pc, sg = demo("apc.elkseur"), demo("pcf.elkseur"), demo("sg.elkseur")
    res = client.post(EX, headers=auth(apc), json={"date_prevue": "2026-12-01", "type_code": "C2"})
    assert res.status_code == 201, res.text
    ex = res.json()
    assert ex["avis_pc"] is None and ex["arrete_le"] is None and ex["rapport_id"] is None
    url = f"{EX}/{ex['id']}"

    # Le PCF de la Protection civile du territoire est sollicité et lit le programme de son territoire.
    assert _notifs(client, pcf_pc, "EXERCICE_AVIS_DEMANDE")
    assert [e["id"] for e in client.get(EX, headers=auth(pcf_pc)).json()] == [ex["id"]]
    assert client.get(url, headers=auth(pcf_pc)).status_code == 200
    # Les autres directeurs de module ne lisent pas le programme ; le PCO de la Protection civile non plus.
    assert client.get(EX, headers=auth(demo("pcf.m7.elkseur"))).status_code == 403
    assert client.get(EX, headers=auth(demo("resp.m1.elkseur"))).status_code == 403

    # Seul le PCF du module 1 du territoire de l'exercice donne l'avis.
    favorable = {"avis": "favorable"}
    assert client.post(f"{url}/avis", headers=auth(apc), json=favorable).status_code == 403
    assert client.post(f"{url}/avis", headers=auth(demo("pcf.m7.elkseur")), json=favorable).status_code == 403
    assert client.post(f"{url}/avis", headers=auth(demo("directeur.m1")), json=favorable).status_code == 404
    assert client.post(f"{url}/avis", headers=auth(demo("pcf.bejaia")), json=favorable).status_code == 404
    assert client.post(f"{url}/avis", headers=auth(pcf_pc), json={"avis": "defavorable"}).status_code == 422
    # Des réserves exigent une précision.
    assert client.post(f"{url}/avis", headers=auth(pcf_pc), json={"avis": "reserves"}).status_code == 422
    assert client.post(f"{url}/avis", headers=auth(pcf_pc), json={"avis": "reserves", "precision": "ok"}).status_code == 422

    # Ni arrêt sans avis, ni lancement sans arrêt (même le jour venu).
    assert client.post(f"{url}/arreter", headers=auth(apc)).status_code == 409
    jour(date(2026, 12, 1))
    assert client.post(f"{url}/lancer", headers=auth(sg), json={}).status_code == 409

    res = client.post(f"{url}/avis", headers=auth(pcf_pc),
                      json={"avis": "reserves", "precision": "Prévoir la sécurité du site de l'exercice"})
    assert res.status_code == 200, res.text
    assert res.json()["avis_pc"] == "reserves" and res.json()["avis_par"] and res.json()["avis_le"]
    assert res.json()["avis_libelle"] == "Avis favorable avec réserves"
    assert _notifs(client, apc, "EXERCICE_AVIS_DONNE")
    # L'avis peut changer tant que l'exercice n'est pas arrêté.
    res = client.post(f"{url}/avis", headers=auth(pcf_pc), json=favorable)
    assert res.status_code == 200 and res.json()["avis_pc"] == "favorable" and res.json()["avis_precision"] == ""

    # Arrêt : l'autorité du territoire seulement, une fois ; l'avis ne change plus ensuite.
    assert client.post(f"{url}/arreter", headers=auth(sg)).status_code == 403
    assert client.post(f"{url}/arreter", headers=auth(demo("apc.bejaia"))).status_code == 404
    res = client.post(f"{url}/arreter", headers=auth(apc))
    assert res.status_code == 200, res.text
    assert res.json()["arrete_le"] and res.json()["arrete_par"]
    assert client.post(f"{url}/arreter", headers=auth(apc)).status_code == 409
    assert client.post(f"{url}/avis", headers=auth(pcf_pc), json=favorable).status_code == 409
    assert _notifs(client, sg, "EXERCICE_ARRETE") and _notifs(client, pcf_pc, "EXERCICE_ARRETE")

    res = client.post(f"{url}/lancer", headers=auth(sg), json={})
    assert res.status_code == 200, res.text
    assert res.json()["rapport_id"] is None
    plan_id, _, _ = plan_par_le_circuit(client, demo, ex["id"], "C2")
    assert client.post(f"{url}/avis", headers=auth(pcf_pc), json=favorable).status_code == 409

    # Art. 48 : à la levée du plan d'exercice, le rapport de levée est établi et relié à l'exercice programmé.
    remettre_comptes_rendus(plan_id)
    res = client.post(f"/api/plans/{plan_id}/phase", headers=auth(apc), json={"phase": "rehabilitation"})
    assert res.status_code == 200, res.text
    remettre_comptes_rendus(plan_id)
    res = client.post(f"/api/plans/{plan_id}/lever", headers=auth(apc), json={"motif": "Fin de la simulation."})
    assert res.status_code == 200, res.text
    lu = client.get(url, headers=auth(apc)).json()
    assert lu["rapport_id"] and lu["rapport_reference"].startswith("RAP-") and lu["plan_actif"] is False
    rapport = client.get(f"/api/rapports/{lu['rapport_id']}", headers=auth(apc))
    assert rapport.status_code == 200, rapport.text
    contenu = rapport.json()["contenu"]
    assert contenu["exercice"] is True
    assert contenu["exercice_programme"]["id"] == ex["id"]
    assert contenu["exercice_programme"]["date_prevue"] == "2026-12-01"
    assert contenu["exercice_programme"]["avis_pc"] == "Avis favorable"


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
    zones = [z["id"] for z in choix["zones"] if z["territoire_id"] == elkseur][:1]
    res = client.post(BV, headers=s.h("veille"), json={**corps, "zone_ids": zones})
    assert res.status_code == 201, res.text
    b = res.json()
    assert b["etat"] == "en_cours" and b["niveau_libelle"] == "Danger" and b["reference"].startswith("BV-")
    # Le bulletin ne change pas l'état des zones citées : la Protection civile décide de leur surveillance.
    assert all(z["etat_surveillance"] == "normale" for z in b["zones"])

    assert b["zones_surveillance"] == []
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


def test_bulletin_de_veille_met_des_zones_citees_sous_surveillance(client, demo, admin_token):
    """Correction du 11/12 : le bulletin peut mettre sous surveillance des zones citées à l'état normal ; une zone déjà
    surveillée garde son état ; seule une zone citée peut l'être ; la levée du bulletin ne lève pas la surveillance."""
    s = Scene(client, admin_token)
    s.creer("veille", "Cellule de veille de Béjaïa", "veille", "Béjaïa", "wilaya")
    elkseur = territoire_id(client, admin_token, "El Kseur")
    choix = client.get("/api/veille/choix", headers=s.h("veille")).json()
    zones = [z for z in choix["zones"] if z["territoire_id"] == elkseur and z["type_code"] == "C2"][:2]
    if len(zones) < 2:
        zones = [z for z in choix["zones"] if z["territoire_id"] == elkseur][:2]
    assert len(zones) == 2 and all(z["etat_surveillance"] == "normale" for z in zones)
    z1, z2 = zones[0]["id"], zones[1]["id"]
    corps = {"type_code": zones[0]["type_code"], "niveau": "vigilance", "source": "meteo", "commune_ids": [elkseur],
             "duree_heures": 24, "zone_ids": [z1, z2]}

    # Seule une zone citée peut être mise sous surveillance.
    autre = next(z["id"] for z in choix["zones"] if z["id"] not in (z1, z2))
    assert client.post(BV, headers=s.h("veille"), json={**corps, "zones_surveillance": [autre]}).status_code == 422

    res = client.post(BV, headers=s.h("veille"), json={**corps, "zones_surveillance": [z1]})
    assert res.status_code == 201, res.text
    b = res.json()
    assert b["zones_surveillance"] == [z1]
    etats = {z["id"]: z["etat_surveillance"] for z in b["zones"]}
    assert etats == {z1: "surveillee", z2: "normale"}
    # La Protection civile est prévenue du changement d'état, décidé par la cellule de veille.
    changements = _notifs(client, demo("resp.m1.elkseur"), "ZONE_ETAT_CHANGE")
    assert any("cellule de veille" in n["message"] for n in changements), changements
    bulletin = _notifs(client, demo("apc.elkseur"), "BULLETIN_VEILLE")
    assert any("Mise sous surveillance" in n["message"] for n in bulletin)

    # Une zone déjà surveillée garde son état : le second bulletin ne la compte pas.
    res = client.post(BV, headers=s.h("veille"), json={**corps, "zones_surveillance": [z1]})
    assert res.status_code == 201 and res.json()["zones_surveillance"] == []

    # La levée du bulletin ne lève pas la surveillance : la Protection civile garde la main.
    assert client.post(f"{BV}/{b['id']}/lever", headers=s.h("veille"), json={"motif": "fin_menace"}).status_code == 200
    lu = client.get(f"{BV}/{b['id']}", headers=s.h("veille")).json()
    assert {z["id"]: z["etat_surveillance"] for z in lu["zones"]}[z1] == "surveillee"


# ---------------------------------------------------------------------- relecture des corrections L6


def test_relecture_bulletin_limite_aux_zones_des_communes_citees(client, demo, admin_token):
    """Un bulletin limité à une commune ne cite ni ne met sous surveillance la zone d'une autre commune (ses autorités ne
    le recevraient pas et ne pourraient pas le lire)."""
    s = Scene(client, admin_token)
    s.creer("veille", "Cellule de veille de Béjaïa", "veille", "Béjaïa", "wilaya")
    elkseur = territoire_id(client, admin_token, "El Kseur")
    choix = client.get("/api/veille/choix", headers=s.h("veille")).json()
    wilaya = choix["wilaya"]["id"]
    ailleurs = next(z for z in choix["zones"] if z["territoire_id"] not in (elkseur, wilaya)
                    and z["etat_surveillance"] == "normale")
    corps = {"type_code": ailleurs["type_code"], "niveau": "vigilance", "source": "meteo", "commune_ids": [elkseur],
             "duree_heures": 24, "zone_ids": [ailleurs["id"]]}
    res = client.post(BV, headers=s.h("veille"), json={**corps, "zones_surveillance": [ailleurs["id"]]})
    assert res.status_code == 422 and "hors des communes" in res.text, res.text
    assert client.post(BV, headers=s.h("veille"), json=corps).status_code == 422
    # Rien n'a changé : la zone reste à l'état normal.
    choix = client.get("/api/veille/choix", headers=s.h("veille")).json()
    assert next(z for z in choix["zones"] if z["id"] == ailleurs["id"])["etat_surveillance"] == "normale"
    # Sa commune citée (ou toute la wilaya) : accepté.
    res = client.post(BV, headers=s.h("veille"), json={**corps, "commune_ids": [elkseur, ailleurs["territoire_id"]]})
    assert res.status_code == 201, res.text
    res = client.post(BV, headers=s.h("veille"), json={**corps, "commune_ids": []})
    assert res.status_code == 201, res.text


def test_relecture_bulletin_a_venir_ne_met_pas_sous_surveillance(client, demo, admin_token):
    """La mise sous surveillance se fait quand le bulletin commence : refusée pour un bulletin « à venir »."""
    s = Scene(client, admin_token)
    s.creer("veille", "Cellule de veille de Béjaïa", "veille", "Béjaïa", "wilaya")
    elkseur = territoire_id(client, admin_token, "El Kseur")
    choix = client.get("/api/veille/choix", headers=s.h("veille")).json()
    zone = next(z for z in choix["zones"] if z["territoire_id"] == elkseur and z["etat_surveillance"] == "normale")
    debut = (datetime.now(UTC) + timedelta(hours=60)).isoformat()
    corps = {"type_code": zone["type_code"], "niveau": "vigilance", "source": "meteo", "commune_ids": [elkseur],
             "duree_heures": 24, "zone_ids": [zone["id"]], "debut": debut}
    res = client.post(BV, headers=s.h("veille"), json={**corps, "zones_surveillance": [zone["id"]]})
    assert res.status_code == 422 and "bulletin à venir" in res.text, res.text
    # Sans mise sous surveillance, le bulletin à venir est émis ; la zone garde son état.
    res = client.post(BV, headers=s.h("veille"), json=corps)
    assert res.status_code == 201, res.text
    b = res.json()
    assert b["etat"] == "a_venir" and b["zones_surveillance"] == []
    assert {z["id"]: z["etat_surveillance"] for z in b["zones"]}[zone["id"]] == "normale"


def _ancien_exercice(client, admin_token, apc_token: str, jour_prevu: date) -> int:
    """Exercice « prévu » inséré comme avant la correction : ni avis, ni arrêt, aucune demande d'avis envoyée."""
    elkseur = territoire_id(client, admin_token, "El Kseur")
    moi = client.get("/api/auth/me", headers=auth(apc_token)).json()
    with database.new_session() as session:
        ex = ExerciceProgramme(territoire_id=elkseur, annee=jour_prevu.year, date_prevue=jour_prevu, type_code="C2",
                               statut="prevu", cree_par_id=moi["id"], cree_le=datetime.now(UTC))
        session.add(ex)
        session.commit()
        return ex.id


def test_relecture_avis_redemande_pour_un_ancien_exercice(client, demo, jour, admin_token):
    """Un exercice programmé avant la correction n'a jamais été soumis au PCF du module 1 : le rappel avant la date
    redemande l'avis, et l'autorité peut le redemander elle-même tant qu'il manque."""
    apc, pcf, sg = demo("apc.elkseur"), demo("pcf.elkseur"), demo("sg.elkseur")
    ex_id = _ancien_exercice(client, admin_token, apc, date(2026, 12, 3))
    assert not _notifs(client, pcf, "EXERCICE_AVIS_DEMANDE")

    # Le rappel automatique (7 jours avant) redemande l'avis au PCF du module 1, une fois.
    assert _rappeler() == 1 and _rappeler() == 0
    assert len(_notifs(client, pcf, "EXERCICE_AVIS_DEMANDE")) == 1

    # Route « redemander l'avis » : l'autorité du territoire seulement.
    url = f"{EX}/{ex_id}/avis/relancer"
    assert client.post(url, headers=auth(sg)).status_code == 403
    assert client.post(url, headers=auth(pcf)).status_code == 403
    assert client.post(url, headers=auth(demo("apc.bejaia"))).status_code == 404
    res = client.post(url, headers=auth(apc))
    assert res.status_code == 200, res.text
    demandes = _notifs(client, pcf, "EXERCICE_AVIS_DEMANDE")
    assert len(demandes) == 2 and "toujours attendu" in demandes[0]["message"]

    # Avis donné : plus de relance ; l'exercice s'arrête et se lance.
    assert client.post(f"{EX}/{ex_id}/avis", headers=auth(pcf), json={"avis": "favorable"}).status_code == 200
    assert client.post(url, headers=auth(apc)).status_code == 409
    assert client.post(f"{EX}/{ex_id}/arreter", headers=auth(apc)).status_code == 200
    assert client.post(url, headers=auth(apc)).status_code == 409
    jour(date(2026, 12, 3))
    assert client.post(f"{EX}/{ex_id}/lancer", headers=auth(sg), json={}).status_code == 200
    assert client.post(url, headers=auth(apc)).status_code == 409


def test_relecture_annulation_previent_la_protection_civile(client, demo):
    """Le PCF du module 1, sollicité pour l'avis et prévenu de l'arrêt, apprend aussi l'annulation."""
    apc, pcf = demo("apc.elkseur"), demo("pcf.elkseur")
    ex = client.post(EX, headers=auth(apc), json={"date_prevue": "2026-12-10", "type_code": "C2"}).json()
    assert client.post(f"{EX}/{ex['id']}/avis", headers=auth(pcf), json={"avis": "favorable"}).status_code == 200
    assert client.post(f"{EX}/{ex['id']}/arreter", headers=auth(apc)).status_code == 200
    assert client.post(f"{EX}/{ex['id']}/annuler", headers=auth(apc), json={"motif": "meteo"}).status_code == 200
    assert len(_notifs(client, pcf, "EXERCICE_ANNULE")) == 1
    assert len(_notifs(client, demo("sg.elkseur"), "EXERCICE_ANNULE")) == 1
    # Un exercice annulé ne se relance pas et l'avis n'est plus redemandé.
    assert client.post(f"{EX}/{ex['id']}/avis/relancer", headers=auth(apc)).status_code == 409


def test_relecture_droit_avis_ecrit_pour_le_seul_pcf_du_module_1(client, demo):
    """Le droit est porté par le rôle de directeur de module ; sa description dit qu'il ne sert qu'au PCF du module 1,
    et le serveur refuse les autres PCF."""
    assert Perm.EXERCICE_AVIS in ROLE_PERMISSIONS[RoleCode.DIRECTEUR_MODULE]
    assert "seul PCF du module 1" in PERMISSIONS[Perm.EXERCICE_AVIS]
    pcf_m7 = demo("pcf.m7.elkseur")
    assert client.get(EX, headers=auth(pcf_m7)).status_code == 403
