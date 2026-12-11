"""OC-12 C3 (D29) : motifs prédéfinis du changement d'état d'une zone et missions de surveillance des agents.

Le PCO de la Protection civile ou du module 2 du territoire envoie des agents disponibles de son module et de son
territoire sur une zone surveillée ou interdite, avec une mission prédéfinie et une consigne ; l'agent la voit dans
« Mes tâches », la passe en cours puis faite et envoie des comptes rendus (constat prédéfini, précision dictée)."""

import importlib.util
from pathlib import Path

from sqlalchemy import create_engine, inspect, select, text

from app.core import database
from app.core.database import Base
from app.modules.journal.models import Journal
from app.modules.risques.models import MissionZone
from tests.conftest import auth

URL = "/api/zones-risque"
PC, PCF_PC, M2, PCF_M2 = "resp.m1.elkseur", "pcf.elkseur", "resp.m2.elkseur", "pcf.m2.elkseur"
BERCHICHE = "Cité des Martyrs (Berchiche)"


def _zone(client, demo) -> int:
    zones = client.get(URL, headers=auth(demo("wali"))).json()
    return next(z["id"] for z in zones if z["libelle"] == BERCHICHE and z["territoire"] == "El Kseur")


def _etat(client, demo, zid, etat, motif_code="autre", precision="Crue annoncée pour la nuit.", compte=PC):
    actuel = client.get(f"{URL}/{zid}/surveillance", headers=auth(demo(PC))).json()["etat"]
    data = {"etat": etat, "motif_code": motif_code, "precision": precision, "etat_actuel": actuel}
    # Retour du test du 06/12 : le module 2 ferme l'accès (avec ses mesures) et le rouvre.
    if "interdite" in (etat, actuel) and compte == PC:
        compte = "resp.m2.elkseur"
        if etat == "interdite":
            data["mesures"] = ["barrages_acces"]
    return client.post(f"{URL}/{zid}/surveillance", headers=auth(demo(compte)), json=data)


def _ids(client, demo, *emails) -> list[int]:
    ids = []
    for email in emails:
        me = client.get("/api/auth/me", headers=auth(demo(email)))
        assert me.status_code == 200, me.text
        ids.append(me.json()["id"])
    return ids


def _envoyer(client, demo, zid, agents, code="surveiller", consigne="Passez toutes les heures près de l'oued.",
             compte=PC):
    return client.post(f"{URL}/{zid}/missions", headers=auth(demo(compte)),
                       json={"code": code, "agents": agents, "consigne": consigne})


def _maj(client, demo, mid, compte, **data):
    return client.patch(f"/api/missions-zone/{mid}", headers=auth(demo(compte)), json=data)


def _notifs(client, token, evenement) -> list[dict]:
    rows = client.get("/api/notifications", headers=auth(token)).json()
    return [n for n in rows if n["evenement"] == evenement]


def _journal(action: str) -> list[Journal]:
    with database.new_session() as db:
        return list(db.scalars(select(Journal).where(Journal.action == action).order_by(Journal.id)))


# ------------------------------------------------------------------ motifs prédéfinis


def test_the_state_change_takes_a_predefined_reason_allowed_for_the_new_state(client, demo):
    zid = _zone(client, demo)
    # Motif prédéfini seul : le texte est son libellé.
    res = _etat(client, demo, zid, "surveillee", "vigilance_meteo", "")
    assert res.status_code == 200, res.text
    body = res.json()
    assert (body["motif"], body["motif_code"], body["precision"]) == ("Vigilance ou bulletin météo spécial", "vigilance_meteo", None)
    # Motif d'un autre état : refusé ; « autre » sans précision : refusé.
    assert _etat(client, demo, zid, "interdite", "danger_ecarte", "").status_code == 422
    assert _etat(client, demo, zid, "interdite", "autre", "  ").status_code == 400
    res = _etat(client, demo, zid, "interdite", "danger_immediat", "Berges effondrées près du pont.")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["motif"] == "Danger immédiat pour les personnes : Berges effondrées près du pont."
    assert [(h["motif_code"], h["precision"]) for h in body["historique"]] == [
        ("danger_immediat", "Berges effondrées près du pont."), ("vigilance_meteo", None)]
    # La liste porte aussi le motif prédéfini (l'écran le traduit).
    liste = client.get(f"{URL}/surveillance", headers=auth(demo(PC))).json()
    assert [(z["motif_code"], z["precision"]) for z in liste if z["zone_id"] == zid] == [
        ("danger_immediat", "Berges effondrées près du pont.")]
    assert [e.details["motif_code"] for e in _journal("ZONE_ETAT_MODIFIE")] == ["vigilance_meteo", "danger_immediat"]


