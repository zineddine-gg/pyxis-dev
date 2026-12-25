"""Tests d'API : permissions (rôle, module, territoire) et codes de réponse (403, 409, 400)."""

from app.seed import agents_du_module
from tests.conftest import EVAC_DECL, auth, create_signalement, login, register, territoire_id


def _signalement(client, demo, lettre="A", categorie="incendie_foret"):
    citoyen = demo("citoyen.a")
    commune = territoire_id(client, citoyen, f"Commune {lettre} (test)")
    res = create_signalement(client, citoyen, categorie=categorie, commune_id=str(commune),
                             description="Feu de forêt au-dessus du village.")
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _intervention(client, demo, lettre="A"):
    sid = _signalement(client, demo, lettre)
    resp = demo(f"resp.m1.{lettre.lower()}")
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=auth(resp), json={"gravite": 3}).status_code == 200
    res = client.post("/api/interventions", headers=auth(resp), json={"signalement_id": sid, "agents": []})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _escalader(client, demo, iid, lettre="A"):
    """Le PCO déclare hors de contrôle, le PCF demande le plan au président de l'APC."""
    resp = demo(f"resp.m1.{lettre.lower()}")
    res = client.post(f"/api/interventions/{iid}/hors-controle", headers=auth(resp), json={"motif": "Le feu gagne."})
    assert res.status_code == 200, res.text
    res = client.post(f"/api/interventions/{iid}/demande-plan", headers=auth(demo("directeur.m1")), json={"motif": "PCO dépassé."})
    assert res.status_code == 200, res.text
    return res.json()["demande"]


def test_module_2_does_not_see_module_1_alerts(client, demo):
    sid = _signalement(client, demo)
    m1 = client.get("/api/module/alertes", headers=auth(demo("resp.m1.a"))).json()
    assert [s["id"] for s in m1] == [sid] and m1[0]["modules_alertes"] == [1]  # la Protection civile seule (OC-11)
    assert client.get("/api/module/alertes", headers=auth(demo("resp.m2.a"))).json() == []
    assert client.get(f"/api/signalements/{sid}", headers=auth(demo("resp.m2.a"))).status_code == 404
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=auth(demo("resp.m2.a")), json={"gravite": 2}).status_code == 404
    # Les autorités ne voient pas les signalements isolés, et le PCF ne traite pas les alertes des citoyens.
    assert client.get("/api/module/alertes", headers=auth(demo("apc.a"))).status_code == 403
    assert client.get("/api/module/alertes", headers=auth(demo("directeur.m1"))).status_code == 403
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=auth(demo("directeur.m1")), json={"gravite": 2}).status_code == 403


def test_reject_needs_a_reason(client, demo):
    sid = _signalement(client, demo)
    resp = demo("resp.m1.a")
    assert client.post(f"/api/signalements/{sid}/rejeter", headers=auth(resp), json={"motif": ""}).status_code == 400
    res = client.post(f"/api/signalements/{sid}/rejeter", headers=auth(resp), json={"nature": "bonne_foi", "motif": "Écobuage autorisé."})
    assert res.status_code == 200 and res.json()["statut"] == "rejete"
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=auth(resp), json={"gravite": 2}).status_code == 409
    mine = client.get("/api/signalements/mes", headers=auth(demo("citoyen.a"))).json()
    assert mine[0]["motif_decision"] == "Écobuage autorisé."


