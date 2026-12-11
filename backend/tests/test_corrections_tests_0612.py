"""Corrections demandées après les tests de l'utilisateur du 06/12 (choix de l'application, aucun texte) :

1. D30 : la Protection civile DEMANDE l'interdiction (zone surveillée) et sa levée ; le module 2 ferme l'accès (la
   zone devient interdite à ce moment), peut interdire de lui-même, et lève ;
2. D30 : les citoyens des communes concernées sont prévenus à l'interdiction et à la levée ;
3. D29 : un agent n'a qu'une mission ouverte à la fois (zones et interventions) ;
4. D27 : voir test_commission_pv.py (tous les modules présents pour clore le PV, reconvocation) ;
5. désignations : le SG du territoire est prévenu (désignation, remplacement, retrait d'un directeur)."""

from sqlalchemy import select

from app.core import database
from app.modules.risques.models import ChargeInterdiction
from tests.conftest import auth
from tests.oc10 import Scene

URL = "/api/zones-risque"
PC, M2 = "resp.m1.elkseur", "resp.m2.elkseur"
BERCHICHE = "Cité des Martyrs (Berchiche)"


def _zone(client, demo, libelle=BERCHICHE) -> int:
    zones = client.get(URL, headers=auth(demo("wali"))).json()
    return next(z["id"] for z in zones if z["libelle"] == libelle and z["territoire"] == "El Kseur")


def _lu(client, demo, zid, compte=PC) -> dict:
    return client.get(f"{URL}/{zid}/surveillance", headers=auth(demo(compte))).json()


def _changer(client, demo, zid, etat, compte, motif_code="autre", **extra):
    return client.post(f"{URL}/{zid}/surveillance", headers=auth(demo(compte)), json={
        "etat": etat, "motif_code": motif_code, "precision": "Crue annoncée pour la nuit.",
        "etat_actuel": _lu(client, demo, zid)["etat"], **extra})


def _notifs(client, token, evenement) -> list[dict]:
    return [n for n in client.get("/api/notifications", headers=auth(token)).json() if n["evenement"] == evenement]


def test_civil_protection_asks_module_2_closes_and_citizens_are_told(client, demo):
    zid = _zone(client, demo)
    # La Protection civile ne pose plus « interdite » elle-même, ni depuis l'état normal.
    assert _changer(client, demo, zid, "interdite", PC).status_code == 422
    demande = {"motif_code": "danger_immediat", "precision": "", "etat_actuel": "normale"}
    res = client.post(f"{URL}/{zid}/demande-interdiction", headers=auth(demo(PC)), json=demande)
    assert res.status_code == 422 and "surveillance" in res.json()["detail"]
    assert _changer(client, demo, zid, "surveillee", PC).status_code == 200
    # Un agent ou le module 2 ne demandent pas ; la Protection civile, oui : la zone reste surveillée.
    demande["etat_actuel"] = "surveillee"
    assert client.post(f"{URL}/{zid}/demande-interdiction", headers=auth(demo(M2)), json=demande).status_code == 403
    res = client.post(f"{URL}/{zid}/demande-interdiction", headers=auth(demo(PC)), json=demande)
    assert res.status_code == 200, res.text
    assert (res.json()["etat"], res.json()["interdiction_demandee"]) == ("surveillee", True)
    assert _notifs(client, demo("citoyen.elkseur"), "ZONE_INTERDITE_CITOYENS") == []
    (n,) = _notifs(client, demo(M2), "INTERDICTION_A_FAIRE_RESPECTER")
    assert "demande l'interdiction" in n["message"]
    # Le module 2 ferme l'accès avec ses mesures : la zone devient interdite, les citoyens d'El Kseur sont prévenus,
    # pas ceux de Béjaïa.
    res = client.post(f"{URL}/interdictions/{n['objet_id']}/prise", headers=auth(demo(M2)),
                      json={"mesures": ["barrages_acces"], "precision": ""})
    assert res.status_code == 200, res.text
    assert _lu(client, demo, zid)["etat"] == "interdite"
    (c,) = _notifs(client, demo("citoyen.elkseur"), "ZONE_INTERDITE_CITOYENS")
    assert "Accès interdit" in c["message"] and BERCHICHE in c["message"]
    assert _notifs(client, demo("citoyen.bejaia"), "ZONE_INTERDITE_CITOYENS") == []
    # La Protection civile ne lève pas : elle demande la levée ; le module 2 en est prévenu, puis lève.
    assert _changer(client, demo, zid, "surveillee", PC, motif_code="danger_reduit").status_code == 403
    res = client.post(f"{URL}/{zid}/demande-levee", headers=auth(demo(PC)),
                      json={"motif_code": "danger_reduit", "precision": ""})
    assert res.status_code == 200 and res.json()["levee_demandee"] is True, res.text
    assert len(_notifs(client, demo(M2), "LEVEE_INTERDICTION_DEMANDEE")) == 1
    assert _changer(client, demo, zid, "surveillee", M2, motif_code="danger_reduit").status_code == 200
    rouvert = _notifs(client, demo("citoyen.elkseur"), "ZONE_INTERDITE_CITOYENS")
    assert len(rouvert) == 2 and any("Accès rouvert" in x["message"] for x in rouvert)
    with database.new_session() as db:
        assert {c.etat for c in db.scalars(select(ChargeInterdiction).where(ChargeInterdiction.zone_id == zid))} == {"levee"}