# ------------------------------------------------------------------ envoi des agents


def test_only_the_pco_of_modules_1_and_2_sends_available_agents_of_his_module_and_territory(client, demo):
    zid = _zone(client, demo)
    agent1, agent2, agent3 = _ids(client, demo, "agent.m1.elkseur", "agent2.m1.elkseur", "agent3.m1.elkseur")
    # Zone normale : pas de mission.
    assert _envoyer(client, demo, zid, [agent1]).status_code == 403
    detail = client.get(f"{URL}/{zid}/surveillance", headers=auth(demo(PC))).json()
    assert (detail["peut_envoyer_agents"], detail["peut_suivre_missions"]) == (False, True)
    assert _etat(client, demo, zid, "surveillee").status_code == 200

    # Droits : PCO des modules 1 et 2 du territoire seulement.
    for compte in (PCF_PC, "agent.m1.elkseur", "resp.m3.elkseur", "resp.m1.bejaia", "directeur.m1", "apc.elkseur",
                   "wali", "sg.elkseur", "citoyen.elkseur"):
        assert _envoyer(client, demo, zid, [agent1], compte=compte).status_code == 403, compte
        assert client.get(f"{URL}/{zid}/missions/agents", headers=auth(demo(compte))).status_code == 403, compte
    assert _envoyer(client, demo, zid, [agent1], compte="wali.15").status_code == 404
    for compte, attendu in ((PC, True), (M2, True), (PCF_PC, False), ("resp.m3.elkseur", False)):
        detail = client.get(f"{URL}/{zid}/surveillance", headers=auth(demo(compte))).json()
        assert detail["peut_envoyer_agents"] is attendu, compte

    # Agents proposés : ceux du module et de la commune du PCO, rien d'autre.
    proposes = client.get(f"{URL}/{zid}/missions/agents", headers=auth(demo(PC))).json()
    assert {a["id"] for a in proposes} >= {agent1, agent2, agent3}
    assert all(a["disponible"] and not a["en_mission"] for a in proposes)
    autres = _ids(client, demo, "agent.m2.elkseur", "agent.m1.bejaia", PC)
    assert not {a["id"] for a in proposes} & set(autres)

    # Validation serveur : mission prédéfinie permise pour l'état, agents réels de son module et de son territoire,
    # disponibles ; consigne de 1 000 caractères au plus.
    assert _envoyer(client, demo, zid, [agent1], code="patrouille_libre").status_code == 422
    assert _envoyer(client, demo, zid, [agent1], code="interdire_acces").status_code == 422  # zone seulement surveillée
    assert _envoyer(client, demo, zid, []).status_code == 422
    assert _envoyer(client, demo, zid, [agent1], consigne="x" * 1001).status_code == 422
    for intrus in autres + [999999]:
        assert _envoyer(client, demo, zid, [agent1, intrus]).status_code == 422, intrus
    assert client.patch("/api/agents/moi/disponibilite", headers=auth(demo("agent3.m1.elkseur")),
                        json={"disponible": False}).status_code == 200
    res = _envoyer(client, demo, zid, [agent3])
    assert res.status_code == 422 and "disponible" in res.json()["detail"]
    with database.new_session() as db:
        assert list(db.scalars(select(MissionZone))) == []

    # Envoi : une mission par agent (doublons retirés), chacun prévenu ; journalisé.
    res = _envoyer(client, demo, zid, [agent1, agent2, agent1])
    assert res.status_code == 201, res.text
    missions = res.json()
    assert [(m["agent"]["id"], m["code"], m["libelle"], m["etat"]) for m in missions] == [
        (agent1, "surveiller", "Surveiller la zone", "a_faire"), (agent2, "surveiller", "Surveiller la zone", "a_faire")]
    assert missions[0]["consigne"] == "Passez toutes les heures près de l'oued."
    assert (missions[0]["zone_id"], missions[0]["rayon_m"], missions[0]["zone_etat"]) == (zid, 500, "surveillee")
    for email, mission in (("agent.m1.elkseur", missions[0]), ("agent2.m1.elkseur", missions[1])):
        notifs = _notifs(client, demo(email), "MISSION_ZONE")
        assert [(n["objet_type"], n["objet_id"]) for n in notifs] == [("mission_zone", mission["id"])], email
        assert BERCHICHE in notifs[0]["message"] and "surveiller la zone" in notifs[0]["message"]
    entree = _journal("MISSION_ZONE_ENVOYEE")
    assert len(entree) == 1 and entree[0].details["agents"] == [agent1, agent2] and entree[0].objet_id == zid
    # Un agent déjà en mission sur la zone n'est pas renvoyé ; la liste le montre.
    assert _envoyer(client, demo, zid, [agent1], code="evaluer_degats").status_code == 409
    proposes = {a["id"]: a for a in client.get(f"{URL}/{zid}/missions/agents", headers=auth(demo(PC))).json()}
    assert proposes[agent1]["en_mission"] and proposes[agent2]["en_mission"] and not proposes[agent3]["disponible"]

    # Le module 2 envoie ses propres agents ; chaque module ne suit que ses missions.
    (agent_m2,) = _ids(client, demo, "agent.m2.elkseur")
    assert _envoyer(client, demo, zid, [agent_m2], code="signaler_evolution", consigne="", compte=M2).status_code == 201
    vues = {}
    for compte in (PC, PCF_PC, "directeur.m1", M2, PCF_M2):
        res = client.get(f"{URL}/{zid}/missions", headers=auth(demo(compte)))
        assert res.status_code == 200, (compte, res.text)
        vues[compte] = sorted(m["agent"]["id"] for m in res.json())
    assert vues[PC] == vues[PCF_PC] == vues["directeur.m1"] == sorted([agent1, agent2])
    assert vues[M2] == vues[PCF_M2] == [agent_m2]
    for compte in ("resp.m3.elkseur", "agent.m1.elkseur", "apc.elkseur", "resp.m1.bejaia"):
        assert client.get(f"{URL}/{zid}/missions", headers=auth(demo(compte))).status_code == 403, compte


