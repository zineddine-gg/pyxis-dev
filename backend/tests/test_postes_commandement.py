"""L4 (EQ02-453) : tente du PCO sur le terrain et poste fixe du PCF (décret 19-59, art. 31 et 38 ; le détail est un
choix de l'application).

Plan de feux de forêt (C4) à El Kseur : modules mobilisés en urgence 1 à 4 et 6 à 13 (le module 5 ne
l'est pas) ; la Protection civile est engagée dès le déclenchement, les autres modules sont en attente (L1).
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.core import database
from app.modules.auth.models import User
from app.modules.journal.models import Journal
from app.modules.plans.models import Plan
from app.modules.postes_commandement.models import PositionPoste, PresenceTente
from app.modules.postes_commandement.service import rejoindre_tente
from tests.conftest import auth, evac_decl
from tests.levee import remettre_comptes_rendus

# El Kseur (centre de la commune dans le jeu de démonstration : 36.6833, 4.85).
ICI = {"latitude": 36.684, "longitude": 4.851, "source": "carte"}
LA_BAS = {"latitude": 36.69, "longitude": 4.86, "source": "carte"}
GPS = {"latitude": 36.685, "longitude": 4.852, "source": "gps", "precision_m": 12}


def _plan(client, demo, apc="apc.elkseur", type_code="C4", exercice=False):
    res = client.post("/api/plans", headers=auth(demo(apc)),
                      json={**evac_decl(type_code), "type_code": type_code, "motif": "Feux de forêt sur Djebel Arbalou.", "exercice": exercice})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _installer(client, token, pid, position=ICI, emplacement="place_publique", precision=""):
    return client.post(f"/api/plans/{pid}/postes/tentes", headers=auth(token),
                       json={"position": position, "emplacement": emplacement, "precision": precision})


def _lire(client, token, pid):
    return client.get(f"/api/plans/{pid}/postes", headers=auth(token))


def _engager(client, demo, pid, numero):
    res = client.post(f"/api/plans/{pid}/modules/{numero}/engager", headers=auth(demo(f"pcf.m{numero}.elkseur")),
                      json={"motif_code": "besoin_pc"})
    assert res.status_code == 200, res.text


def _notifs(client, token, evenement):
    return [n for n in client.get("/api/notifications", headers=auth(token)).json() if n["evenement"] == evenement]


def _journal(pid, action):
    with database.new_session() as s:
        return list(s.scalars(select(Journal).where(
            Journal.objet_type == "plan", Journal.objet_id == pid, Journal.action == action).order_by(Journal.id)))


def _main_courante(client, token, pid):
    res = client.get(f"/api/plans/{pid}/main-courante", headers=auth(token), params={"categorie": "poste"})
    assert res.status_code == 200, res.text
    return [e["libelle"] for e in res.json()["entrees"]]


# ---------------------------------------------------------------------- tente du PCO


def test_la_protection_civile_installe_la_tente_et_tout_est_trace(client, demo):
    pid = _plan(client, demo)
    pco = demo("resp.m1.elkseur")
    res = _installer(client, pco, pid)
    assert res.status_code == 201, res.text
    tente = res.json()
    assert tente["nature"] == "tente" and tente["ouvert"] and tente["module_numero"] == 1
    assert tente["territoire_nom"] == "El Kseur" and tente["emplacement"] == "Place publique"
    assert (tente["latitude"], tente["longitude"], tente["source"]) == (36.684, 4.851, "carte")
    assert tente["precision_m"] is None
    # L'installateur est présent dans sa tente ; l'historique commence par l'installation.
    assert [p["module_numero"] for p in tente["presences"]] == [1]
    assert [h["motif_code"] for h in tente["historique"]] == ["installation"]
    assert tente["historique"][0]["auteur"] == "PCO du module 1 — El Kseur"
    # Une seule tente ouverte par territoire sur un plan.
    assert _installer(client, pco, pid).status_code == 409
    # Prévenus : le PCF de la Protection civile, l'autorité, les PCO des modules mobilisés.
    for qui in ("pcf.elkseur", "apc.elkseur", "resp.m2.elkseur"):
        assert len(_notifs(client, demo(qui), "TENTE_PCO_INSTALLEE")) == 1, qui
    assert _notifs(client, demo("resp.m5.elkseur"), "TENTE_PCO_INSTALLEE") == []
    # Journal (coordonnées gardées pour l'administrateur) et main courante (sans coordonnées).
    ligne = _journal(pid, "TENTE_PCO_INSTALLEE")[0]
    assert ligne.details["latitude"] == 36.684 and ligne.details["fonction"] == "PCO du module 1 — El Kseur"
    assert _main_courante(client, demo("apc.elkseur"), pid) == [
        "Tente du PCO installée par la Protection civile (El Kseur) : place publique."
    ]


def test_seule_la_protection_civile_du_territoire_installe(client, demo):
    pid = _plan(client, demo)
    # PCO et PCF d'un autre module, autorité : refusés (le directeur de la Protection civile, lui, dirige le PCO : voir
    # test_conformite_crise.py) ; PCO d'un module non mobilisé : il ne lit même pas le plan.
    for qui in ("resp.m2.elkseur", "pcf.m2.elkseur", "apc.elkseur", "resp.m5.elkseur"):
        assert _installer(client, demo(qui), pid).status_code == 403, qui
    # Hors du territoire : le plan n'existe pas pour lui.
    assert _installer(client, demo("resp.m1.bejaia"), pid).status_code == 404
    pco = demo("resp.m1.elkseur")
    # Emplacement inconnu (schéma) ; « autre » sans précision ; position hors d'Algérie ou trop loin de la commune.
    assert _installer(client, pco, pid, emplacement="parking").status_code == 422
    assert _installer(client, pco, pid, emplacement="autre").status_code == 400
    assert _installer(client, pco, pid, position={**ICI, "latitude": 48.85, "longitude": 2.35}).status_code == 422
    assert _installer(client, pco, pid, position={**ICI, "latitude": 36.75, "longitude": 5.6}).status_code == 422
    assert _installer(client, pco, pid, emplacement="autre", precision="Devant la mosquée du centre").status_code == 201


def test_gps_seulement_avec_l_accord_du_responsable(client, demo):
    pid = _plan(client, demo)
    pco = demo("resp.m1.elkseur")
    accord = "/api/postes-commandement/accord-position"
    assert client.get(accord, headers=auth(pco)).json() == {"accord": False, "donne_le": None}
    # Sans accord : la position GPS est refusée (le point choisi sur la carte reste possible).
    assert _installer(client, pco, pid, position=GPS).status_code == 409
    res = client.put(accord, headers=auth(pco), json={"accord": True})
    assert res.status_code == 200 and res.json()["accord"] is True
    # GPS trop imprécis ou sans précision : refusé.
    assert _installer(client, pco, pid, position={**GPS, "precision_m": 5000}).status_code == 422
    assert _installer(client, pco, pid, position={**GPS, "precision_m": None}).status_code == 422
    res = _installer(client, pco, pid, position=GPS)
    assert res.status_code == 201, res.text
    assert res.json()["source"] == "gps" and res.json()["precision_m"] == 12
    # Accord retiré : un nouveau GPS est refusé ; l'accord et son retrait sont journalisés.
    assert client.put(accord, headers=auth(pco), json={"accord": False}).json()["accord"] is False
    tid = res.json()["id"]
    dep = client.post(f"/api/postes-commandement/{tid}/deplacer", headers=auth(pco),
                      json={"position": GPS, "motif": "securite"})
    assert dep.status_code == 409
    with database.new_session() as s:
        actions = list(s.scalars(select(Journal.action).where(Journal.action.like("ACCORD_POSITION_%")).order_by(Journal.id)))
    assert actions == ["ACCORD_POSITION_DONNE", "ACCORD_POSITION_RETIRE"]
    # Un citoyen n'a pas d'accord de ce type (sa position ne quitte jamais son navigateur).
    assert client.put(accord, headers=auth(demo("citoyen.elkseur")), json={"accord": True}).status_code == 403


def test_deplacer_garde_l_historique(client, demo):
    pid = _plan(client, demo)
    pco = demo("resp.m1.elkseur")
    tid = _installer(client, pco, pid).json()["id"]
    url = f"/api/postes-commandement/{tid}/deplacer"
    # Seul le PCO de la Protection civile qui tient la tente la déplace ; motif obligatoire, choisi dans la liste.
    assert client.post(url, headers=auth(demo("resp.m2.elkseur")), json={"position": LA_BAS, "motif": "acces"}).status_code == 403
    assert client.post(url, headers=auth(demo("apc.elkseur")), json={"position": LA_BAS, "motif": "acces"}).status_code == 403
    assert client.post(url, headers=auth(pco), json={"position": LA_BAS, "motif": "beau_temps"}).status_code == 422
    res = client.post(url, headers=auth(pco), json={"position": LA_BAS, "motif": "evolution_sinistre"})
    assert res.status_code == 200, res.text
    tente = res.json()
    assert (tente["latitude"], tente["longitude"]) == (36.69, 4.86) and tente["deplace_le"]
    assert [h["motif_code"] for h in tente["historique"]] == ["evolution_sinistre", "installation"]
    assert tente["historique"][1]["latitude"] == 36.684
    assert len(_notifs(client, demo("apc.elkseur"), "TENTE_PCO_DEPLACEE")) == 1
    assert "Tente du PCO (El Kseur) déplacée (évolution du sinistre)." in _main_courante(client, demo("pcf.elkseur"), pid)


def test_rejoindre_et_quitter_la_tente(client, demo):
    pid = _plan(client, demo)
    pc = demo("resp.m1.elkseur")
    tid = _installer(client, pc, pid).json()["id"]
    pco2 = demo("resp.m2.elkseur")
    url = f"/api/postes-commandement/{tid}"
    # Module 2 encore en attente (L1) : il ne rejoint pas tant que son PCF ne l'a pas engagé.
    assert _lire(client, pco2, pid).json()["tentes"][0]["actions"]["rejoindre"] is False
    assert client.post(f"{url}/rejoindre", headers=auth(pco2)).status_code == 409
    _engager(client, demo, pid, 2)
    assert _lire(client, pco2, pid).json()["tentes"][0]["actions"]["rejoindre"] is True
    res = client.post(f"{url}/rejoindre", headers=auth(pco2))
    assert res.status_code == 200, res.text
    assert res.json()["module_numero"] == 2 and res.json()["depart_le"] is None
    # Deuxième fois : sans effet (même présence).
    assert client.post(f"{url}/rejoindre", headers=auth(pco2)).json()["id"] == res.json()["id"]
    lecture = _lire(client, pco2, pid).json()
    assert lecture["dans_tente"] == tid and lecture["tentes"][0]["actions"]["quitter"] is True
    presents = [p["module_numero"] for p in lecture["tentes"][0]["presences"] if p["depart_le"] is None]
    assert presents == [1, 2]
    # Prévenus : le PCO de la Protection civile qui tient la tente et le PCF du module 2.
    assert len(_notifs(client, pc, "PCO_REJOINT_TENTE")) == 1
    assert len(_notifs(client, demo("pcf.m2.elkseur"), "PCO_REJOINT_TENTE")) == 1
    # Module 5 (non mobilisé), PCF, PCO d'une autre wilaya/commune : refusés.
    assert client.post(f"{url}/rejoindre", headers=auth(demo("resp.m5.elkseur"))).status_code == 403
    assert client.post(f"{url}/rejoindre", headers=auth(demo("pcf.m2.elkseur"))).status_code == 403
    assert client.post(f"{url}/rejoindre", headers=auth(demo("resp.m2.bejaia"))).status_code == 404
    # Le PCO de la Protection civile tient la tente : il ne la quitte pas ; le PCO du module 2 la quitte (motif).
    assert client.post(f"{url}/quitter", headers=auth(pc), json={"motif": "mission_terminee"}).status_code == 409
    assert client.post(f"{url}/quitter", headers=auth(pco2), json={"motif": "autre"}).status_code == 400
    res = client.post(f"{url}/quitter", headers=auth(pco2), json={"motif": "mission_terminee"})
    assert res.status_code == 200 and res.json()["depart_le"] and res.json()["motif_depart_code"] == "mission_terminee"
    assert client.post(f"{url}/quitter", headers=auth(pco2), json={"motif": "mission_terminee"}).status_code == 409
    libelles = _main_courante(client, demo("apc.elkseur"), pid)
    assert "Le PCO du module 2 (" in libelles[1] and "rejoint la tente du PCO (El Kseur)." in libelles[1]
    assert libelles[2].endswith("quitte la tente du PCO (El Kseur) (mission du module terminée sur ce lieu).")


def test_rejoindre_tente_reutilisable_par_le_plan(client, demo):
    """Fonction de service pour la tâche A (renfort) : le PCO rejoint la tente du plan, sans connaître son numéro."""
    pid = _plan(client, demo)
    _engager(client, demo, pid, 2)
    with database.new_session() as s:
        pco2 = s.scalar(select(User).where(User.email == "resp.m2.elkseur@cadm.dz"))
        # Aucune tente encore : 409.
        try:
            rejoindre_tente(s, pco2, pid, par_plan=True)
            raise AssertionError("aucune tente : refus attendu")
        except Exception as exc:  # noqa: BLE001
            assert getattr(exc, "status_code", None) == 409
    tid = _installer(client, demo("resp.m1.elkseur"), pid).json()["id"]
    with database.new_session() as s:
        pco2 = s.scalar(select(User).where(User.email == "resp.m2.elkseur@cadm.dz"))
        plan = s.get(Plan, pid)
        presence = rejoindre_tente(s, pco2, plan)
        assert presence.poste_id == tid and presence.depart_le is None
    # Route équivalente côté écran : /api/plans/{id}/postes/rejoindre.
    res = client.post(f"/api/plans/{pid}/postes/rejoindre", headers=auth(demo("resp.m2.elkseur")))
    assert res.status_code == 200 and res.json()["id"] == presence.id


def test_fermer_la_tente_termine_les_presences(client, demo):
    pid = _plan(client, demo)
    pc = demo("resp.m1.elkseur")
    tid = _installer(client, pc, pid).json()["id"]
    _engager(client, demo, pid, 3)
    assert client.post(f"/api/postes-commandement/{tid}/rejoindre", headers=auth(demo("resp.m3.elkseur"))).status_code == 200
    url = f"/api/postes-commandement/{tid}/fermer"
    assert client.post(url, headers=auth(demo("resp.m3.elkseur")), json={"motif": "regroupement"}).status_code == 403
    res = client.post(url, headers=auth(pc), json={"motif": "intervention_terminee"})
    assert res.status_code == 200 and not res.json()["ouvert"]
    assert all(p["depart_le"] for p in res.json()["presences"])
    assert len(_notifs(client, demo("resp.m3.elkseur"), "TENTE_PCO_FERMEE")) == 1
    # Fermée : plus rien n'y est possible ; une nouvelle tente peut être installée.
    assert client.post(url, headers=auth(pc), json={"motif": "intervention_terminee"}).status_code == 409
    assert client.post(f"/api/postes-commandement/{tid}/rejoindre", headers=auth(demo("resp.m3.elkseur"))).status_code == 409
    assert _installer(client, pc, pid, position=LA_BAS).status_code == 201


# ---------------------------------------------------------------------- poste fixe du PCF


def test_poste_fixe_choisi_par_l_autorite_jamais_par_un_pcf(client, demo):
    pid = _plan(client, demo)
    url = f"/api/plans/{pid}/postes/fixe"
    fixe = {"emplacement": "siege_autorite"}
    # Seule l'autorité dit où est le poste fixe (décret, art. 36) : PCO, PCF (Protection civile comprise) et SG refusés.
    for qui in ("pcf.elkseur", "pcf.m2.elkseur"):
        assert client.put(url, headers=auth(demo(qui)), json=fixe).status_code == 403, qui
        assert _lire(client, demo(qui), pid).json()["peut_poste_fixe"] is False, qui
    assert client.put(url, headers=auth(demo("resp.m1.elkseur")), json=fixe).status_code == 403
    assert client.put(url, headers=auth(demo("pcf.m5.elkseur")), json=fixe).status_code == 403
    assert client.put(url, headers=auth(demo("pcf.m2.bejaia")), json=fixe).status_code == 404
    # Première déclaration : emplacement obligatoire.
    assert client.put(url, headers=auth(demo("apc.elkseur")), json={}).status_code == 422
    # Seulement un lieu prédéfini (test du 15/12) : ni lieu libre, ni position envoyée par l'écran.
    for autre in ("autre", "batiment_public", "parking"):
        assert client.put(url, headers=auth(demo("apc.elkseur")), json={"emplacement": autre}).status_code == 422
    lieux = {x["code"]: x for x in _lire(client, demo("apc.elkseur"), pid).json()["lieux_fixes"]}
    assert set(lieux) == {"siege_autorite", "siege_protection_civile", "daira", "centre_culturel"}
    assert all(x["source"] == "lieu" for x in lieux.values())
    res = client.put(url, headers=auth(demo("apc.elkseur")), json=fixe)
    assert res.status_code == 200, res.text
    assert res.json()["nature"] == "fixe" and res.json()["emplacement"] == "Siège de l'APC ou de la wilaya"
    assert res.json()["historique"][0]["motif_code"] == "declaration"
    assert (res.json()["latitude"], res.json()["source"]) == (lieux["siege_autorite"]["latitude"], "lieu")
    for qui in ("pcf.m2.elkseur", "pcf.elkseur", "resp.m1.elkseur", "pcf.m4.elkseur"):
        assert len(_notifs(client, demo(qui), "POSTE_FIXE_POSITION")) == 1, qui
    # Changement de place : motif obligatoire.
    assert client.put(url, headers=auth(demo("apc.elkseur")), json={"emplacement": "daira"}).status_code == 422
    # Le même lieu : refusé.
    assert client.put(url, headers=auth(demo("apc.elkseur")), json={**fixe, "motif": "securite"}).status_code == 409
    res = client.put(url, headers=auth(demo("apc.elkseur")),
                     json={"motif": "securite", "emplacement": "daira"})
    assert res.status_code == 200, res.text
    assert res.json()["emplacement_code"] == "daira" and res.json()["latitude"] == lieux["daira"]["latitude"]
    assert [h["motif_code"] for h in res.json()["historique"]] == ["securite", "declaration"]
    libelles = _main_courante(client, demo("apc.elkseur"), pid)
    assert libelles == ["Position du poste fixe (PCF) déclarée : siège de l'APC ou de la wilaya.",
                        "Le poste fixe (PCF) change de place (sécurité du poste)."]
    # La lecture donne les PCF attendus au poste fixe (directeurs des modules mobilisés).
    lecture = _lire(client, demo("apc.elkseur"), pid).json()
    assert lecture["poste_fixe"]["id"] == res.json()["id"]
    assert {p["module_numero"] for p in lecture["pcf"]} >= {1, 2, 4}
    assert lecture["peut_poste_fixe"] is True and lecture["peut_installer"] is False


def test_territoire_sans_position_connue_place_au_centre(client, demo):
    """Aucun document ne donne les positions des sièges de Béjaïa : l'écran dit que la position est approximative."""
    pid = _plan(client, demo, apc="apc.bejaia")
    lieux = _lire(client, demo("apc.bejaia"), pid).json()["lieux_fixes"]
    assert [(x["code"], x["source"]) for x in lieux] == [("siege_autorite", "centre"), ("siege_protection_civile", "centre")]
    url = f"/api/plans/{pid}/postes/fixe"
    assert client.put(url, headers=auth(demo("apc.bejaia")), json={"emplacement": "daira"}).status_code == 422
    assert client.put(url, headers=auth(demo("apc.bejaia")), json={"emplacement": "siege_autorite"}).json()["source"] == "centre"


