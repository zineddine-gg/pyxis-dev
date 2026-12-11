"""OC-11 : la Protection civile confirme seule, les modules de l'intervention sont alertés, puis renforts et missions."""

import uuid

import pytest
from sqlalchemy import select

from app.core import database
from app.modules.interventions.models import MissionRenfort
from app.modules.organismes.models import Module, ModuleParType
from app.modules.organismes.repository import ModuleRepository
from app.modules.renforts.referentiel import par_code, suggestions
from app.modules.signalements.models import Routage, Signalement
from app.seed import TYPES, seed
from tests.conftest import auth, territoire_id
from tests.renfort_validation import demander_et_valider

FEU = [2, 3, 4, 7, 8, 10, 12, 13]  # case « Intervention » des feux de forêts, sans la Protection civile


def _signaler(client, demo, categorie="incendie_foret", **extra) -> int:
    citoyen = demo("citoyen.elkseur")
    res = client.post("/api/signalements", headers=auth(citoyen), data={
        "categorie": categorie, "description": "Le feu avance vers les maisons du village.",
        "commune_id": str(territoire_id(client, citoyen, "El Kseur")), "latitude": "36.68", "longitude": "4.85",
        "nombre_personnes": "3", **extra,
    })
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _alertes(client, demo, numero) -> list[int]:
    return [s["id"] for s in client.get("/api/module/alertes", headers=auth(demo(f"resp.m{numero}.elkseur"))).json()]


def _notifs(client, token) -> list[dict]:
    return client.get("/api/notifications", headers=auth(token)).json()


def _agent_id(client, token) -> int:
    return client.get("/api/auth/me", headers=auth(token)).json()["id"]


def _intervention(client, demo, **extra) -> tuple[int, int]:
    """Signalement confirmé et intervention lancée par la Protection civile d'El Kseur."""
    sid = _signaler(client, demo, **extra)
    pc = auth(demo("resp.m1.elkseur"))
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=pc, json={"gravite": 3}).status_code == 200
    res = client.post("/api/interventions", headers=pc,
                      json={"signalement_id": sid, "agents": [_agent_id(client, demo("agent.m1.elkseur"))]})
    assert res.status_code == 201, res.text
    return sid, res.json()["id"]


def _options(client, demo, iid) -> dict[int, dict]:
    res = client.get(f"/api/interventions/{iid}/renforts/options", headers=auth(demo("resp.m1.elkseur")))
    assert res.status_code == 200, res.text
    return {o["module"]["numero"]: o for o in res.json()["modules"]}


def _demander(client, demo, iid, modules: dict[int, list[dict]], compte="resp.m1.elkseur", **extra):
    """L1 : le PCO demande, le PCF de la Protection civile d'El Kseur valide (circuit testé dans
    test_circuit_renfort_pcf.py) ; la réponse est l'intervention relue, ses demandes transmises."""
    with database.new_session() as db:
        ids = {m.numero: m.id for m in db.scalars(select(Module))}
    return demander_et_valider(client, demo(compte), demo("pcf.elkseur"), iid, {
        "renforts": [{"module_id": ids[n], "missions": missions} for n, missions in modules.items()], **extra,
    })


# ------------------------------------------------------------------ 1. l'alerte


def test_only_civil_protection_receives_and_judges_the_report(client, demo):
    sid = _signaler(client, demo)
    assert _alertes(client, demo, 1) == [sid]
    for numero in FEU:
        assert _alertes(client, demo, numero) == [], numero
    # Fausse alerte : personne d'autre n'est dérangé.
    res = client.post(f"/api/signalements/{sid}/rejeter", headers=auth(demo("resp.m1.elkseur")), json={"motif": "Simple barbecue."})
    assert res.status_code == 200
    for numero in FEU:
        assert _alertes(client, demo, numero) == [], numero
        assert _notifs(client, demo(f"resp.m{numero}.elkseur")) == []