# ------------------------------------------------------------------ agent : « Mes tâches »


def test_the_agent_sees_his_mission_moves_it_forward_and_reports_with_a_predefined_finding(client, demo):
    zid = _zone(client, demo)
    assert _etat(client, demo, zid, "interdite", "danger_immediat", "").status_code == 200
    (agent1,) = _ids(client, demo, "agent.m1.elkseur")
    res = _envoyer(client, demo, zid, [agent1], code="interdire_acces", consigne="Bouclez l'accès nord.")
    assert res.status_code == 201, res.text
    mid = res.json()[0]["id"]

    mes = client.get("/api/agents/moi/missions-zone", headers=auth(demo("agent.m1.elkseur")))
    assert mes.status_code == 200, mes.text
    (mission,) = mes.json()
    assert (mission["id"], mission["libelle"], mission["consigne"], mission["zone_libelle"]) == (
        mid, "Interdire l'accès", "Bouclez l'accès nord.", BERCHICHE)
    assert mission["latitude"] is not None and mission["rayon_m"] == 500
    assert mission["emetteur"]["nom_complet"] == "PCO module 1 — El Kseur (démo)"
    # Rien pour un autre agent ; le PCO n'a pas « Mes tâches ».
    assert client.get("/api/agents/moi/missions-zone", headers=auth(demo("agent2.m1.elkseur"))).json() == []
    assert client.get("/api/agents/moi/missions-zone", headers=auth(demo(PC))).status_code == 403

    # Seul l'agent de la mission l'avance.
    assert _maj(client, demo, mid, "agent2.m1.elkseur", etat="en_cours").status_code == 404
    assert _maj(client, demo, mid, PC, etat="en_cours").status_code == 403
    # Validation : faite sans compte rendu, précision sans constat, constat inconnu, rien à faire.
    assert _maj(client, demo, mid, "agent.m1.elkseur", etat="faite").status_code == 422
    assert _maj(client, demo, mid, "agent.m1.elkseur", precision="Tout va bien.").status_code == 422
    assert _maj(client, demo, mid, "agent.m1.elkseur", constat="inventé").status_code == 422
    assert _maj(client, demo, mid, "agent.m1.elkseur").status_code == 422
    assert _maj(client, demo, mid, "agent.m1.elkseur", etat="a_faire").status_code == 422

    res = _maj(client, demo, mid, "agent.m1.elkseur", etat="en_cours")
    assert res.status_code == 200 and res.json()["etat"] == "en_cours" and res.json()["etat_le"]
    assert _maj(client, demo, mid, "agent.m1.elkseur", etat="en_cours").status_code == 409  # pas de retour ni de répétition
    assert _notifs(client, demo(PC), "MISSION_ZONE_COMPTE_RENDU") == []

    res = _maj(client, demo, mid, "agent.m1.elkseur", constat="acces_boucle", precision="Barrière posée côté nord.")
    assert res.status_code == 200, res.text
    assert (res.json()["constat"], res.json()["compte_rendu"]) == ("acces_boucle", "Barrière posée côté nord.")
    notifs = _notifs(client, demo(PC), "MISSION_ZONE_COMPTE_RENDU")
    assert len(notifs) == 1 and "Accès bouclé" in notifs[0]["message"] and "Barrière posée" in notifs[0]["message"]
    assert (notifs[0]["objet_type"], notifs[0]["objet_id"]) == ("zone_risque", zid)

    # Faite : le constat déjà envoyé suffit ; le PCO est prévenu ; plus rien ensuite.
    res = _maj(client, demo, mid, "agent.m1.elkseur", etat="faite")
    assert res.status_code == 200 and res.json()["etat"] == "faite"
    assert len(_notifs(client, demo(PC), "MISSION_ZONE_COMPTE_RENDU")) == 2
    assert _maj(client, demo, mid, "agent.m1.elkseur", constat="ras").status_code == 409
    assert [e.details["etat"] for e in _journal("MISSION_ZONE_MAJ")] == ["en_cours", "en_cours", "faite"]
    # Le PCO lit le compte rendu dans le suivi de la zone.
    (vue,) = client.get(f"{URL}/{zid}/missions", headers=auth(demo(PC))).json()
    assert (vue["etat"], vue["constat"], vue["compte_rendu"]) == ("faite", "acces_boucle", "Barrière posée côté nord.")
    # Une mission faite libère l'agent pour un nouvel envoi sur la zone.
    assert _envoyer(client, demo, zid, [agent1], code="evaluer_degats").status_code == 201