def test_le_representant_de_l_autorite_lit_et_declare(client, demo):
    pid = _plan(client, demo)
    sg = demo("sg.elkseur")
    # Sans délégation, le SG ne lit pas les postes du plan.
    assert _lire(client, sg, pid).status_code == 403
    with database.new_session() as s:
        sg_id = s.scalar(select(User.id).where(User.email == "sg.elkseur@cadm.dz"))
    fin = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    res = client.post("/api/delegations", headers=auth(demo("apc.elkseur")),
                      json={"delegue_id": sg_id, "fin": fin, "motif": "deplacement"})
    assert res.status_code == 201, res.text
    assert _lire(client, sg, pid).status_code == 200
    res = client.put(f"/api/plans/{pid}/postes/fixe", headers=auth(sg), json={"emplacement": "siege_autorite"})
    assert res.status_code == 200, res.text
    # Le P/APC apprend ce que son représentant a fait en son nom ; le journal le dit.
    assert any("poste fixe" in n["message"] for n in _notifs(client, demo("apc.elkseur"), "ACTE_REPRESENTANT"))
    assert _journal(pid, "POSTE_FIXE_POSITION")[0].details.get("representant") is True


# ---------------------------------------------------------------------- lecture et levée


def test_lecture_par_l_autorite_et_les_modules_mobilises(client, demo):
    pid = _plan(client, demo)
    _installer(client, demo("resp.m1.elkseur"), pid)
    for qui in ("apc.elkseur", "wali", "pcf.m2.elkseur", "resp.m4.elkseur", "pcf.elkseur"):
        res = _lire(client, demo(qui), pid)
        assert res.status_code == 200, (qui, res.text)
        assert len(res.json()["tentes"]) == 1
    # Module non mobilisé, agent, citoyen : refusés ; hors du territoire : 404.
    for qui in ("resp.m5.elkseur", "pcf.m5.elkseur", "agent.m1.elkseur", "citoyen.elkseur"):
        assert _lire(client, demo(qui), pid).status_code in (403, 404), qui
    assert _lire(client, demo("apc.bejaia"), pid).status_code == 404
    assert _lire(client, demo("resp.m1.bejaia"), pid).status_code == 404
    # Carte de la situation : les postes ouverts des plans que le compte lit, rien pour les autres.
    carte = client.get("/api/postes-commandement", headers=auth(demo("wali"))).json()
    assert [(c["plan_id"], c["poste"]["nature"]) for c in carte] == [(pid, "tente")]
    assert client.get("/api/postes-commandement", headers=auth(demo("apc.bejaia"))).json() == []
    assert client.get("/api/postes-commandement", headers=auth(demo("resp.m5.elkseur"))).json() == []


