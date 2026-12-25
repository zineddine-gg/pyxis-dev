"""Interventions et demandes : cas limites de la chaîne (affectation, appui, alerte du terrain, clôture,
demande du niveau supérieur). Complète le scénario de bout en bout pour couvrir les modules critiques."""

from tests.conftest import EVAC_DECL, auth, create_signalement
from tests.renfort_validation import envoyer_renfort, renforts_a_decider, valider_renforts


def _ids(client, demo, *noms):
    return [client.get("/api/auth/me", headers=auth(demo(n))).json()["id"] for n in noms]


def _intervention(client, demo, agents=("agent.m1.elkseur",)):
    s = create_signalement(client, demo("citoyen.elkseur"), categorie="incendie_foret", description="Feu de forêt près des maisons.")
    sid = s.json()["id"]
    pco = demo("resp.m1.elkseur")
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=auth(pco), json={"gravite": 3}).status_code == 200
    res = client.post("/api/interventions", headers=auth(pco), json={"signalement_id": sid, "agents": _ids(client, demo, *agents)})
    assert res.status_code == 201, res.text
    return sid, res.json()["id"]


def _events(client, token):
    return [n["evenement"] for n in client.get("/api/notifications", headers=auth(token)).json()]


def test_assigning_agents_and_task_follow_up(client, demo):
    sid, iid = _intervention(client, demo)
    pco, agent = demo("resp.m1.elkseur"), demo("agent.m1.elkseur")
    # Une seule intervention du module par signalement ; un signalement non confirmé n'est pas « intervenable ».
    assert client.post("/api/interventions", headers=auth(pco), json={"signalement_id": sid, "agents": []}).status_code == 409
    # Le PCO ajoute un second agent ; un agent déjà affecté n'est pas doublé ; un agent d'un autre module est refusé.
    a2, autre = _ids(client, demo, "agent2.m1.elkseur", "agent.m2.elkseur")
    res = client.post(f"/api/interventions/{iid}/agents", headers=auth(pco), json={"agents": [a2, *_ids(client, demo, "agent.m1.elkseur")]})
    assert res.status_code == 200 and len(res.json()["affectations"]) == 2
    assert client.post(f"/api/interventions/{iid}/agents", headers=auth(pco), json={"agents": [autre]}).status_code in (404, 422)
    assert "AFFECTATION" in _events(client, demo("agent2.m1.elkseur"))
    # Un agent indisponible ne peut pas être affecté.
    a3 = _ids(client, demo, "agent3.m1.elkseur")[0]
    assert client.patch("/api/agents/moi/disponibilite", headers=auth(demo("agent3.m1.elkseur")), json={"disponible": False}).status_code == 200
    refus = client.post(f"/api/interventions/{iid}/agents", headers=auth(pco), json={"agents": [a3]})
    assert refus.status_code == 422 and "disponible" in refus.json()["detail"]
    # L'agent suit sa tâche : en route, sur place, compte rendu ; celle d'un autre agent lui est invisible.
    taches = client.get("/api/agents/moi/taches", headers=auth(agent)).json()
    tid = taches[0]["id"]
    assert client.patch(f"/api/affectations/{tid}", headers=auth(agent), json={"etat": "en_route"}).json()["etat"] == "en_route"
    fait = client.patch(f"/api/affectations/{tid}", headers=auth(agent), json={"etat": "sur_place", "compte_rendu": "Deux foyers éteints."})
    assert fait.status_code == 200 and fait.json()["compte_rendu"] == "Deux foyers éteints."
    assert client.patch(f"/api/affectations/{tid}", headers=auth(demo("agent2.m1.elkseur")), json={"etat": "termine"}).status_code == 404
    # Les agents du module, vus par le PCO, avec leurs tâches en cours.
    module = client.get("/api/module/agents", headers=auth(pco)).json()
    assert len(module) == 6 and sum(a["taches_en_cours"] for a in module) == 2