def test_agent_cannot_declare_out_of_control(client, demo):
    iid = _intervention(client, demo)
    url = f"/api/interventions/{iid}/hors-controle"
    assert client.post(url, headers=auth(demo("agent1.m1.a")), json={"motif": "Le feu gagne."}).status_code == 403
    assert client.post(url, headers=auth(demo("resp.m2.a")), json={"motif": "Le feu gagne."}).status_code == 403
    assert client.post(url, headers=auth(demo("directeur.m1")), json={"motif": "Le feu gagne."}).status_code == 403
    assert client.post(url, headers=auth(demo("resp.m1.a")), json={"motif": ""}).status_code == 400
    res = client.post(url, headers=auth(demo("resp.m1.a")), json={"motif": "Le feu gagne les maisons."})
    assert res.status_code == 200 and res.json()["demande"] is None
    assert res.json()["pcf"] == ["Directeur de la Protection civile — Béjaïa (démo)"]
    assert res.json()["intervention"]["pcf_saisi_le"]
    assert client.post(url, headers=auth(demo("resp.m1.a")), json={"motif": "Le feu gagne les maisons."}).status_code == 409
    # Le PCF voit la situation et demande le plan au président de l'APC ; le PCO ne peut pas le faire à sa place.
    pcf = demo("directeur.m1")
    assert [i["id"] for i in client.get("/api/interventions", headers=auth(pcf)).json()] == [iid]
    plan_url = f"/api/interventions/{iid}/demande-plan"
    assert client.post(plan_url, headers=auth(demo("resp.m1.a")), json={"motif": "Le feu gagne."}).status_code == 403
    assert client.post(plan_url, headers=auth(pcf), json={"motif": ""}).status_code == 400
    res = client.post(plan_url, headers=auth(pcf), json={"motif": "Le PCO est dépassé, il faut le plan communal."})
    assert res.status_code == 200 and res.json()["demande"]["etat"] == "en_attente"
    assert res.json()["intervention"]["demande"]["reference"] == res.json()["demande"]["reference"]
    assert client.post(plan_url, headers=auth(pcf), json={"motif": "Encore."}).status_code == 409
    demandes = client.get("/api/demandes", headers=auth(demo("apc.a"))).json()
    assert [d["id"] for d in demandes] == [res.json()["demande"]["id"]] and demandes[0]["peut_traiter"] is True


def test_field_agent_radio_alert_reaches_the_pco(client, demo):
    agent = demo("agent1.m1.a")
    sid = _signalement(client, demo)
    resp = demo("resp.m1.a")
    client.post(f"/api/signalements/{sid}/confirmer", headers=auth(resp), json={"gravite": 3})
    agent_id = client.get("/api/auth/me", headers=auth(agent)).json()["id"]
    client.post("/api/interventions", headers=auth(resp), json={"signalement_id": sid, "agents": [agent_id]})
    tache = client.get("/api/agents/moi/taches", headers=auth(agent)).json()[0]
    url = f"/api/affectations/{tache['id']}/alerte"
    assert client.post(url, headers=auth(agent), json={"niveau": "hors_controle", "message": ""}).status_code == 400
    assert client.post(url, headers=auth(agent), json={"niveau": "autre", "message": "Le feu gagne."}).status_code == 422
    assert client.post(url, headers=auth(demo("agent2.m1.a")), json={"niveau": "hors_controle", "message": "Le feu gagne."}).status_code == 404
    res = client.post(url, headers=auth(agent), json={"niveau": "hors_controle", "message": "Le feu gagne les maisons."})
    assert res.status_code == 200 and res.json()["alerte"]["niveau"] == "hors_controle"
    notif = client.get("/api/notifications", headers=auth(resp)).json()[0]
    assert notif["evenement"] == "ALERTE_TERRAIN" and notif["objet_type"] == "intervention"
    intervention = client.get(f"/api/interventions/{notif['objet_id']}", headers=auth(resp)).json()
    assert intervention["affectations"][0]["alerte"]["message"] == "Le feu gagne les maisons."