def test_exercice_marque_et_levee_ferme_les_postes(client, demo, db):
    pid = _plan(client, demo, exercice=True)
    apc = demo("apc.elkseur")
    _installer(client, demo("resp.m1.elkseur"), pid)
    _engager(client, demo, pid, 2)
    tid = _lire(client, apc, pid).json()["tentes"][0]["id"]
    assert client.post(f"/api/postes-commandement/{tid}/rejoindre", headers=auth(demo("resp.m2.elkseur"))).status_code == 200
    client.put(f"/api/plans/{pid}/postes/fixe", headers=auth(apc), json={"emplacement": "siege_autorite"})
    assert _journal(pid, "TENTE_PCO_INSTALLEE")[0].details["exercice"] is True
    assert _notifs(client, apc, "TENTE_PCO_INSTALLEE")[0]["message"].startswith("[EXERCICE] ")
    # Levée du plan (relèvement, comptes rendus remis) : tentes et poste fixe fermés, présences terminées.
    assert client.post(f"/api/plans/{pid}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 200
    remettre_comptes_rendus(pid)
    res = client.post(f"/api/plans/{pid}/lever", headers=auth(apc), json={"motif": "Feu éteint, exercice terminé."})
    assert res.status_code == 200, res.text
    assert all(p.depart_le is not None for p in db.scalars(select(PresenceTente)))
    assert db.scalars(select(PositionPoste)).first() is not None
    lecture = _lire(client, apc, pid).json()
    assert lecture["actif"] is False and lecture["peut_installer"] is False and lecture["peut_poste_fixe"] is False
    assert not lecture["tentes"][0]["ouvert"] and lecture["tentes"][0]["motif_fermeture_code"] == "levee_plan"
    assert lecture["poste_fixe"] is not None and not lecture["poste_fixe"]["ouvert"]
    assert client.get("/api/postes-commandement", headers=auth(apc)).json() == []
    # Plus rien n'est possible sur un plan levé.
    assert _installer(client, demo("resp.m1.elkseur"), pid).status_code == 409
    assert "Postes de commandement (tentes et poste fixe) fermés à la levée du plan." in _main_courante(client, apc, pid)