def test_confirming_alerts_exactly_the_modules_of_the_intervention_box(client, demo):
    sid = _signaler(client, demo)
    res = client.post(f"/api/signalements/{sid}/confirmer", headers=auth(demo("resp.m1.elkseur")), json={"gravite": 3})
    assert res.status_code == 200 and res.json()["modules_alertes"] == [1, *FEU]
    for numero in FEU:
        assert _alertes(client, demo, numero) == [sid], numero
        notif = _notifs(client, demo(f"resp.m{numero}.elkseur"))[0]
        assert notif["evenement"] == "ALERTE_CONFIRMEE" and notif["objet_id"] == sid
    for numero in (5, 6, 9, 11):  # absents de la case « Intervention » des feux de forêts
        assert _alertes(client, demo, numero) == [], numero
        assert _notifs(client, demo(f"resp.m{numero}.elkseur")) == []
    # Un module alerté ne peut ni confirmer ni rejeter à la place de la Protection civile.
    assert client.post(f"/api/signalements/{sid}/rejeter", headers=auth(demo("resp.m2.elkseur")), json={"motif": "Je pense que non."}).status_code == 403


def test_alerted_module_cannot_leave_alone(client, demo):
    sid, _ = _intervention(client, demo)
    m2 = demo("resp.m2.elkseur")
    res = client.post("/api/interventions", headers=auth(m2),
                      json={"signalement_id": sid, "agents": [_agent_id(client, demo("agent.m2.elkseur"))]})
    assert res.status_code == 409 and "renfort" in res.json()["detail"]


def test_corrected_type_decides_who_is_alerted(client, demo):
    """Le citoyen dit « inondation », c'est un feu : sans correction, les forêts (module 10) ne seraient pas alertées."""
    sid = _signaler(client, demo, categorie="inondation")
    pc = auth(demo("resp.m1.elkseur"))
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=pc, json={"gravite": 2, "categorie": "inconnu"}).status_code == 422
    res = client.post(f"/api/signalements/{sid}/confirmer", headers=pc, json={"gravite": 2, "categorie": "incendie_foret"})
    assert res.status_code == 200, res.text
    assert (res.json()["categorie"], res.json()["type_code"], res.json()["modules_alertes"]) == ("incendie_foret", "C4", [1, *FEU])
    assert _alertes(client, demo, 9) == []  # eau potable : prévue pour l'inondation, pas pour le feu


# ------------------------------------------------------------------ 2. les suggestions


def test_options_only_show_intervention_modules_with_their_suggestions(client, demo):
    _, iid = _intervention(client, demo)
    options = _options(client, demo, iid)
    assert sorted(options) == FEU
    police = [s["texte"] for s in options[2]["suggestions"]]
    assert "Fermez la route et déviez la circulation." in police
    assert "Interdisez l'accès au périmètre, sauf aux secours." in police
    # Propre au feu de forêt, en premier ; rien de ce qui concerne l'inondation.
    assert police[0] == "Dégagez la piste pour les camions de lutte contre le feu."
    assert not any("gués" in t for t in police)
    assert all(o["joignable"] and o["suggestions"] and o["derniere"] is None for o in options.values())
    # Réservé à la Protection civile.
    assert client.get(f"/api/interventions/{iid}/renforts/options", headers=auth(demo("resp.m2.elkseur"))).status_code in (403, 404)
    assert client.get(f"/api/interventions/{iid}/renforts/options", headers=auth(demo("directeur.m1"))).status_code == 403


@pytest.mark.parametrize("type_code", sorted(TYPES))
def test_every_intervention_module_has_suggestions_for_every_type(type_code):
    for numero in TYPES[type_code][2]:
        if numero == 1:
            continue
        liste = suggestions(numero, type_code)
        assert len(liste) >= 2, (type_code, numero)
        assert len({s.code for s in liste}) == len(liste)
        for s in liste:
            assert par_code(s.code) == s and len(s.texte) <= 90
            assert s.origine in ("dpc", "equipe") and ("«" in s.reference) == (s.origine == "dpc")