def test_field_alert_rules(client, demo):
    _, iid = _intervention(client, demo)
    agent = demo("agent.m1.elkseur")
    tid = client.get("/api/agents/moi/taches", headers=auth(agent)).json()[0]["id"]
    url = f"/api/affectations/{tid}/alerte"
    assert client.post(url, headers=auth(agent), json={"niveau": "inconnu", "message": "Le feu gagne."}).status_code == 422
    assert client.post(url, headers=auth(agent), json={"niveau": "tres_grave", "message": ""}).status_code == 400
    assert client.post(url, headers=auth(demo("agent2.m1.elkseur")), json={"niveau": "tres_grave", "message": "Le feu gagne."}).status_code == 404
    ok = client.post(url, headers=auth(agent), json={"niveau": "tres_grave", "message": "Le feu gagne les maisons."})
    assert ok.status_code == 200 and ok.json()["alerte"]["niveau"] == "tres_grave"
    assert "ALERTE_TERRAIN" in _events(client, demo("resp.m1.elkseur"))
    # Une tâche ne se termine pas sans compte rendu, et ne revient pas en arrière ; terminée, plus d'alerte possible.
    assert client.patch(f"/api/affectations/{tid}", headers=auth(agent), json={"etat": "termine"}).status_code == 422
    fin = client.patch(f"/api/affectations/{tid}", headers=auth(agent), json={"etat": "termine", "compte_rendu": "Feu éteint."})
    assert fin.status_code == 200 and fin.json()["etat"] == "termine"
    assert client.patch(f"/api/affectations/{tid}", headers=auth(agent), json={"etat": "en_route"}).status_code == 409
    assert client.post(url, headers=auth(agent), json={"niveau": "tres_grave", "message": "Encore une alerte."}).status_code == 409
    assert iid


def test_support_request_between_modules(client, demo):
    """OC-11 : la Protection civile demande un renfort avec ses missions ; le détail est dans test_renforts."""
    sid, iid = _intervention(client, demo)
    pco = demo("resp.m1.elkseur")
    modules = {m["numero"]: m["id"] for m in client.get("/api/referentiel", headers=auth(pco)).json()["modules"]}

    def demander(module_id, compte=pco):
        return client.post(f"/api/interventions/{iid}/renforts", headers=auth(compte),
                           json={"renforts": [{"module_id": module_id, "missions": [{"texte": "Envoyez une ambulance."}]}]})

    assert demander(modules[1]).status_code == 422
    assert demander(999999).status_code == 404
    ok = demander(modules[3])
    assert ok.status_code == 200 and [a["module"]["numero"] for a in ok.json()["appuis"]] == [3]
    # L1 : la demande attend la validation du PCF de la Protection civile ; une deuxième attend la première.
    assert ok.json()["appuis"][0]["etat"] == "a_valider"
    assert demander(modules[3]).status_code == 409
    valider_renforts(client, demo("pcf.elkseur"), iid)
    assert demander(modules[3]).status_code == 409
    # L4 : le PCF du module 3 reçoit la demande ; celui du module 2, non. Un autre PCO ne peut pas agir sur
    # l'intervention.
    assert "RENFORT_A_DECIDER" in _events(client, demo("pcf.m3.elkseur"))
    assert "RENFORT_A_DECIDER" not in _events(client, demo("pcf.m2.elkseur"))
    assert demander(modules[3], demo("resp.m2.elkseur")).status_code in (403, 404)
    # Le PCO du module 3 ne part pas seul : c'est son PCF qui envoie les agents, et la demande est acceptée.
    lance = client.post("/api/interventions", headers=auth(demo("resp.m3.elkseur")), json={"signalement_id": sid, "agents": []})
    assert lance.status_code == 409, lance.text
    rid = renforts_a_decider(client, demo("pcf.m3.elkseur"))[0]["id"]
    agent = client.get("/api/auth/me", headers=auth(demo("agent.m3.elkseur"))).json()["id"]
    assert envoyer_renfort(client, demo("pcf.m3.elkseur"), rid, [agent]).status_code == 200
    assert client.get(f"/api/interventions/{iid}", headers=auth(pco)).json()["appuis"][0]["etat"] == "acceptee"


