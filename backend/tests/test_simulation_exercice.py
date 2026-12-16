"""Tests IA4 : simulation d'entraînement jouée de bout en bout (suite de IA1).

Vérifie :
1. Validation humaine obligatoire avant lancement (scénario brouillon refusé).
2. Rattachement impossible à un plan réel (seul un plan marqué EXERCICE est accepté).
3. Parcours complet : lancement -> injection des événements -> réponses des utilisateurs -> clôture et bilan IA
   (note /20, délais, module oublié, ce qui a manqué, sources citées).
4. Mention EXERCICE visible partout et ZÉRO notification réelle envoyée dans la table `notifications`.
"""

from sqlalchemy import func, select

from app.modules.notifications.models import Notification
from app.modules.scenarios_exercice.models import ScenarioExercice
from tests.conftest import auth, evac_decl

APC, PC, PCF = "apc.elkseur", "resp.m1.elkseur", "pcf.elkseur"


def _creer_scenario(db, auteur_id: int, statut: str = "brouillon") -> ScenarioExercice:
    sc = ScenarioExercice(
        titre="[EXERCICE] Simulation crue Oued Soummam",
        type_risque="C2 - Inondation",
        territoire="El Kseur",
        niveau="commune",
        duree_heures=3,
        langue="fr",
        est_exercice=True,
        statut=statut,
        contenu={
            "titre": "[EXERCICE] Simulation crue Oued Soummam",
            "mention_exercice": "EXERCICE — SIMULATION UNIQUEMENT (AUCUNE ALERTE RÉELLE)",
            "objectif_pedagogique": "Tester la coordination ORSEC communale.",
            "deroule_minute": [
                {
                    "horaire": "T+00:00",
                    "phase": "Alerte",
                    "evenement": "Montée rapide des eaux de l'Oued Soummam.",
                    "modules_impliques": ["M1 - Secours", "M2 - Sécurité"],
                    "actions_a_jouer": ["Déployer équipes de reconnaissance", "Sécuriser les ponts"],
                    "resultat_attendu": "Dispositif initial déployé en moins de 15 min.",
                },
                {
                    "horaire": "T+00:30",
                    "phase": "Intervention",
                    "evenement": "Quartier riverain menacé par la crue.",
                    "modules_impliques": ["M1 - Secours", "M7 - Hébergement"],
                    "actions_a_jouer": ["Préparer centre d'hébergement"],
                    "resultat_attendu": "Hébergement prêt.",
                },
            ],
        },
        sources=["DecretN°19-59.pdf", "Loi n° 24-04"],
        cree_par_id=auteur_id,
    )
    db.add(sc)
    db.commit()
    db.refresh(sc)
    return sc


def test_simulation_exercice_complete_de_bout_en_bout_zero_notif_reelle(client, demo, db):
    token_apc = demo(APC)
    token_pc = demo(PC)
    token_pcf = demo(PCF)

    # Récupérer l'id de l'APC
    me_apc = client.get("/api/auth/me", headers=auth(token_apc)).json()
    sc = _creer_scenario(db, me_apc["id"], statut="brouillon")

    # 1. Impossible de lancer une simulation sur un scénario non validé par un humain.
    r_refus = client.post(
        f"/api/scenarios-exercice/{sc.id}/simuler",
        headers=auth(token_apc),
        json={"vitesse": "demo"},
    )
    assert r_refus.status_code == 409

    # 2. Validation humaine du scénario.
    r_val = client.post(
        f"/api/scenarios-exercice/{sc.id}/valider",
        headers=auth(token_apc),
        json={"approuver": True, "commentaire": "Validé pour exercice communal."},
    )
    assert r_val.status_code == 200

    # 3. Créer un plan EXERCICE et un plan RÉEL : seul le plan EXERCICE est accepté.
    plan_ex = client.post(
        "/api/plans",
        headers=auth(token_apc),
        json={"type_code": "C2", "motif": "Exercice annuel art. 47.", "exercice": True, **evac_decl("C2")},
    )
    assert plan_ex.status_code == 201, plan_ex.text
    plan_ex_id = plan_ex.json()["id"]

    # Compter les notifications réelles avant la simulation : il ne doit y en avoir AUCUNE de plus après !
    nb_notifs_avant = db.scalar(select(func.count()).select_from(Notification)) or 0

    # 4. Lancer la simulation sur le plan EXERCICE.
    r_sim = client.post(
        f"/api/scenarios-exercice/{sc.id}/simuler",
        headers=auth(token_apc),
        json={"plan_id": plan_ex_id, "vitesse": "demo"},
    )
    assert r_sim.status_code == 201, r_sim.text
    sim = r_sim.json()
    assert sim["est_exercice"] is True
    assert "EXERCICE" in sim["mention_exercice"]
    assert sim["notifications_reelles_envoyees"] == 0
    assert sim["evenements"][0]["statut"] == "envoye"
    assert sim["evenements"][1]["statut"] == "programme"

    # 5. Les utilisateurs répondent dans l'application (M1 répond, M2 et M7 oubliés).
    ev0_id = sim["evenements"][0]["id"]
    r_rep = client.post(
        f"/api/scenarios-exercice/simulations/{sim['id']}/evenements/{ev0_id}/repondre",
        headers=auth(token_pc),
        json={"module_code": "M1 - Secours", "action_realisee": "Équipes de reconnaissance engagées sur l'oued."},
    )
    assert r_rep.status_code == 200, r_rep.text
    assert len(r_rep.json()["evenements"][0]["reponses"]) == 1

    # 6. Injecter l'événement suivant (T+00:30) et répondre en PCF.
    r_next = client.post(
        f"/api/scenarios-exercice/simulations/{sim['id']}/injecter-suivant",
        headers=auth(token_apc),
    )
    assert r_next.status_code == 200, r_next.text
    assert r_next.json()["evenements"][1]["statut"] == "envoye"

    ev1_id = sim["evenements"][1]["id"]
    r_rep2 = client.post(
        f"/api/scenarios-exercice/simulations/{sim['id']}/evenements/{ev1_id}/repondre",
        headers=auth(token_pcf),
        json={"module_code": "M1 - Secours", "action_realisee": "Point de situation transmis au PCF."},
    )
    assert r_rep2.status_code == 200

    # 7. Clôturer et évaluer avec l'IA.
    r_fin = client.post(
        f"/api/scenarios-exercice/simulations/{sim['id']}/cloturer",
        headers=auth(token_apc),
    )
    assert r_fin.status_code == 200, r_fin.text
    fin = r_fin.json()
    assert fin["statut"] == "terminee"
    bilan = fin["bilan_ia"]
    assert bilan is not None
    assert bilan["est_exercice"] is True
    assert "EXERCICE" in bilan["mention_exercice"]
    assert bilan["notifications_reelles_envoyees"] == 0
    assert 0 <= bilan["note_sur_20"] <= 20
    # M2 et M7 n'ont pas répondu -> signalés comme modules oubliés !
    assert any("M2" in m for m in bilan["modules_oublies"])
    assert any("M7" in m for m in bilan["modules_oublies"])
    assert "DecretN°19-59.pdf" in bilan["sources"]

    # 8. VÉRIFICATION STRICTE : ZERO notification réelle ajoutée pendant toute la simulation !
    nb_notifs_apres = db.scalar(select(func.count()).select_from(Notification)) or 0
    assert nb_notifs_apres == nb_notifs_avant