# ------------------------------------------------------------------ 3. la demande


def test_module_outside_the_intervention_cannot_be_asked(client, demo):
    _, iid = _intervention(client, demo)
    res = _demander(client, demo, iid, {9: [{"texte": "Apportez de l'eau."}]})
    assert res.status_code == 422 and "n'intervient pas" in res.json()["detail"]
    assert _demander(client, demo, iid, {1: [{"texte": "Renvoyez une équipe."}]}).status_code == 422
    # Rien n'est envoyé si un seul des modules demandés est refusé.
    res = _demander(client, demo, iid, {2: [{"texte": "Fermez la route."}], 9: [{"texte": "Apportez de l'eau."}]})
    assert res.status_code == 422
    assert client.get("/api/demandes-renfort/recus", headers=auth(demo("resp.m2.elkseur"))).json() == []


def test_several_modules_at_once_with_chosen_edited_and_free_missions(client, demo):
    sid, iid = _intervention(client, demo)
    route = next(s for s in _options(client, demo, iid)[2]["suggestions"] if s["texte"].startswith("Fermez la route"))
    res = _demander(
        client, demo, iid,
        {2: [{"code": route["code"], "texte": "Fermez la RN26 et déviez la circulation."}, {"texte": "Prévenez le village d'en bas."}],
         8: [{"code": "M8-C4-041", "texte": "Ouvrez une piste ou une tranchée coupe-feu."}]},
        urgence="immediat", perimetre_rayon_m=500, rdv_lat=36.69, rdv_lng=4.86, rdv_texte="Entrée de la piste",
    )
    assert res.status_code == 200, res.text
    appuis = {a["module"]["numero"]: a for a in res.json()["appuis"]}
    assert sorted(appuis) == [2, 8] and all(a["etat"] == "envoyee" for a in appuis.values())
    assert [(m["origine"], m["modifiee"]) for m in appuis[2]["missions"]] == [("dpc", True), ("libre", False)]
    assert [(m["origine"], m["modifiee"]) for m in appuis[8]["missions"]] == [("dpc", False)]

    recu = client.get("/api/demandes-renfort/recus", headers=auth(demo("resp.m2.elkseur"))).json()
    assert len(recu) == 1 and recu[0]["signalement"]["id"] == sid
    assert (recu[0]["urgence"], recu[0]["perimetre_rayon_m"], recu[0]["rdv_texte"]) == ("immediat", 500, "Entrée de la piste")
    notif = _notifs(client, demo("resp.m2.elkseur"))[0]
    assert notif["evenement"] == "RENFORT_IMMEDIAT" and "RN26" in notif["message"] and notif["objet_id"] == sid
    # L'autre module ne voit pas la demande de son voisin ; une deuxième demande attend la réponse à la première.
    assert client.get("/api/demandes-renfort/recus", headers=auth(demo("resp.m3.elkseur"))).json() == []
    assert _demander(client, demo, iid, {2: [{"texte": "Encore une mission."}]}).status_code == 409


def test_bad_requests_are_refused(client, demo):
    _, iid = _intervention(client, demo)
    assert _demander(client, demo, iid, {2: []}).status_code == 422
    assert _demander(client, demo, iid, {2: [{"texte": "   x "}]}).status_code == 422
    assert _demander(client, demo, iid, {2: [{"code": "M8-X-001", "texte": "Envoyez un engin."}]}).status_code == 422
    assert _demander(client, demo, iid, {2: [{"texte": "Fermez."}]}, perimetre_rayon_m=5).status_code == 422
    assert _demander(client, demo, iid, {2: [{"texte": "Fermez."}]}, rdv_lat=36.7).status_code == 422
    assert _demander(client, demo, iid, {2: [{"texte": "Fermez."}]}, urgence="demain").status_code == 422


