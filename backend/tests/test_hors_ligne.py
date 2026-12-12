"""Hors ligne, serveur (BF22, D7) : envois différés sans doublon, refus motivé, heure réelle et heure de réception
gardées au journal."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.modules.interventions.models import EnvoiDiffere
from app.modules.interventions.models import AffectationAgent
from app.modules.journal.models import Journal
from tests.conftest import EVAC_DECL, auth
from tests.levee import remettre_comptes_rendus
from tests.test_interventions_completes import _intervention


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _tache(client, demo, db, agent="agent.m1.elkseur"):
    """Une tâche affectée il y a une heure (l'agent a ensuite perdu le réseau)."""
    _, iid = _intervention(client, demo)
    tache = client.get("/api/agents/moi/taches", headers=auth(demo(agent))).json()[0]
    affectation = db.get(AffectationAgent, tache["id"])
    affectation.affecte_le = datetime.now(UTC) - timedelta(hours=1)
    db.commit()
    return iid, tache["id"]


def _journal(db, action: str, objet_id: int) -> list[Journal]:
    db.expire_all()
    return list(db.scalars(select(Journal).where(Journal.action == action, Journal.objet_id == objet_id)))


def test_deferred_send_keeps_real_time_and_is_applied_once(client, demo, db):
    iid, tid = _tache(client, demo, db)
    agent, pco = demo("agent.m1.elkseur"), demo("resp.m1.elkseur")
    action_id = str(uuid.uuid4())
    fait_le = datetime.now(UTC) - timedelta(minutes=20)
    # L'agent est passé « sur place » il y a 20 minutes, hors ligne ; l'envoi arrive maintenant.
    corps = {"etat": "sur_place", "action_id": action_id, "fait_le": _iso(fait_le)}
    res = client.patch(f"/api/affectations/{tid}", headers=auth(agent), json=corps)
    assert res.status_code == 200, res.text
    assert res.json()["etat"] == "sur_place"
    assert abs(datetime.fromisoformat(res.json()["etat_le"]).replace(tzinfo=UTC) - fait_le) < timedelta(seconds=1)
    # Le PCO voit l'heure réelle de l'action, pas l'heure de réception.
    vue_pco = client.get(f"/api/interventions/{iid}", headers=auth(pco)).json()["affectations"][0]
    assert vue_pco["etat"] == "sur_place" and vue_pco["etat_le"][:16] == res.json()["etat_le"][:16]
    # Journal : heure de réception (date) et heure réelle (fait_le), avec l'identifiant de l'action.
    [entree] = _journal(db, "TACHE_MAJ", tid)
    assert entree.details["action_id"] == action_id and entree.details["differe"] is True
    assert entree.details["fait_le"].startswith(fait_le.isoformat()[:16])
    assert entree.date.replace(tzinfo=UTC) - fait_le > timedelta(minutes=19)
    # Le même envoi rejoué (réseau coupé avant la réponse) ne refait rien : même réponse, une seule ligne au journal.
    encore = client.patch(f"/api/affectations/{tid}", headers=auth(agent), json=corps)
    assert encore.status_code == 200 and encore.json()["etat"] == "sur_place"
    assert len(_journal(db, "TACHE_MAJ", tid)) == 1
    trace = db.scalar(select(EnvoiDiffere).where(EnvoiDiffere.action_uuid == uuid.UUID(action_id)))
    assert trace.statut == "INTEGRE" and trace.type_action == "CHANGEMENT_ETAT_TACHE" and trace.est_doublon is True
    assert trace.intervention_id is not None and trace.date_reception_serveur is not None


def test_deferred_sends_are_applied_in_order_with_their_own_times(client, demo, db):
    _, tid = _tache(client, demo, db)
    agent = demo("agent.m1.elkseur")
    t0 = datetime.now(UTC) - timedelta(minutes=30)
    envois = [
        {"etat": "en_route", "fait_le": _iso(t0)},
        {"etat": "sur_place", "fait_le": _iso(t0 + timedelta(minutes=10))},
        {"compte_rendu": "Deux foyers éteints, une maison protégée.", "fait_le": _iso(t0 + timedelta(minutes=25))},
    ]
    for corps in envois:
        res = client.patch(f"/api/affectations/{tid}", headers=auth(agent), json={**corps, "action_id": str(uuid.uuid4())})
        assert res.status_code == 200, res.text
    tache = res.json()
    assert tache["etat"] == "sur_place" and tache["compte_rendu"].startswith("Deux foyers")
    heures = [e.details["fait_le"][11:16] for e in _journal(db, "TACHE_MAJ", tid)]
    assert heures == [_iso(t0 + timedelta(minutes=m))[11:16] for m in (0, 10, 25)]


def test_report_after_closure_is_refused_with_a_reason_and_the_refusal_is_kept(client, demo, db):
    iid, tid = _tache(client, demo, db)
    agent, pco = demo("agent.m1.elkseur"), demo("resp.m1.elkseur")
    # Pendant la coupure du réseau de l'agent, le PCO clôt l'intervention.
    assert client.post(f"/api/interventions/{iid}/cloturer", headers=auth(pco)).status_code == 200
    action_id = str(uuid.uuid4())
    corps = {"compte_rendu": "Feu éteint, rien à signaler.", "action_id": action_id,
             "fait_le": _iso(datetime.now(UTC) - timedelta(minutes=2))}
    refus = client.patch(f"/api/affectations/{tid}", headers=auth(agent), json=corps)
    assert refus.status_code == 409 and "close" in refus.json()["detail"] and f"INT-{iid:04d}" in refus.json()["detail"]
    # Rejoué : même refus, même motif ; rien n'est écrit au journal.
    encore = client.patch(f"/api/affectations/{tid}", headers=auth(agent), json=corps)
    assert (encore.status_code, encore.json()["detail"]) == (409, refus.json()["detail"])
    db.expire_all()
    trace = db.scalar(select(EnvoiDiffere).where(EnvoiDiffere.action_uuid == uuid.UUID(action_id)))
    assert trace.statut == "REFUSE" and trace.payload_json["code"] == 409 and "close" in trace.motif_refus
    assert trace.type_action == "DEPOT_COMPTE_RENDU"
    assert [e.details.get("etat") for e in _journal(db, "TACHE_MAJ", tid)] == []
    # Changement d'état et alerte au PCO : même motif « intervention close ».
    etat = client.patch(f"/api/affectations/{tid}", headers=auth(agent), json={"etat": "sur_place"})
    assert etat.status_code == 409 and "close" in etat.json()["detail"]
    alerte = client.post(f"/api/affectations/{tid}/alerte", headers=auth(agent), json={"niveau": "tres_grave", "message": "Reprise du feu."})
    assert alerte.status_code == 409 and "close" in alerte.json()["detail"]


def test_phone_clock_errors_never_refuse_an_action_and_are_corrected(client, demo, db):
    """L'horloge du téléphone n'est jamais une raison de refuser (une alerte au PCO doit toujours passer) : l'heure est
    corrigée du décalage mesuré à l'envoi, puis bornée entre l'affectation et la réception."""
    iid, tid = _tache(client, demo, db)
    agent, pco = demo("agent.m1.elkseur"), demo("resp.m1.elkseur")
    url = f"/api/affectations/{tid}"
    maintenant = datetime.now(UTC)
    # Téléphone en avance de 7 minutes, alerte envoyée en ligne (sans heure du téléphone) : acceptée, PCO prévenu.
    ok = client.post(f"{url}/alerte", headers=auth(agent), json={"niveau": "hors_controle", "message": "Le feu gagne.",
                                                                  "action_id": str(uuid.uuid4())})
    assert ok.status_code == 200
    assert "hors ligne" not in next(n for n in client.get("/api/notifications", headers=auth(pco)).json()
                                    if n["evenement"] == "ALERTE_TERRAIN")["message"]
    # Action faite hors ligne il y a 20 min, téléphone en retard de 10 min : heure corrigée à « il y a 20 min ».
    retard = timedelta(minutes=10)
    res = client.patch(url, headers=auth(agent), json={
        "etat": "en_route", "action_id": str(uuid.uuid4()),
        "fait_le": _iso(maintenant - timedelta(minutes=20) - retard), "envoye_le": _iso(datetime.now(UTC) - retard)})
    assert res.status_code == 200
    reelle = datetime.fromisoformat(res.json()["etat_le"])
    assert abs(reelle - (maintenant - timedelta(minutes=20))) < timedelta(seconds=5)
    [entree] = [e for e in _journal(db, "TACHE_MAJ", tid) if e.details.get("etat") == "en_route"]
    assert entree.details["differe"] is True and abs(entree.details["decalage_horloge_s"] - 600) <= 5
    # Heure dans le futur (horloge en avance, sans heure d'envoi) : bornée à la réception, acceptée.
    futur = client.patch(url, headers=auth(agent), json={"etat": "sur_place", "action_id": str(uuid.uuid4()),
                                                          "fait_le": _iso(datetime.now(UTC) + timedelta(hours=2))})
    assert futur.status_code == 200 and datetime.fromisoformat(futur.json()["etat_le"]) <= datetime.now(UTC)
    # Heure antérieure à l'affectation : bornée à l'affectation.
    assert client.post(f"/api/interventions/{iid}/agents", headers=auth(pco),
                       json={"agents": [client.get("/api/auth/me", headers=auth(demo("agent2.m1.elkseur"))).json()["id"]]}).status_code == 200
    tache2 = client.get("/api/agents/moi/taches", headers=auth(demo("agent2.m1.elkseur"))).json()[0]
    avant = client.patch(f"/api/affectations/{tache2['id']}", headers=auth(demo("agent2.m1.elkseur")),
                         json={"etat": "en_route", "action_id": str(uuid.uuid4()), "fait_le": _iso(datetime.now(UTC) - timedelta(hours=3))})
    assert avant.status_code == 200
    assert datetime.fromisoformat(avant.json()["etat_le"]) >= datetime.fromisoformat(tache2["affecte_le"])
    # Seul refus : une action vieille de plus de 48 heures.
    ancien = client.patch(url, headers=auth(agent), json={"compte_rendu": "Très ancien.", "action_id": str(uuid.uuid4()),
                                                          "fait_le": _iso(datetime.now(UTC) - timedelta(days=3))})
    assert ancien.status_code == 422 and "48 heures" in ancien.json()["detail"]


def test_reused_identifiers_are_refused(client, demo, db):
    _, tid = _tache(client, demo, db)
    agent = demo("agent.m1.elkseur")
    url = f"/api/affectations/{tid}"
    assert client.patch(url, headers=auth(agent), json={"etat": "en_route", "action_id": "x" * 36}).status_code == 422
    # Un identifiant déjà utilisé ne sert pas pour une autre action, ni pour un autre agent.
    action_id = str(uuid.uuid4())
    assert client.patch(url, headers=auth(agent), json={"etat": "en_route", "action_id": action_id}).status_code == 200
    autre = client.post(f"{url}/alerte", headers=auth(agent), json={"niveau": "tres_grave", "message": "Le feu gagne.", "action_id": action_id})
    assert autre.status_code == 409 and "déjà utilisé" in autre.json()["detail"]
    assert client.patch(url, headers=auth(demo("agent2.m1.elkseur")), json={"etat": "sur_place", "action_id": action_id}).status_code == 409


def test_deferred_field_alert_keeps_real_time(client, demo, db):
    _, tid = _tache(client, demo, db)
    agent = demo("agent.m1.elkseur")
    fait_le = datetime.now(UTC) - timedelta(minutes=8)
    corps = {"niveau": "hors_controle", "message": "Le feu gagne les maisons.", "action_id": str(uuid.uuid4()), "fait_le": _iso(fait_le)}
    res = client.post(f"/api/affectations/{tid}/alerte", headers=auth(agent), json=corps)
    assert res.status_code == 200, res.text
    assert abs(datetime.fromisoformat(res.json()["alerte"]["le"]).replace(tzinfo=UTC) - fait_le) < timedelta(seconds=1)
    assert client.post(f"/api/affectations/{tid}/alerte", headers=auth(agent), json=corps).status_code == 200
    # Une seule alerte au journal et une seule notification au PCO, qui sait qu'elle a été faite hors ligne.
    assert len(_journal(db, "ALERTE_TERRAIN", tid)) == 1
    notifs = [n for n in client.get("/api/notifications", headers=auth(demo("resp.m1.elkseur"))).json() if n["evenement"] == "ALERTE_TERRAIN"]
    assert len(notifs) == 1 and "hors ligne" in notifs[0]["message"]


def test_answer_to_a_call_after_the_plan_is_lifted_is_refused(client, demo, db):
    apc = demo("apc.elkseur")
    plan = client.post("/api/plans", headers=auth(apc), json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Feux de forêt sur Djebel Arbalou."})
    assert plan.status_code == 201, plan.text
    agent3, agent7 = demo("agent.m3.elkseur"), demo("agent.m7.elkseur")
    appel3 = client.get("/api/agents/moi/appels", headers=auth(agent3)).json()[0]
    appel7 = client.get("/api/agents/moi/appels", headers=auth(agent7)).json()[0]
    # Réponse faite hors ligne, envoyée plus tard, puis rejouée : une seule confirmation, à l'heure réelle.
    fait_le = datetime.now(UTC) - timedelta(minutes=1)
    corps = {"action_id": str(uuid.uuid4()), "fait_le": _iso(fait_le)}
    ok = client.post(f"/api/participations/{appel3['id']}/confirmer", headers=auth(agent3), json=corps)
    assert ok.status_code == 200 and ok.json()["etat"] == "confirme"
    assert client.post(f"/api/participations/{appel3['id']}/confirmer", headers=auth(agent3), json=corps).status_code == 200
    assert len(_journal(db, "PARTICIPATION_CONFIRME", appel3["id"])) == 1
    # Sans corps (écran en ligne d'avant le sprint 4), la réponse marche toujours.
    assert client.post(f"/api/participations/{appel3['id']}/confirmer", headers=auth(agent3)).status_code == 409
    # Le plan est levé pendant que l'agent du module 7 était hors ligne : sa réponse est refusée avec le motif.
    assert client.post(f"/api/plans/{plan.json()['id']}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 200
    remettre_comptes_rendus(plan.json()["id"])
    assert client.post(f"/api/plans/{plan.json()['id']}/lever", headers=auth(apc), json={"motif": "Feu éteint."}).status_code == 200
    refus = client.post(f"/api/participations/{appel7['id']}/indisponible", headers=auth(agent7), json={"action_id": str(uuid.uuid4())})
    assert refus.status_code == 409 and "levé" in refus.json()["detail"]


def test_concurrent_duplicate_gets_the_winner_answer_not_a_refusal(client, demo, db, monkeypatch):
    """Deux envois du même identifiant en même temps : le second a lu « pas de trace » avant que le premier valide.
    Il doit recevoir la réponse du premier (accepté), pas un refus « déjà répondu »."""
    from app.modules.hors_ligne.service import HorsLigneService

    apc = demo("apc.elkseur")
    assert client.post("/api/plans", headers=auth(apc), json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Feux de forêt."}).status_code == 201
    agent = demo("agent.m3.elkseur")
    appel = client.get("/api/agents/moi/appels", headers=auth(agent)).json()[0]
    corps = {"action_id": str(uuid.uuid4())}
    assert client.post(f"/api/participations/{appel['id']}/confirmer", headers=auth(agent), json=corps).status_code == 200
    vraie = HorsLigneService._trace
    appels = {"n": 0}

    def trace_en_retard(self, action_id):
        appels["n"] += 1
        return None if appels["n"] == 1 else vraie(self, action_id)

    monkeypatch.setattr(HorsLigneService, "_trace", trace_en_retard)
    double = client.post(f"/api/participations/{appel['id']}/confirmer", headers=auth(agent), json=corps)
    assert double.status_code == 200 and double.json()["etat"] == "confirme"


def test_closure_time_is_the_end_time_of_the_tasks(client, demo, db):
    iid, tid = _tache(client, demo, db)
    agent, pco = demo("agent.m1.elkseur"), demo("resp.m1.elkseur")
    assert client.patch(f"/api/affectations/{tid}", headers=auth(agent), json={"etat": "sur_place"}).status_code == 200
    fin = client.post(f"/api/interventions/{iid}/cloturer", headers=auth(pco)).json()
    a = fin["affectations"][0]
    assert a["etat"] == "termine" and a["etat_le"][:19] == fin["fin"][:19]