def test_open_missions_are_cancelled_when_the_zone_is_back_to_normal(client, demo):
    zid = _zone(client, demo)
    assert _etat(client, demo, zid, "surveillee").status_code == 200
    agent1, agent2 = _ids(client, demo, "agent.m1.elkseur", "agent2.m1.elkseur")
    m1, m2 = (m["id"] for m in _envoyer(client, demo, zid, [agent1, agent2]).json())
    assert _maj(client, demo, m2, "agent2.m1.elkseur", etat="faite", constat="ras").status_code == 200
    res = _etat(client, demo, zid, "normale", "danger_ecarte", "")
    assert res.status_code == 200, res.text
    assert res.json()["peut_envoyer_agents"] is False
    with database.new_session() as db:
        etats = {m.id: m.etat for m in db.scalars(select(MissionZone))}
    assert etats == {m1: "annulee", m2: "faite"}
    notifs = _notifs(client, demo("agent.m1.elkseur"), "MISSION_ZONE_ANNULEE")
    assert [(n["objet_type"], n["objet_id"]) for n in notifs] == [("mission_zone", m1)]
    assert _notifs(client, demo("agent2.m1.elkseur"), "MISSION_ZONE_ANNULEE") == []
    assert _maj(client, demo, m1, "agent.m1.elkseur", etat="en_cours").status_code == 409
    assert _envoyer(client, demo, zid, [agent1]).status_code == 403
    (entree,) = _journal("MISSIONS_ZONE_ANNULEES")
    assert entree.details["missions"] == [m1]
    # L'agent garde sa mission annulée dans son historique (ouvertes d'abord : aucune).
    mes = client.get("/api/agents/moi/missions-zone", headers=auth(demo("agent.m1.elkseur"))).json()
    assert [(m["id"], m["etat"]) for m in mes] == [(m1, "annulee")]