def test_only_civil_protection_asks(client, demo):
    sid, iid = _intervention(client, demo)
    assert _demander(client, demo, iid, {2: [{"texte": "Fermez la route."}]}).status_code == 200
    rid = client.get("/api/demandes-renfort/recus", headers=auth(demo("resp.m2.elkseur"))).json()[0]["id"]
    agent = _agent_id(client, demo("agent.m2.elkseur"))
    recu = client.post(f"/api/demandes-renfort/{rid}/accepter", headers=auth(demo("resp.m2.elkseur")), json={"agents": [agent]}).json()
    # La police, engagée, ne peut pas demander un autre module à son tour.
    res = _demander(client, demo, recu["intervention_renfort_id"], {8: [{"texte": "Envoyez un engin."}]}, compte="resp.m2.elkseur")
    assert res.status_code == 403


# ------------------------------------------------------------------ 4. la réponse et les missions


def test_refusal_needs_a_reason_and_reaches_civil_protection(client, demo):
    _, iid = _intervention(client, demo)
    _demander(client, demo, iid, {2: [{"texte": "Fermez la route."}]})
    m2 = auth(demo("resp.m2.elkseur"))
    rid = client.get("/api/demandes-renfort/recus", headers=m2).json()[0]["id"]
    assert client.post(f"/api/demandes-renfort/{rid}/refuser", headers=m2, json={"motif": ""}).status_code == 400
    assert client.post(f"/api/demandes-renfort/{rid}/refuser", headers=auth(demo("resp.m3.elkseur")), json={"motif": "Non merci."}).status_code == 404
    assert client.post(f"/api/demandes-renfort/{rid}/accepter", headers=auth(demo("resp.m2.bejaia")), json={"agents": []}).status_code == 404
    res = client.post(f"/api/demandes-renfort/{rid}/refuser", headers=m2, json={"motif": "Tous nos agents sont sur un accident."})
    assert res.status_code == 200 and res.json()["etat"] == "refusee"
    assert client.post(f"/api/demandes-renfort/{rid}/accepter", headers=m2, json={"agents": []}).status_code == 409
    pc = demo("resp.m1.elkseur")
    notif = _notifs(client, pc)[0]
    assert notif["evenement"] == "RENFORT_REPONSE" and "accident" in notif["message"]
    appui = client.get(f"/api/interventions/{iid}", headers=auth(pc)).json()["appuis"][0]
    assert appui["motif_refus"] == "Tous nos agents sont sur un accident." and appui["repondu_par"]["telephone"]
    # Après un refus, la Protection civile peut redemander.
    assert _demander(client, demo, iid, {2: [{"texte": "Fermez la route dès que possible."}]}).status_code == 200


def test_agents_tick_missions_and_civil_protection_follows(client, demo):
    sid, iid = _intervention(client, demo)
    _demander(client, demo, iid, {2: [{"texte": "Fermez la route."}, {"texte": "Éloignez les curieux."}]})
    m2, agent = auth(demo("resp.m2.elkseur")), demo("agent.m2.elkseur")
    rid = client.get("/api/demandes-renfort/recus", headers=m2).json()[0]["id"]
    assert client.post(f"/api/demandes-renfort/{rid}/accepter", headers=m2, json={"agents": []}).status_code == 422  # personne d'envoyé
    res = client.post(f"/api/demandes-renfort/{rid}/accepter", headers=m2, json={"agents": [_agent_id(client, agent)]})
    assert res.status_code == 200 and res.json()["etat"] == "acceptee", res.text

    tache = client.get("/api/agents/moi/taches", headers=auth(agent)).json()[0]
    m_route, m_curieux = tache["renforts"][0]["missions"]
    url = f"/api/missions-renfort/{m_route['id']}"
    # Un agent d'un autre module ne touche pas aux missions de la police.
    assert client.patch(url, headers=auth(demo("agent.m1.elkseur")), json={"etat": "faite"}).status_code == 404
    assert client.patch(url, headers=m2, json={"etat": "faite"}).status_code == 403
    assert client.patch(url, headers=auth(agent), json={"etat": "en_cours"}).status_code == 200
    assert client.patch(url, headers=auth(agent), json={"etat": "faite"}).status_code == 200
    assert client.patch(url, headers=auth(agent), json={"etat": "en_cours"}).status_code == 409  # pas de retour en arrière

    # Hors ligne : même action envoyée deux fois, appliquée une seule.
    action = {"etat": "faite", "action_id": str(uuid.uuid4())}
    for _ in range(2):
        assert client.patch(f"/api/missions-renfort/{m_curieux['id']}", headers=auth(agent), json=action).status_code == 200

    pc = demo("resp.m1.elkseur")
    missions = client.get(f"/api/interventions/{iid}", headers=auth(pc)).json()["appuis"][0]["missions"]
    assert [m["etat"] for m in missions] == ["faite", "faite"] and all(m["agent"] and m["etat_le"] for m in missions)
    assert len([n for n in _notifs(client, pc) if n["evenement"] == "MISSION_FAITE"]) == 2


