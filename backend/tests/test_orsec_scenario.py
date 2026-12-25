"""Test de recette de l'OC-04 (section 10) : du signalement d'un incendie de forêt au plan de wilaya, puis
réhabilitation, levée et exercice. Tout passe par l'API, avec les comptes de démonstration."""

from datetime import UTC, datetime, timedelta

from app.core import database
from app.modules.plans.demandes import DemandeService
from app.modules.plans.repository import PlanRepository
from tests.conftest import EVAC_DECL, auth, create_signalement, territoire_id
from tests.levee import remettre_comptes_rendus


def test_acceptance_scenario(client, demo):
    def notifs(name):
        return client.get("/api/notifications", headers=auth(demo(name)), params={"limit": 100}).json()

    def events(name):
        return [n["evenement"] for n in notifs(name)]

    def chaine_hors_controle(lettre):
        """Signalement → PCO : confirmation, intervention avec 2 agents → l'agent alerte son PCO → le PCO déclare
        hors de contrôle et prévient le PCF → le PCF demande le plan au président de l'APC."""
        citoyen = demo("citoyen.a")
        commune = territoire_id(client, citoyen, f"Commune {lettre} (test)")
        sig = create_signalement(client, citoyen, categorie="incendie_foret", commune_id=str(commune),
                                 description="Feu de forêt au-dessus du village, il progresse vite.")
        assert sig.status_code == 201, sig.text
        sid = sig.json()["id"]
        resp = demo(f"resp.m1.{lettre.lower()}")
        assert client.post(f"/api/signalements/{sid}/confirmer", headers=auth(resp), json={"gravite": 3}).status_code == 200
        agents = [a["id"] for a in client.get("/api/module/agents", headers=auth(resp)).json() if a["disponible"]]
        assert len(agents) == 2
        inter = client.post("/api/interventions", headers=auth(resp), json={"signalement_id": sid, "agents": agents})
        assert inter.status_code == 201, inter.text
        assert len(inter.json()["affectations"]) == 2
        iid = inter.json()["id"]
        agent = demo(f"agent1.m1.{lettre.lower()}")
        tache = client.get("/api/agents/moi/taches", headers=auth(agent)).json()[0]
        radio = client.post(f"/api/affectations/{tache['id']}/alerte", headers=auth(agent),
                            json={"niveau": "hors_controle", "message": "Le feu gagne les habitations."})
        assert radio.status_code == 200, radio.text
        assert "ALERTE_TERRAIN" in events(f"resp.m1.{lettre.lower()}")
        hc = client.post(f"/api/interventions/{iid}/hors-controle", headers=auth(resp),
                         json={"motif": "Le feu gagne les habitations, nos moyens ne suffisent plus."})
        assert hc.status_code == 200, hc.text
        assert hc.json()["demande"] is None and "HORS_CONTROLE" in events("directeur.m1")
        assert not [e for e in events(f"apc.{lettre.lower()}") if e == "DEMANDE_DECLENCHEMENT"]
        demande = client.post(f"/api/interventions/{iid}/demande-plan", headers=auth(demo("directeur.m1")),
                              json={"motif": "Le PCO est dépassé : déclenchement du plan communal nécessaire."})
        assert demande.status_code == 200, demande.text
        return sid, demande.json()["demande"]

    def accepter(name, demande_id):
        res = client.post(f"/api/demandes/{demande_id}/traiter", headers=auth(demo(name)), json={"accepter": True, "evacuation": EVAC_DECL})
        assert res.status_code == 200, res.text
        return res.json()["plan"]

    def alertes(name):
        return {a["territoire"]["nom"] for a in client.get("/api/alertes-territoires", headers=auth(demo(name))).json()}

    # 1. Un citoyen signale un incendie de forêt dans la commune A : seuls les modules 1 et 10 de A sont alertés.
    citoyen = demo("citoyen.a")
    commune_a = territoire_id(client, citoyen, "Commune A (test)")
    # Avec une position : le feu suivant, sans position, garde sa propre carte (regroupement du 25/12).
    first = create_signalement(client, citoyen, categorie="incendie_foret", commune_id=str(commune_a),
                               latitude="36.60", longitude="4.85",
                               description="Feu de forêt au-dessus du village, il progresse vite.")
    assert first.status_code == 201
    assert "NOUVEAU_SIGNALEMENT" in events("resp.m1.a") and events("resp.m10.a") == []  # Protection civile seule (OC-11)
    assert events("resp.m2.a") == []
    for autorite in ("apc.a", "wali", "ministre"):
        assert notifs(autorite) == [], autorite

    # 2-3. Le PCO confirme et envoie 2 agents ; l'agent l'alerte, il prévient le PCF, qui saisit le président de l'APC.
    _, demande_a = chaine_hors_controle("A")
    assert demande_a["etat"] == "en_attente" and demande_a["territoire"]["nom"] == "Commune A (test)"
    assert events("apc.a") == ["DEMANDE_DECLENCHEMENT"]
    assert events("wali") == [] and events("ministre") == []
    # Sans réponse après le délai, la demande est relancée.
    with database.new_session() as db:
        relancees = DemandeService(db).relancer(datetime.now(UTC) + timedelta(minutes=16))
    assert [d.id for d in relancees] == [demande_a["id"]]
    assert "RELANCE_DEMANDE" in events("apc.a")

    # 4. Le président de l'APC de A accepte : plan communal, 12 modules (tous sauf le 5), agents appelés,
    #    B et E en alerte (présidents notifiés), Béjaïa en alerte (wali notifié).
    plan_a = accepter("apc.a", demande_a["id"])
    assert plan_a["niveau"] == "commune" and plan_a["phase"] == "urgence"
    assert [m["numero"] for m in plan_a["modules"]] == [1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13]  # fiche 02 du canevas, feux de forêts
    appels = client.get("/api/agents/moi/appels", headers=auth(demo("agent1.m1.a"))).json()
    assert [a["etat"] for a in appels] == ["appele"]
    assert client.post(f"/api/participations/{appels[0]['id']}/confirmer", headers=auth(demo("agent1.m1.a"))).json()["etat"] == "confirme"
    effectifs = client.get(f"/api/plans/{plan_a['id']}/effectifs", headers=auth(demo("apc.a"))).json()
    assert effectifs["total_appeles"] == 8 and effectifs["total_confirmes"] == 1
    assert "MISE_EN_ALERTE" in events("apc.b") and "MISE_EN_ALERTE" in events("apc.e")
    assert events("apc.c") == []
    assert "MISE_EN_ALERTE" in events("wali")
    assert alertes("wali") == {"Commune B (test)", "Commune E (test)", "Béjaïa"}
    assert "CONSIGNES" in events("citoyen.a")
    situation = client.get("/api/situation", headers=auth(citoyen)).json()
    assert situation["plan"]["id"] == plan_a["id"] and situation["consignes"]
    publique = client.get("/api/situation/publique").json()
    assert [p["plan"]["id"] for p in publique["plans"]] == [plan_a["id"]]
    assert {a["territoire"]["nom"] for a in publique["alertes"]} == {"Commune B (test)", "Commune E (test)", "Béjaïa"}

    # 5. Second signalement dans B : même chaîne, plan communal de B. Aucune proposition automatique
    #    (décret n° 19-59) : le maire de B, à court de moyens, demande lui-même le plan de wilaya.
    _, demande_b = chaine_hors_controle("B")
    plan_b = accepter("apc.b", demande_b["id"])
    assert plan_b["territoire"]["nom"] == "Commune B (test)"
    assert "PROPOSITION_ESCALADE" not in events("wali")
    assert [d for d in client.get("/api/demandes", headers=auth(demo("wali"))).json() if d["etat"] == "en_attente"] == []
    res = client.post("/api/demandes", headers=auth(demo("apc.b")), json={"motif": "Moyens communaux insuffisants."})
    assert res.status_code == 201, res.text
    proposition = res.json()
    assert proposition["origine"] == "demande_apc" and proposition["niveau"] == "wilaya"

    # 6. Le wali déclenche le plan de wilaya : il englobe A et B, les 5 wilayas limitrophes passent en alerte,
    #    le ministre est informé ; le niveau national ne passe pas en alerte pour un seul plan de wilaya.
    plan_w = accepter("wali", proposition["id"])
    assert plan_w["niveau"] == "wilaya"
    assert {p["id"] for p in plan_w["plans_englobes"]} == {plan_a["id"], plan_b["id"]}
    for pid in (plan_a["id"], plan_b["id"]):
        assert client.get(f"/api/plans/{pid}", headers=auth(demo("wali"))).json()["plan_englobant"]["id"] == plan_w["id"]
    limitrophes = {"Tizi Ouzou", "Bouira", "Bordj Bou Arréridj", "Sétif", "Jijel"}
    assert limitrophes <= alertes("ministre")
    assert "PLAN_DECLENCHE" in events("ministre") and "MISE_EN_ALERTE" not in events("ministre")
    assert "MISE_EN_ALERTE" in events("wali.15")

    # 7. Le wali passe en réhabilitation : modules 1, 2, 3, 8 et 10 libérés (C4). Chaque maire décide pour son
    #    plan communal : ils reçoivent une proposition, et le passage du plan de A libère ses agents.
    rehab = client.post(f"/api/plans/{plan_w['id']}/phase", headers=auth(demo("wali")), json={"phase": "rehabilitation"})
    assert rehab.status_code == 200, rehab.text
    liberes = {m["numero"] for m in rehab.json()["modules"] if m["libere_le"]}
    assert liberes == {1, 2, 3, 8, 10}  # fiche 02 du canevas : modules sans mission au relèvement de C4
    assert client.get(f"/api/plans/{plan_a['id']}", headers=auth(demo("apc.a"))).json()["phase"] == "urgence"
    assert "CHANGEMENT_PHASE" in events("apc.a") and "CHANGEMENT_PHASE" in events("apc.b")
    assert client.get("/api/agents/moi/appels", headers=auth(demo("agent1.m1.a"))).json()[0]["etat"] == "confirme"
    rehab_a = client.post(f"/api/plans/{plan_a['id']}/phase", headers=auth(demo("apc.a")), json={"phase": "rehabilitation"})
    assert rehab_a.status_code == 200, rehab_a.text
    assert {m["numero"] for m in rehab_a.json()["modules"] if m["libere_le"]} == {1, 2, 3, 8, 10}
    assert client.get("/api/agents/moi/appels", headers=auth(demo("agent1.m1.a"))).json()[0]["etat"] == "libere"
    assert "LIBERATION" in events("agent2.m10.a")

    # 8. Le wali lève le plan : alertes des wilayas limitrophes levées, proposition de levée aux APC de A et B.
    remettre_comptes_rendus(plan_w["id"])  # la levée exige les comptes rendus des deux phases
    leve = client.post(f"/api/plans/{plan_w['id']}/lever", headers=auth(demo("wali")), json={"motif": "Feux maîtrisés."})
    assert leve.status_code == 200 and leve.json()["etat"] == "leve"
    assert not (limitrophes & alertes("ministre"))
    assert "PROPOSITION_LEVEE" in events("apc.a") and "PROPOSITION_LEVEE" in events("apc.b")
    # Rapport de levée adressé au ministre (art. 48), consultable aussi par le wali qui l'a établi.
    assert "RAPPORT_LEVEE" in events("ministre")
    rapports = client.get("/api/rapports", headers=auth(demo("ministre"))).json()
    assert [r["plan_id"] for r in rapports] == [plan_w["id"]]
    assert rapports[0]["destinataire"] == "Ministre de l'Intérieur"
    assert [r["id"] for r in client.get("/api/rapports", headers=auth(demo("wali"))).json()] == [rapports[0]["id"]]
    assert {p["territoire"]["nom"] for p in client.get("/api/plans/actifs", headers=auth(demo("wali"))).json()} == {
        "Commune A (test)", "Commune B (test)"
    }

    # 9. Le même déclenchement en exercice ne change aucun indicateur réel.
    with database.new_session() as db:
        reels_avant = len(PlanRepository(db).actives(exercice=False))
    statuts_avant = [s["statut"] for s in client.get("/api/signalements/mes", headers=auth(citoyen)).json()]
    exo = client.post("/api/plans", headers=auth(demo("apc.d")),
                      json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Exercice feux de forêts.", "exercice": True})
    assert exo.status_code == 201 and exo.json()["exercice"] is True
    assert notifs("apc.c")[0]["message"].startswith("[EXERCICE] ")
    assert exo.json()["id"] not in [p["plan"]["id"] for p in client.get("/api/situation/publique").json()["plans"]]
    with database.new_session() as db:
        assert len(PlanRepository(db).actives(exercice=False)) == reels_avant
    assert [s["statut"] for s in client.get("/api/signalements/mes", headers=auth(citoyen)).json()] == statuts_avant