def test_closing_access_is_cancelled_when_the_zone_is_only_watched_again(client, demo):
    """« Interdire l'accès » n'a plus de sens sur une zone seulement surveillée : annulée ; « Surveiller » reste."""
    zid = _zone(client, demo)
    assert _etat(client, demo, zid, "interdite", "danger_immediat", "").status_code == 200
    agent1, agent2 = _ids(client, demo, "agent.m1.elkseur", "agent2.m1.elkseur")
    (m1,) = (m["id"] for m in _envoyer(client, demo, zid, [agent1], code="interdire_acces").json())
    (m2,) = (m["id"] for m in _envoyer(client, demo, zid, [agent2], code="surveiller").json())
    res = _etat(client, demo, zid, "surveillee", "danger_reduit", "")
    assert res.status_code == 200, res.text
    with database.new_session() as db:
        etats = {m.id: m.etat for m in db.scalars(select(MissionZone))}
    assert etats == {m1: "annulee", m2: "a_faire"}
    (notif,) = _notifs(client, demo("agent.m1.elkseur"), "MISSION_ZONE_ANNULEE")
    assert "surveillée" in notif["message"]
    assert _notifs(client, demo("agent2.m1.elkseur"), "MISSION_ZONE_ANNULEE") == []
    # Une zone seulement surveillée ne reçoit pas de mission « Interdire l'accès ».
    assert _envoyer(client, demo, zid, [agent1], code="interdire_acces").status_code == 422

# ------------------------------------------------------------------ base existante et remise à zéro


def test_an_existing_database_gets_the_reason_columns(tmp_path):
    moteur = create_engine(f"sqlite:///{tmp_path / 'ancienne.db'}")
    with moteur.begin() as conn:
        conn.execute(text("CREATE TABLE zones_risque (id INTEGER PRIMARY KEY, libelle VARCHAR(120))"))
        conn.execute(text("CREATE TABLE changements_etat_zone (id INTEGER PRIMARY KEY, motif TEXT)"))
        conn.execute(text("INSERT INTO changements_etat_zone (motif) VALUES ('Ancien motif libre')"))
    database._upgrade_schema(moteur)
    database._upgrade_schema(moteur)  # idempotent
    zones = {c["name"] for c in inspect(moteur).get_columns("zones_risque")}
    changements = {c["name"] for c in inspect(moteur).get_columns("changements_etat_zone")}
    assert {"etat_motif_code", "etat_precision"} <= zones
    assert {"motif_code", "precision"} <= changements
    with moteur.connect() as conn:
        assert conn.execute(text("SELECT motif, motif_code FROM changements_etat_zone")).all() == [("Ancien motif libre", None)]
    moteur.dispose()


def test_demo_reset_empties_the_zone_missions():
    chemin = Path(__file__).resolve().parents[1] / "scripts" / "vider_activite.py"
    spec = importlib.util.spec_from_file_location("vider_activite", chemin)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    assert "missions_zone" in script.ACTIVITE
    # Elle ne référence que des tables gardées (zones, modules, comptes).
    cibles = {fk.column.table.name for fk in Base.metadata.tables["missions_zone"].foreign_keys}
    assert cibles == {"zones_risque", "modules", "utilisateurs"}
    assert "etat_motif_code = NULL" in chemin.read_text(encoding="utf-8")