def test_second_request_completes_the_running_intervention(client, demo):
    """Le module déjà sur place reçoit d'autres missions : pas de deuxième intervention."""
    _, iid = _intervention(client, demo)
    _demander(client, demo, iid, {2: [{"texte": "Fermez la route."}]})
    m2, agent = auth(demo("resp.m2.elkseur")), demo("agent.m2.elkseur")
    premier = client.get("/api/demandes-renfort/recus", headers=m2).json()[0]["id"]
    client.post(f"/api/demandes-renfort/{premier}/accepter", headers=m2, json={"agents": [_agent_id(client, agent)]})
    assert _demander(client, demo, iid, {2: [{"texte": "Évacuez les maisons du haut."}]}).status_code == 200
    second = client.get("/api/demandes-renfort/recus", headers=m2).json()[0]["id"]
    res = client.post(f"/api/demandes-renfort/{second}/accepter", headers=m2, json={"agents": []})
    assert res.status_code == 200, res.text
    taches = client.get("/api/agents/moi/taches", headers=auth(agent)).json()
    assert len(taches) == 1 and [r["missions"][0]["texte"] for r in taches[0]["renforts"]] == ["Fermez la route.", "Évacuez les maisons du haut."]


# ------------------------------------------------------------------ 5. clôture, retour d'expérience, plan


def test_closing_keeps_feedback_and_cancels_unanswered_requests(client, demo):
    _, iid = _intervention(client, demo)
    _demander(client, demo, iid, {2: [{"code": "M2-X-002", "texte": "Fermez la route et déviez la circulation."}], 8: [{"texte": "Envoyez un engin."}]})
    m2, pc = auth(demo("resp.m2.elkseur")), auth(demo("resp.m1.elkseur"))
    rid = client.get("/api/demandes-renfort/recus", headers=m2).json()[0]["id"]
    client.post(f"/api/demandes-renfort/{rid}/accepter", headers=m2, json={"agents": [_agent_id(client, demo("agent.m2.elkseur"))]})
    missions = {a["module"]["numero"]: a["missions"] for a in client.get(f"/api/interventions/{iid}", headers=pc).json()["appuis"]}
    url = f"/api/interventions/{iid}/cloturer"
    assert client.post(url, headers=pc, json={"avis": [{"mission_id": 99999, "utile": True}]}).status_code == 422
    res = client.post(url, headers=pc, json={"avis": [{"mission_id": missions[2][0]["id"], "utile": True}], "commentaire": " Route fermée à temps. "})
    assert res.status_code == 200, res.text
    assert res.json()["retour_commentaire"] == "Route fermée à temps."
    appuis = {a["module"]["numero"]: a for a in res.json()["appuis"]}
    assert appuis[2]["missions"][0]["utile"] is True and appuis[8]["etat"] == "annulee"
    assert "annulé" in _notifs(client, demo("resp.m8.elkseur"))[0]["message"]
    rid8 = client.get("/api/demandes-renfort/recus", headers=auth(demo("resp.m8.elkseur"))).json()[0]["id"]
    assert client.post(f"/api/demandes-renfort/{rid8}/accepter", headers=auth(demo("resp.m8.elkseur")), json={"agents": []}).status_code == 409
    # Ce que l'apprentissage futur lira : code, modifiée, état, utile, et toutes les suggestions montrées.
    with database.new_session() as db:
        mission = db.scalar(select(MissionRenfort).where(MissionRenfort.code == "M2-X-002"))
        assert (mission.modifiee, mission.utile) == (False, True)
        assert "M2-C4-041" in mission.appui.suggestions_proposees