def test_closing_an_intervention_and_who_sees_it(client, demo):
    sid, iid = _intervention(client, demo, agents=("agent.m1.elkseur", "agent2.m1.elkseur"))
    pco = demo("resp.m1.elkseur")
    # Le PCF de la commune, le maire et le wali voient l'intervention ; le PCO d'un autre module et une autre commune, non.
    for nom in ("pcf.elkseur", "apc.elkseur", "wali"):
        assert iid in [i["id"] for i in client.get("/api/interventions", headers=auth(demo(nom))).json()], nom
    for nom in ("resp.m2.elkseur", "apc.bejaia", "resp.m1.bejaia"):
        assert client.get(f"/api/interventions/{iid}", headers=auth(demo(nom))).status_code == 404, nom
    assert client.get("/api/interventions", headers=auth(demo("agent.m1.elkseur"))).status_code == 403
    # Seul le PCO déclare « hors de contrôle », avec un motif.
    assert client.post(f"/api/interventions/{iid}/hors-controle", headers=auth(pco), json={"motif": ""}).status_code == 400
    assert client.post(f"/api/interventions/{iid}/hors-controle", headers=auth(demo("pcf.elkseur")), json={"motif": "Pas le PCO."}).status_code == 403
    # Clôture : tâches terminées, citoyen prévenu, signalement maîtrisé ; plus aucune action ensuite.
    clos = client.post(f"/api/interventions/{iid}/cloturer", headers=auth(pco))
    assert clos.status_code == 200 and clos.json()["etat"] == "maitrisee"
    assert {a["etat"] for a in clos.json()["affectations"]} == {"termine"}
    suivi = [s for s in client.get("/api/signalements/mes", headers=auth(demo("citoyen.elkseur"))).json() if s["id"] == sid][0]
    assert suivi["statut"] == "maitrise" and "SIGNALEMENT_SUIVI" in _events(client, demo("citoyen.elkseur"))
    assert client.post(f"/api/interventions/{iid}/cloturer", headers=auth(pco)).status_code == 409
    assert client.post(f"/api/interventions/{iid}/agents", headers=auth(pco), json={"agents": _ids(client, demo, "agent4.m1.elkseur")}).status_code == 409
    assert client.post(f"/api/interventions/{iid}/hors-controle", headers=auth(pco), json={"motif": "Reprise du feu."}).status_code == 409
    assert client.get("/api/interventions", headers=auth(pco), params={"actives": True}).json() == []
    assert client.get("/api/interventions/999999", headers=auth(pco)).status_code == 404


def test_out_of_control_then_plan_request_rules(client, demo):
    _, iid = _intervention(client, demo)
    pco, pcf = demo("resp.m1.elkseur"), demo("pcf.elkseur")
    assert client.post(f"/api/interventions/{iid}/hors-controle", headers=auth(pco), json={"motif": "Le feu gagne."}).status_code == 200
    assert client.post(f"/api/interventions/{iid}/demande-plan", headers=auth(pcf), json={"motif": ""}).status_code == 400
    assert client.post(f"/api/interventions/{iid}/demande-plan", headers=auth(demo("pcf.m2.elkseur")), json={"motif": "Pas mon module."}).status_code in (403, 404)
    demande = client.post(f"/api/interventions/{iid}/demande-plan", headers=auth(pcf), json={"motif": "PCO dépassé."}).json()["demande"]
    assert client.post(f"/api/interventions/{iid}/demande-plan", headers=auth(pcf), json={"motif": "Encore."}).status_code == 409
    # La demande n'est visible que du maire concerné (et de son auteur).
    apc = demo("apc.elkseur")
    assert client.get(f"/api/demandes/{demande['id']}", headers=auth(apc)).status_code == 200
    assert client.get(f"/api/demandes/{demande['id']}", headers=auth(demo("apc.bejaia"))).status_code == 404
    assert client.get("/api/demandes/999999", headers=auth(apc)).status_code == 404
    assert client.get("/api/demandes", headers=auth(demo("ministre")), params={"etat": "en_attente"}).json() == []