def test_simulation_refuse_plan_reel(client, demo, db):
    token_apc = demo(APC)
    me_apc = client.get("/api/auth/me", headers=auth(token_apc)).json()
    sc = _creer_scenario(db, me_apc["id"], statut="valide")

    plan_reel = client.post(
        "/api/plans",
        headers=auth(token_apc),
        json={"type_code": "C2", "motif": "Vraie crue.", "exercice": False, **evac_decl("C2")},
    )
    assert plan_reel.status_code == 201
    r = client.post(
        f"/api/scenarios-exercice/{sc.id}/simuler",
        headers=auth(token_apc),
        json={"plan_id": plan_reel.json()["id"], "vitesse": "demo"},
    )
    assert r.status_code == 422


def test_droits_par_role_territoire_et_module(client, demo, db):
    """Autre commune : 404 partout ; agent : 403 ; un PCO ne répond que pour son module ; un scénario joué est gardé."""
    apc, voisin, pco = auth(demo(APC)), auth(demo("apc.bejaia")), auth(demo(PC))
    moi = client.get("/api/auth/me", headers=apc).json()
    sc = _creer_scenario(db, moi["id"], statut="valide")
    base = "/api/scenarios-exercice"

    assert client.get(base, headers=voisin).json() == []
    assert client.get(f"{base}/{sc.id}", headers=voisin).status_code == 404
    assert client.post(f"{base}/{sc.id}/simuler", headers=voisin, json={"vitesse": "demo"}).status_code == 404
    assert client.delete(f"{base}/{sc.id}", headers=voisin).status_code == 404

    sim = client.post(f"{base}/{sc.id}/simuler", headers=apc, json={"vitesse": "demo"}).json()
    url = f"{base}/simulations/{sim['id']}"
    reponse = f"{url}/evenements/{sim['evenements'][0]['id']}/repondre"
    assert client.get(f"{base}/simulations", headers=voisin).json() == []
    assert client.get(url, headers=voisin).status_code == 404
    assert client.post(f"{url}/cloturer", headers=voisin).status_code == 404
    assert client.post(reponse, headers=voisin, json={"module_code": "M1", "action_realisee": "Essai"}).status_code == 404

    agent = auth(demo("agent2.m1.elkseur"))
    assert client.get(f"{base}/simulations", headers=agent).status_code == 403
    assert client.post(reponse, headers=agent, json={"module_code": "M1", "action_realisee": "Essai"}).status_code == 403

    assert len(client.get(f"{base}/simulations", headers=pco).json()) == 1
    autre = client.post(reponse, headers=pco, json={"module_code": "M2 - Sécurité", "action_realisee": "Essai"})
    assert autre.status_code == 403
    assert client.post(reponse, headers=pco, json={"module_code": "M1", "action_realisee": "Essai"}).status_code == 200

    assert client.delete(f"{base}/{sc.id}", headers=apc).status_code == 409
    libre = _creer_scenario(db, moi["id"])
    assert client.delete(f"{base}/{libre.id}", headers=apc).status_code == 200


def test_simulation_de_la_wilaya_la_commune_repond_sans_piloter(client, demo, db):
    wali, apc = auth(demo("wali")), auth(demo(APC))
    sc = _creer_scenario(db, client.get("/api/auth/me", headers=wali).json()["id"], statut="valide")
    sim = client.post(f"/api/scenarios-exercice/{sc.id}/simuler", headers=wali, json={"vitesse": "demo"}).json()
    url = f"/api/scenarios-exercice/simulations/{sim['id']}"
    assert client.get(url, headers=apc).status_code == 200
    assert client.post(f"{url}/cloturer", headers=apc).status_code == 403
    assert client.post(f"{url}/injecter-suivant", headers=wali).status_code == 200