def test_closing_without_feedback_still_works(client, demo):
    _, iid = _intervention(client, demo)
    assert client.post(f"/api/interventions/{iid}/cloturer", headers=auth(demo("resp.m1.elkseur"))).status_code == 200


def test_reinforcements_continue_during_an_orsec_plan(client, demo):
    _, iid = _intervention(client, demo)
    plan = client.post("/api/plans", headers=auth(demo("apc.elkseur")), json={"type_code": "C4", "motif": "Le feu menace le village."})
    assert plan.status_code == 201, plan.text
    assert [m["numero"] for m in plan.json()["modules"]] == [1, *FEU]
    assert _demander(client, demo, iid, {12: [{"texte": "Tenez des bus prêts."}]}).status_code == 200


# ------------------------------------------------------------------ 6. table fixe et bases existantes


def test_admin_can_no_longer_change_the_modules(client, demo, admin_token):
    body = {"type_code": "C4", "etape": "urgence", "modules": [1]}
    assert client.put("/api/admin/modules-par-type", headers=auth(admin_token), json=body).status_code in (404, 405)
    assert client.get("/api/admin/modules-par-type", headers=auth(admin_token)).status_code == 404
    # Les consignes aux citoyens, elles, restent modifiables.
    assert client.patch("/api/admin/types/C4", headers=auth(admin_token), json={"consignes": "Éloignez-vous du feu."}).status_code == 200


def test_startup_restores_the_fixed_table(db):
    modules = ModuleRepository(db)
    db.add(ModuleParType(type_code="C4", module_id=modules.by_numero(5).id, etape="urgence"))
    db.add(ModuleParType(type_code="C4", module_id=modules.by_numero(1).id, etape="premier_envoi"))
    retiree = db.scalar(select(ModuleParType).where(ModuleParType.type_code == "C8", ModuleParType.etape == "urgence"))
    db.delete(retiree)
    db.commit()
    seed(db)
    seed(db)
    for code, (_, _, intervention, rehab) in TYPES.items():
        assert [m.numero for m in modules.modules_for(code, "urgence")] == intervention
        assert [m.numero for m in modules.modules_for(code, "rehabilitation")] == rehab
        assert intervention[0] == 1  # la Protection civile est dans toutes les interventions
    assert db.scalar(select(ModuleParType).where(ModuleParType.etape == "premier_envoi")) is None


def test_old_unverified_report_is_handed_over_to_civil_protection(client, demo):
    """Base d'avant l'OC-11 : une épidémie envoyée au seul module 3 serait restée bloquée."""
    sid = _signaler(client, demo, categorie="epidemie")
    with database.new_session() as db:
        sante = ModuleRepository(db).by_numero(3)
        for routage in db.scalars(select(Routage).where(Routage.signalement_id == sid)):
            db.delete(routage)
        db.add(Routage(signalement_id=sid, module_id=sante.id, destinataire_id=db.get(Signalement, sid).auteur_id, motif="premier_envoi"))
        db.commit()
    assert _alertes(client, demo, 1) == []
    with database.new_session() as db:
        seed(db)
        seed(db)
        assert len([r for r in db.scalars(select(Routage).where(Routage.signalement_id == sid)) if r.module.numero == 1]) == 1
    assert _alertes(client, demo, 1) == [sid]