def test_request_for_the_upper_level_plan(client, demo):
    apc, wali = demo("apc.elkseur"), demo("wali")
    # Sans plan communal actif, le maire doit préciser le type de catastrophe.
    assert client.post("/api/demandes", headers=auth(apc), json={"motif": "Moyens insuffisants."}).status_code == 404
    assert client.post("/api/demandes", headers=auth(apc), json={"motif": ""}).status_code == 400
    ok = client.post("/api/demandes", headers=auth(apc), json={"motif": "Moyens insuffisants.", "type_code": "C2"})
    assert ok.status_code == 201 and ok.json()["niveau"] == "wilaya" and ok.json()["origine"] == "demande_apc"
    # Une seule demande en attente pour la wilaya ; les rôles sans autorité ne demandent rien.
    assert client.post("/api/demandes", headers=auth(demo("apc.bejaia")), json={"motif": "Idem.", "type_code": "C2"}).status_code == 409
    assert client.post("/api/demandes", headers=auth(demo("pcf.elkseur")), json={"motif": "Essai."}).status_code == 403
    assert client.post("/api/demandes", headers=auth(demo("ministre")), json={"motif": "Pas de niveau supérieur.", "type_code": "C2"}).status_code == 403
    # Le wali refuse avec un motif ; le maire en est informé. Puis le wali demande le plan national.
    refus = client.post(f"/api/demandes/{ok.json()['id']}/traiter", headers=auth(wali), json={"accepter": False, "motif": "Renforts envoyés."})
    assert refus.status_code == 200 and refus.json()["demande"]["etat"] == "refusee"
    assert "DEMANDE_TRAITEE" in _events(client, apc)
    national = client.post("/api/demandes", headers=auth(wali), json={"motif": "Plusieurs wilayas touchées.", "type_code": "C1"})
    assert national.status_code == 201 and national.json()["niveau"] == "national" and national.json()["origine"] == "demande_wali"
    assert "DEMANDE_DECLENCHEMENT" in _events(client, demo("ministre"))
    # Plan de wilaya déjà actif : une nouvelle demande de plan de wilaya est sans objet.
    assert client.post("/api/plans", headers=auth(wali), json={"evacuation": EVAC_DECL, "type_code": "C2", "motif": "Crue de la Soummam."}).status_code == 201
    assert client.post("/api/demandes", headers=auth(apc), json={"motif": "Trop tard.", "type_code": "C2"}).status_code == 409


def test_report_edge_cases(client, demo, db):
    import pytest

    from app.core.exceptions import BusinessRuleError, DomainError, PermissionDeniedError
    from app.modules.auth.repository import UserRepository
    from app.modules.signalements.service import SignalementService

    citoyen, pco = demo("citoyen.elkseur"), demo("resp.m1.elkseur")
    # Commune inconnue : refus ; sans photo : la photo est introuvable.
    assert create_signalement(client, citoyen, commune_id=999999).status_code == 404
    sid = create_signalement(client, citoyen, categorie="incendie_foret", description="Fumée au-dessus de la forêt.").json()["id"]
    assert client.get(f"/api/signalements/{sid}/photo", headers=auth(citoyen)).status_code == 404
    # Le PCO ouvre l'alerte : elle est marquée lue pour lui ; le citoyen d'une autre commune ne la voit pas.
    assert client.get(f"/api/signalements/{sid}", headers=auth(pco)).status_code == 200
    assert client.get(f"/api/signalements/{sid}", headers=auth(pco)).status_code == 200
    assert client.get(f"/api/signalements/{sid}", headers=auth(demo("citoyen.bejaia"))).status_code == 404
    # Règles du service : gravité de 1 à 4, décision réservée au PCO, identifiant inconnu.
    service, users = SignalementService(db), UserRepository(db)
    pco_user, pcf_user = users.get_by_email("resp.m1.elkseur@cadm.dz"), users.get_by_email("pcf.elkseur@cadm.dz")
    with pytest.raises(BusinessRuleError):
        service.confirmer(sid, pco_user, 9)
    with pytest.raises(PermissionDeniedError):
        service.confirmer(sid, pcf_user, 2)
    with pytest.raises(DomainError):
        service.get(999999)
    signalement = service.get(sid)
    assert service.can_see(signalement, pco_user) is True and service.can_see(signalement, users.get_by_email("resp.m2.elkseur@cadm.dz")) is False
    # Rejet motivé : le citoyen est informé ; une seconde décision est refusée.
    assert client.post(f"/api/signalements/{sid}/rejeter", headers=auth(pco), json={"motif": ""}).status_code == 400
    rejet = client.post(f"/api/signalements/{sid}/rejeter", headers=auth(pco), json={"nature": "bonne_foi", "motif": "Écobuage autorisé, sans danger."})
    assert rejet.status_code == 200 and rejet.json()["statut"] == "rejete"
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=auth(pco), json={"gravite": 2}).status_code == 409