def test_module_2_can_close_access_on_its_own_with_measures(client, demo):
    zid = _zone(client, demo)
    assert _changer(client, demo, zid, "interdite", M2).status_code == 422  # sans mesures
    res = _changer(client, demo, zid, "interdite", M2, mesures=["patrouilles"])
    assert res.status_code == 200, res.text
    charges = client.get(f"{URL}/interdictions", headers=auth(demo(M2))).json()
    assert [(c["etat"], c["mesures"]) for c in charges] == [("prise", ["patrouilles"])]
    assert len(_notifs(client, demo("citoyen.elkseur"), "ZONE_INTERDITE_CITOYENS")) == 1
    # Le module 2 ne passe pas une zone de normale à surveillée : c'est la Protection civile.
    assert _changer(client, demo, zid, "normale", M2, motif_code="danger_ecarte").status_code == 200
    assert _changer(client, demo, zid, "surveillee", M2).status_code == 403


def test_an_agent_has_one_open_mission_at_a_time(client, demo):
    zones = client.get(URL, headers=auth(demo("wali"))).json()
    z1 = _zone(client, demo)
    z2 = next(z["id"] for z in zones if z["territoire"] == "El Kseur" and z["id"] != z1)
    for zid in (z1, z2):
        assert _changer(client, demo, zid, "surveillee", PC).status_code == 200
    agent = client.get("/api/auth/me", headers=auth(demo("agent.m1.elkseur"))).json()["id"]
    envoi = {"code": "surveiller", "agents": [agent], "consigne": ""}
    assert client.post(f"{URL}/{z1}/missions", headers=auth(demo(PC)), json=envoi).status_code == 201
    # Occupé partout : affiché sur l'autre zone et refusé par le serveur.
    agents = client.get(f"{URL}/{z2}/missions/agents", headers=auth(demo(PC))).json()
    assert next(a for a in agents if a["id"] == agent)["en_mission"] is True
    res = client.post(f"{URL}/{z2}/missions", headers=auth(demo(PC)), json=envoi)
    assert res.status_code == 409 and "une mission à la fois" in res.json()["detail"]
    # Et pour les interventions : compté comme tâche en cours dans la liste des agents du PCO.
    liste = client.get("/api/interventions/agents", headers=auth(demo(PC)))
    if liste.status_code == 200:
        assert next(a for a in liste.json() if a["id"] == agent)["taches_en_cours"] == 1


def test_the_sg_is_told_of_each_director_designation_and_it_cannot_be_replaced_or_removed(client, admin_token):
    s = Scene(client, admin_token)
    s.creer("sgw", "SG de la wilaya", "secretaire_general", "Béjaïa", "wilaya")
    s.creer("wali", "Wali de Béjaïa", "wali", "Béjaïa", "wilaya")
    s.creer("karim", "Karim Haddad", territoire="Béjaïa", type_="wilaya")
    s.creer("amine", "Amine Bouzid", territoire="Béjaïa", type_="wilaya")
    d = s.designer_ok("wali", "karim", "directeur_module", module=3)
    (n,) = s.notifs("sgw", "DESIGNATION")
    assert "Karim Haddad" in n["message"] and n["message"].startswith("Désignation")
    # Demande du 09/12 : le wali ne remplace ni ne retire un directeur qu'il a désigné ; rien n'est donc annoncé au SG.
    assert s.designer("wali", "amine", "directeur_module", module=3).status_code == 409
    res = client.post(f"/api/designations/{d['id']}/retirer", headers=s.h("wali"), json={"motif": "Mutation du titulaire."})
    assert res.status_code == 409, res.text
    assert [x["message"][:13] for x in s.notifs("sgw", "DESIGNATION")] == [n["message"][:13]]
    # Le SG ne désigne toujours pas.
    assert s.designer("sgw", "karim", "directeur_module", module=4).status_code == 403