def test_el_kseur_plan_mobilises_every_service_not_only_rescue_and_police(client, demo):
    """Le plan ORSEC appelle les agents de tous les modules prévus : santé, énergie, eau, transport…"""
    apc = demo("apc.elkseur")
    plan = client.post("/api/plans", headers=auth(apc), json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Feux de forêt sur Djebel Arbalou."})
    assert plan.status_code == 201, plan.text
    assert [m["numero"] for m in plan.json()["modules"]] == [1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13]  # fiche 02
    for numero in (3, 6, 7, 8, 9, 12):  # santé, énergie, hébergement, travaux publics, eau, transport
        appels = client.get("/api/agents/moi/appels", headers=auth(demo(f"agent.m{numero}.elkseur"))).json()
        assert [a["etat"] for a in appels] == ["appele"], numero
    # Solidarité (module 5) : le seul non prévu pour les feux de forêts (fiche 02).
    assert client.get("/api/agents/moi/appels", headers=auth(demo("agent.m5.elkseur"))).json() == []
    effectifs = client.get(f"/api/plans/{plan.json()['id']}/effectifs", headers=auth(apc)).json()
    # Tous les agents disponibles des 12 modules mobilisés (6 de la Protection civile, 3 des forêts…).
    attendus = sum(agents_du_module(n) for n in (1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13))
    assert effectifs["total_appeles"] == attendus == 29
    assert "CONSIGNES" in [n["evenement"] for n in client.get("/api/notifications", headers=auth(demo("citoyen.elkseur"))).json()]


def test_apc_cannot_trigger_another_commune_nor_the_wilaya_plan(client, demo):
    iid = _intervention(client, demo, "B")
    _escalader(client, demo, iid, "B")
    demande_b = client.get("/api/demandes", headers=auth(demo("apc.b"))).json()[0]
    apc_a = demo("apc.a")
    # La demande de la commune B n'est ni visible ni traitable par le président de l'APC de A.
    assert client.get("/api/demandes", headers=auth(apc_a)).json() == []
    assert client.post(f"/api/demandes/{demande_b['id']}/traiter", headers=auth(apc_a), json={"accepter": True}).status_code == 403
    # Le président de l'APC déclenche le plan de sa commune, jamais celui de la wilaya.
    plan_a = client.post("/api/plans", headers=auth(apc_a), json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Feu de forêt étendu."})
    assert plan_a.status_code == 201 and plan_a.json()["niveau"] == "commune"
    assert plan_a.json()["territoire"]["nom"] == "Commune A (test)"
    assert client.post("/api/plans", headers=auth(apc_a), json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Feu de forêt étendu."}).status_code == 409
    wilaya_plan = client.get("/api/plans/actifs", headers=auth(demo("wali"))).json()
    assert all(p["niveau"] == "commune" for p in wilaya_plan)
    # Il ne peut pas lever le plan d'une autre commune.
    accepted = client.post(f"/api/demandes/{demande_b['id']}/traiter", headers=auth(demo("apc.b")), json={"accepter": True, "evacuation": EVAC_DECL})
    plan_b = accepted.json()["plan"]["id"]
    assert client.post(f"/api/plans/{plan_b}/lever", headers=auth(apc_a), json={"motif": "Feu éteint."}).status_code == 403
    assert client.post(f"/api/plans/{plan_b}/lever", headers=auth(demo("apc.b")), json={"motif": ""}).status_code == 400
    # Les autres rôles n'ont pas accès au déclenchement.
    for name in ("resp.m1.a", "agent1.m1.a", "citoyen.a"):
        assert client.post("/api/plans", headers=auth(demo(name)), json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Essai."}).status_code == 403


def test_refusal_needs_a_reason(client, demo):
    iid = _intervention(client, demo)
    _escalader(client, demo, iid)
    apc = demo("apc.a")
    demande = client.get("/api/demandes", headers=auth(apc)).json()[0]
    url = f"/api/demandes/{demande['id']}/traiter"
    assert demande["peut_traiter"] is True
    assert client.post(url, headers=auth(apc), json={"accepter": False}).status_code == 400
    res = client.post(url, headers=auth(apc), json={"accepter": False, "motif": "Les moyens communaux suffisent."})
    assert res.status_code == 200 and res.json()["demande"]["etat"] == "refusee"
    assert client.post(url, headers=auth(apc), json={"accepter": True}).status_code == 409
    # Le PCF qui a demandé et le PCO de l'intervention connaissent la décision du maire.
    for name in ("directeur.m1", "resp.m1.a"):
        notifs = client.get("/api/notifications", headers=auth(demo(name))).json()
        assert any(n["evenement"] == "DEMANDE_TRAITEE" for n in notifs), name


def test_agent_screens(client, demo):
    agent = demo("agent1.m1.a")
    me = client.patch("/api/agents/moi/disponibilite", headers=auth(agent), json={"disponible": False}).json()
    assert me["disponible"] is False
    client.patch("/api/agents/moi/disponibilite", headers=auth(agent), json={"disponible": True})
    assert client.patch("/api/agents/moi/disponibilite", headers=auth(demo("resp.m1.a")), json={"disponible": True}).status_code == 403

    sid = _signalement(client, demo)
    resp = demo("resp.m1.a")
    client.post(f"/api/signalements/{sid}/confirmer", headers=auth(resp), json={"gravite": 2})
    agent_id = client.get("/api/auth/me", headers=auth(agent)).json()["id"]
    client.post("/api/interventions", headers=auth(resp), json={"signalement_id": sid, "agents": [agent_id]})
    tache = client.get("/api/agents/moi/taches", headers=auth(agent)).json()[0]
    url = f"/api/affectations/{tache['id']}"
    assert client.patch(url, headers=auth(agent), json={"etat": "sur_place"}).json()["etat"] == "sur_place"
    assert client.patch(url, headers=auth(agent), json={"etat": "en_route"}).status_code == 409
    assert client.patch(url, headers=auth(agent), json={"etat": "termine"}).status_code == 422
    done = client.patch(url, headers=auth(agent), json={"etat": "termine", "compte_rendu": "Feu fixé côté village."})
    assert done.json()["etat"] == "termine" and done.json()["compte_rendu"] == "Feu fixé côté village."
    assert client.patch(url, headers=auth(demo("agent2.m1.a")), json={"etat": "termine"}).status_code == 404


def test_notifications_counter_and_mark_read(client, demo):
    _signalement(client, demo)
    resp = demo("resp.m1.a")
    assert client.get("/api/notifications/compteur", headers=auth(resp)).json() == {"non_lues": 1}
    notif = client.get("/api/notifications", headers=auth(resp), params={"non_lues": True}).json()[0]
    assert notif["evenement"] == "NOUVEAU_SIGNALEMENT" and notif["objet_type"] == "signalement"
    assert client.post(f"/api/notifications/{notif['id']}/lu", headers=auth(demo("resp.m10.a"))).status_code == 404
    assert client.post(f"/api/notifications/{notif['id']}/lu", headers=auth(resp)).json()["lu_le"]
    assert client.get("/api/notifications/compteur", headers=auth(resp)).json() == {"non_lues": 0}


def test_admin_configures_neighbours_and_parameters(client, demo, admin_token):
    a = territoire_id(client, admin_token, "Commune A (test)")
    c = territoire_id(client, admin_token, "Commune C (test)")
    wilaya = territoire_id(client, admin_token, "Béjaïa", "wilaya")
    res = client.post("/api/admin/voisinages", headers=auth(admin_token), json={"territoire_a_id": c, "territoire_b_id": a})
    assert res.status_code == 201
    assert client.post("/api/admin/voisinages", headers=auth(admin_token), json={"territoire_a_id": a, "territoire_b_id": c}).status_code == 409
    assert client.post("/api/admin/voisinages", headers=auth(admin_token), json={"territoire_a_id": a, "territoire_b_id": wilaya}).status_code == 422
    assert client.delete(f"/api/admin/voisinages/{res.json()['id']}", headers=auth(admin_token)).status_code == 204

    params = client.patch("/api/admin/parametres", headers=auth(admin_token), json={"delai_relance_minutes": 5})
    assert params.json()["delai_relance_minutes"] == 5
    assert client.patch("/api/admin/parametres", headers=auth(demo("wali")), json={"delai_relance_minutes": 1}).status_code == 403
    journal = client.get("/api/journal", headers=auth(admin_token), params={"action": "PARAMETRES_MODIFIES"}).json()
    assert journal and journal[0]["details"]["changements"] == {"delai_relance_minutes": 5}


def test_citizen_of_the_commune_is_alerted_when_its_plan_is_triggered(client, admin_token):
    """Un citoyen qui a choisi El Kseur à l'inscription reçoit les consignes quand le plan d'El Kseur est déclenché."""
    communes = client.get("/api/territoires", params={"type": "commune"}).json()  # route publique
    kseur = next(c["id"] for c in communes if c["nom"] == "El Kseur")
    akbou = next(c["id"] for c in communes if c["nom"] == "Akbou")
    habitant = register(client, "habitant@t.dz", commune_id=kseur)
    voisin = register(client, "voisin@t.dz", commune_id=akbou)
    assert client.get("/api/auth/me", headers=auth(habitant)).json()["territoire_nom"] == "El Kseur"
    client.post(
        "/api/utilisateurs", headers=auth(admin_token),
        json={"nom_complet": "APC El Kseur", "email": "apc.kseur@t.dz", "mot_de_passe": "Motdepasse1",
              "role_code": "president_apc", "territoire_id": kseur},
    )
    apc = login(client, "apc.kseur@t.dz", "Motdepasse1")
    assert client.post("/api/plans", headers=auth(apc), json={"evacuation": EVAC_DECL, "type_code": "C2", "motif": "Crue de la Soummam."}).status_code == 201

    notifs = client.get("/api/notifications", headers=auth(habitant)).json()
    # Le plan déclare une évacuation : elle est annoncée elle aussi, dans un message à part, affiché avant les consignes.
    assert [n["evenement"] for n in notifs] == ["EVACUATION_CITOYENS", "CONSIGNES"]
    assert notifs[0]["message"].startswith("ÉVACUATION : quittez")
    assert "El Kseur" in notifs[1]["message"] and "Montez en hauteur" in notifs[1]["message"]
    assert client.get("/api/notifications", headers=auth(voisin)).json() == []
    situation = client.get("/api/situation", headers=auth(habitant)).json()
    assert situation["plan"]["territoire"]["nom"] == "El Kseur"