# ------------------------------------------------------------------ relecture adverse : écritures concurrentes


def _compte(session, nom):
    from app.modules.auth.models import User

    return session.scalar(select(User).where(User.email == f"{nom}@cadm.dz"))


def test_a_mission_cancelled_meanwhile_is_not_reopened_by_the_agent(client, demo):
    """L'agent a lu sa mission (« à faire ») avant que la zone revienne à l'état normal ; son « Commencer » arrive
    après l'annulation : refusé (409), la mission reste annulée."""
    import pytest

    from app.core.exceptions import ConflictError
    from app.modules.risques.missions import MissionZoneService

    zid = _zone(client, demo)
    assert _etat(client, demo, zid, "surveillee").status_code == 200
    (agent,) = _ids(client, demo, "agent.m1.elkseur")
    (mid,) = (m["id"] for m in _envoyer(client, demo, zid, [agent]).json())
    with database.new_session() as session:
        assert session.get(MissionZone, mid).etat == "a_faire"  # ce que la session de l'agent a lu
        assert _etat(client, demo, zid, "normale", "danger_ecarte", "").status_code == 200
        with pytest.raises(ConflictError):
            MissionZoneService(session).maj(mid, _compte(session, "agent.m1.elkseur"), "en_cours", None, None)
    with database.new_session() as db:
        assert db.get(MissionZone, mid).etat == "annulee"


def test_two_simultaneous_sendings_do_not_give_the_same_agent_two_open_missions(client, demo):
    """Double envoi du PCO : la requête dont le contrôle des agents occupés a été fait avant l'envoi de l'autre relit
    les agents occupés après le verrou de la zone et reçoit 409 ; une seule mission ouverte pour l'agent."""
    import pytest

    from app.core.exceptions import ConflictError
    from app.modules.risques.missions import MissionZoneService

    zid = _zone(client, demo)
    assert _etat(client, demo, zid, "surveillee").status_code == 200
    (agent,) = _ids(client, demo, "agent.m1.elkseur")
    with database.new_session() as session:
        service = MissionZoneService(session)
        lire = service._occupes
        appels = {"n": 0}

        def lecture_perimee(zone):
            appels["n"] += 1
            if appels["n"] == 1:
                vu = lire(zone)  # l'agent est libre…
                assert _envoyer(client, demo, zid, [agent]).status_code == 201  # …l'autre envoi passe
                return vu
            return lire(zone)

        service._occupes = lecture_perimee
        with pytest.raises(ConflictError):
            service.envoyer(zid, _compte(session, PC), "surveiller", [agent], None)
    with database.new_session() as db:
        ouvertes = db.scalars(select(MissionZone).where(MissionZone.zone_id == zid, MissionZone.agent_id == agent,
                                                        MissionZone.etat.in_(("a_faire", "en_cours")))).all()
    assert len(ouvertes) == 1


def test_a_mission_sent_after_the_zone_changed_is_refused(client, demo):
    """Le PCO a lu la zone « surveillée » ; elle revient à l'état normal avant son envoi : refusé (409)."""
    import pytest

    from app.core.exceptions import ConflictError
    from app.modules.risques.missions import MissionZoneService

    zid = _zone(client, demo)
    assert _etat(client, demo, zid, "surveillee").status_code == 200
    (agent,) = _ids(client, demo, "agent.m1.elkseur")
    with database.new_session() as session:
        service = MissionZoneService(session)
        lire = service._occupes

        deja: list[int] = []

        def zone_changee(ids):
            vu = lire(ids)  # contrôles faits sur la zone « surveillée »…
            if not deja:
                deja.append(1)
                assert _etat(client, demo, zid, "normale", "danger_ecarte", "").status_code == 200  # …elle change
            return vu

        service._occupes = zone_changee
        with pytest.raises(ConflictError):
            service.envoyer(zid, _compte(session, PC), "surveiller", [agent], None)
    with database.new_session() as db:
        assert db.scalars(select(MissionZone).where(MissionZone.zone_id == zid)).all() == []
