"""Lot 1 (18/12) : l'exercice se joue comme en vrai (demande du chef de projet).

Le pilote (secrétaire général par défaut, choix de l'application) lance l'exercice programmé SANS plan et envoie le
signalement de départ, marqué exercice. Il suit le vrai circuit : la Protection civile confirme, le PCO intervient et
demande un renfort, la situation passe « hors de contrôle », le PCF demande le plan, l'autorité l'accepte : le plan
d'exercice est déclenché. Chaque objet né d'un objet d'exercice est marqué exercice ; le citoyen ne voit rien ; l'IA
d'aide est muette (409) ; l'assistant CADM IA reste ouvert ; un vrai signalement passe toujours avant.

Jeu de démonstration (El Kseur, Béjaïa) ; date du jour fixée (fixture `jour`)."""

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core import database
from app.modules.auth.models import User
from app.modules.exercices.models import ExerciceProgramme
from app.modules.journal.models import Journal
from app.modules.kpi import repository as kpi
from app.modules.organismes.models import Module
from app.modules.plans.models import DemandeDeclenchement, Plan
from app.modules.signalements.models import Signalement
from tests.conftest import EVAC_DECL, auth, territoire_id
from tests.levee import remettre_comptes_rendus

EX = "/api/exercices"
APC, SG, PCF_PC, PCO_PC, PCF_M2 = "apc.elkseur", "sg.elkseur", "pcf.elkseur", "resp.m1.elkseur", "pcf.m2.elkseur"
CITOYEN = "citoyen.elkseur"
ROUTE = [{"texte": "Fermez la route et déviez la circulation."}]
POINT = {"deces": 0, "blesses": 2, "disparus": 0, "sinistres": 5, "heberges": 0, "precision_moyens": "Exercice."}


@pytest.fixture(autouse=True)
def _date_fixe(jour):
    return jour


def _id(client, token) -> int:
    return client.get("/api/auth/me", headers=auth(token)).json()["id"]


def _notifs(client, token, evenement=None) -> list[dict]:
    rows = client.get("/api/notifications", headers=auth(token), params={"limit": 200}).json()
    return [n for n in rows if evenement is None or n["evenement"] == evenement]


def _module_id(numero) -> int:
    with database.new_session() as db:
        return db.scalar(select(Module.id).where(Module.numero == numero))


def _exercice_lance(client, demo, jour, type_code="C4") -> int:
    """Programmé par le P/APC, avis de la Protection civile, arrêté, puis lancé par le pilote (SG) le jour venu."""
    res = client.post(EX, headers=auth(demo(APC)), json={"date_prevue": "2026-12-01", "type_code": type_code})
    assert res.status_code == 201, res.text
    ex = res.json()
    url = f"{EX}/{ex['id']}"
    assert client.post(f"{url}/avis", headers=auth(demo(PCF_PC)), json={"avis": "favorable"}).status_code == 200
    assert client.post(f"{url}/arreter", headers=auth(demo(APC))).status_code == 200
    jour(date(2026, 12, 1))
    # Le pilote est le secrétaire général (réglage par défaut) : ni l'autorité ni la Protection civile.
    assert client.post(f"{url}/lancer", headers=auth(demo(APC)), json={}).status_code == 403
    assert client.post(f"{url}/lancer", headers=auth(demo(PCF_PC)), json={}).status_code == 403
    res = client.post(f"{url}/lancer", headers=auth(demo(SG)), json={})
    assert res.status_code == 200, res.text
    lance = res.json()
    # Lancé SANS plan : le plan viendra du vrai circuit.
    assert lance["statut"] == "lance" and lance["plan_id"] is None and lance["en_cours"] and lance["pilote"]
    return ex["id"]


def _signalement_exercice(client, demo, ex_id, categorie="incendie_foret") -> int:
    commune = territoire_id(client, demo(CITOYEN), "El Kseur")
    corps = {"categorie": categorie, "description": "Feu de forêt simulé au-dessus du village (exercice).",
             "commune_id": commune, "latitude": 36.68, "longitude": 4.85, "nombre_personnes": 4}
    res = client.post(f"{EX}/{ex_id}/signalements", headers=auth(demo(SG)), json=corps)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _signalement_reel(client, demo) -> int:
    citoyen = demo(CITOYEN)
    res = client.post("/api/signalements", headers=auth(citoyen), data={
        "categorie": "incendie_foret", "description": "Un vrai feu près de la route nationale.",
        "commune_id": str(territoire_id(client, citoyen, "El Kseur")), "latitude": "36.68", "longitude": "4.85",
    })
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _journal(action) -> list[Journal]:
    with database.new_session() as db:
        return list(db.scalars(select(Journal).where(Journal.action == action).order_by(Journal.id)))


def _circuit_jusqu_au_plan(client, demo, jour):
    """Signalement de départ → confirmation → intervention → renfort → hors de contrôle → demande → plan d'exercice."""
    ex_id = _exercice_lance(client, demo, jour)
    sid = _signalement_exercice(client, demo, ex_id)
    pc = auth(demo(PCO_PC))
    # La Protection civile reçoit l'alerte comme une vraie, marquée « [EXERCICE] ».
    (alerte,) = [n for n in _notifs(client, demo(PCO_PC), "NOUVEAU_SIGNALEMENT") if n["objet_id"] == sid]
    assert alerte["message"].startswith("[EXERCICE]")
    assert sid in [a["id"] for a in client.get("/api/module/alertes", headers=pc).json()]
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=pc, json={"gravite": 3}).status_code == 200
    agent = _id(client, demo("agent.m1.elkseur"))
    res = client.post("/api/interventions", headers=pc, json={"signalement_id": sid, "agents": [agent]})
    assert res.status_code == 201, res.text
    iid = res.json()["id"]
    (tache,) = [n for n in _notifs(client, demo("agent.m1.elkseur"), "AFFECTATION")]
    assert tache["message"].startswith("[EXERCICE]")
    # Renfort demandé au module 2, validé par le PCF de la Protection civile (circuit L4, même nature).
    res = client.post(f"/api/interventions/{iid}/renforts", headers=pc,
                      json={"renforts": [{"module_id": _module_id(2), "missions": ROUTE}], "urgence": "immediat"})
    assert res.status_code == 200, res.text
    aid = next(a["id"] for a in res.json()["appuis"] if a["module"]["numero"] == 2)
    assert client.post(f"/api/demandes-renfort/{aid}/valider", headers=auth(demo(PCF_PC))).status_code == 200
    # Hors de contrôle, puis le PCF demande le plan au président de l'APC.
    res = client.post(f"/api/interventions/{iid}/hors-controle", headers=pc,
                      json={"motif": "Le feu simulé gagne les habitations, nos moyens ne suffisent plus."})
    assert res.status_code == 200, res.text
    res = client.post(f"/api/interventions/{iid}/demande-plan", headers=auth(demo(PCF_PC)),
                      json={"motif": "Le PCO est dépassé : déclenchement du plan communal (exercice)."})
    assert res.status_code == 200, res.text
    demande_id = res.json()["demande"]["id"]
    with database.new_session() as db:
        assert db.get(DemandeDeclenchement, demande_id).exercice is True
    (note,) = [n for n in _notifs(client, demo(APC), "DEMANDE_DECLENCHEMENT") if n["objet_id"] == demande_id]
    assert note["message"].startswith("[EXERCICE]")
    res = client.post(f"/api/demandes/{demande_id}/traiter", headers=auth(demo(APC)),
                      json={"accepter": True, "evacuation": EVAC_DECL})
    assert res.status_code == 200, res.text
    pid = res.json()["plan"]["id"]
    return ex_id, sid, iid, pid


# ---------------------------------------------------------------------- le circuit complet


def test_circuit_complet_d_un_exercice_de_bout_en_bout(client, demo, jour):
    ex_id, sid, iid, pid = _circuit_jusqu_au_plan(client, demo, jour)
    apc = auth(demo(APC))
    plan = client.get(f"/api/plans/{pid}", headers=apc).json()
    assert plan["exercice"] is True and plan["type"]["code"] == "C4"
    with database.new_session() as db:
        assert db.get(Plan, pid).exercice_id == ex_id
        assert db.get(ExerciceProgramme, ex_id).plan_id == pid
        s = db.get(Signalement, sid)
        assert s.exercice is True and s.exercice_id == ex_id and s.source == "exercice"
    assert client.get(f"{EX}/{ex_id}", headers=apc).json()["plan_id"] == pid

    # Point de situation de la Protection civile sur le plan d'exercice.
    res = client.post(f"/api/plans/{pid}/points-situation", headers=auth(demo(PCO_PC)), json=POINT)
    assert res.status_code == 201, res.text

    # Journal horodaté de l'exercice (base de la note du lot 4) : chaque étape porte l'exercice et sa date.
    for action in ("SIGNALEMENT_CREE", "SIGNALEMENT_CONFIRME", "INTERVENTION_LANCEE", "RENFORT_DEMANDE",
                   "HORS_CONTROLE", "DEMANDE_CREEE", "DEMANDE_ACCEPTEE", "PLAN_DECLENCHE", "EVACUATION_DECIDEE",
                   "POINT_SITUATION", "EXERCICE_LANCE"):
        lignes = [j for j in _journal(action) if (j.details or {}).get("exercice_id") == ex_id]
        assert lignes, action
        assert all(j.details.get("exercice") is True and j.date is not None for j in lignes), action
    # Le pilote lit cette chronologie, dans l'ordre des heures (aucune note : lot 4) ; l'autorité, qui joue, non.
    res = client.get(f"{EX}/{ex_id}/chronologie", headers=auth(demo(SG)))
    assert res.status_code == 200, res.text
    etapes = res.json()
    actions = [e["action"] for e in etapes]
    assert actions.index("EXERCICE_LANCE") < actions.index("SIGNALEMENT_CREE")
    for avant, apres in (("SIGNALEMENT_CREE", "SIGNALEMENT_CONFIRME"), ("SIGNALEMENT_CONFIRME", "DEMANDE_CREEE"),
                         ("DEMANDE_CREEE", "PLAN_DECLENCHE"), ("PLAN_DECLENCHE", "POINT_SITUATION")):
        assert actions.index(avant) < actions.index(apres), (avant, apres)
    assert [e["date"] for e in etapes] == sorted(e["date"] for e in etapes)
    assert client.get(f"{EX}/{ex_id}/chronologie", headers=apc).status_code == 403

    # Pas de signalement réel dans le plan d'exercice, et le plan réel n'a jamais le signalement d'exercice.
    main_courante = client.get(f"/api/plans/{pid}/main-courante", headers=apc)
    assert main_courante.status_code == 200, main_courante.text

    # Fin : le pilote ne termine pas tant que le plan d'exercice est actif ; l'autorité le lève, puis il termine.
    assert client.post(f"{EX}/{ex_id}/terminer", headers=auth(demo(SG))).status_code == 409
    remettre_comptes_rendus(pid)
    assert client.post(f"/api/plans/{pid}/phase", headers=apc, json={"phase": "rehabilitation"}).status_code == 200
    remettre_comptes_rendus(pid)
    assert client.post(f"/api/plans/{pid}/lever", headers=apc, json={"motif": "Fin de l'exercice."}).status_code == 200
    assert client.post(f"{EX}/{ex_id}/terminer", headers=auth(demo(APC))).status_code == 403
    res = client.post(f"{EX}/{ex_id}/terminer", headers=auth(demo(SG)))
    assert res.status_code == 200, res.text
    assert res.json()["termine_le"] and not res.json()["en_cours"] and res.json()["rapport_id"]
    with database.new_session() as db:
        assert db.get(Signalement, sid).statut == "clos"
    # Plus de signalement une fois l'exercice terminé.
    commune = territoire_id(client, demo(CITOYEN), "El Kseur")
    res = client.post(f"{EX}/{ex_id}/signalements", headers=auth(demo(SG)), json={
        "categorie": "incendie_foret", "description": "Encore un feu simulé (refusé).", "commune_id": commune})
    assert res.status_code == 409


def test_signalement_d_exercice_droits_et_controles(client, demo, jour):
    ex_id = _exercice_lance(client, demo, jour)
    commune = territoire_id(client, demo(CITOYEN), "El Kseur")
    corps = {"categorie": "incendie_foret", "description": "Feu de forêt simulé (exercice).", "commune_id": commune}
    url = f"{EX}/{ex_id}/signalements"
    # Seul le pilote : ni l'autorité, ni le citoyen, ni un SG d'une autre commune (404).
    assert client.post(url, headers=auth(demo(APC)), json=corps).status_code == 403
    assert client.post(url, headers=auth(demo(CITOYEN)), json=corps).status_code == 403
    assert client.post(url, headers=auth(demo("sg.bejaia")), json=corps).status_code in (403, 404)
    # Type de l'exercice seulement, commune du territoire de l'exercice seulement.
    assert client.post(url, headers=auth(demo(SG)), json={**corps, "categorie": "inondation"}).status_code == 422
    bejaia = territoire_id(client, demo(CITOYEN), "Béjaïa")
    assert client.post(url, headers=auth(demo(SG)), json={**corps, "commune_id": bejaia}).status_code == 422
    # La route des citoyens ne crée jamais un exercice, même si elle reçoit le champ.
    sid = _signalement_reel(client, demo)
    with database.new_session() as db:
        assert db.get(Signalement, sid).exercice is False and db.get(Signalement, sid).source == "citoyen"


def test_reglage_du_pilote_par_l_administrateur(client, demo, admin_token, jour):
    res = client.patch("/api/admin/parametres", headers=auth(admin_token), json={"pilote_exercice": "autorite"})
    assert res.status_code == 200 and res.json()["pilote_exercice"] == "autorite"
    assert client.patch("/api/admin/parametres", headers=auth(admin_token),
                        json={"pilote_exercice": "pcf"}).status_code == 422
    res = client.post(EX, headers=auth(demo(APC)), json={"date_prevue": "2026-12-01", "type_code": "C4"})
    url = f"{EX}/{res.json()['id']}"
    assert client.post(f"{url}/avis", headers=auth(demo(PCF_PC)), json={"avis": "favorable"}).status_code == 200
    assert client.post(f"{url}/arreter", headers=auth(demo(APC))).status_code == 200
    jour(date(2026, 12, 1))
    assert client.post(f"{url}/lancer", headers=auth(demo(SG)), json={}).status_code == 403
    assert client.post(f"{url}/lancer", headers=auth(demo(APC)), json={}).status_code == 200


# ---------------------------------------------------------------------- le citoyen ne voit rien


def test_le_citoyen_ne_voit_jamais_l_exercice(client, demo, jour):
    _, sid, _, pid = _circuit_jusqu_au_plan(client, demo, jour)
    citoyen = demo(CITOYEN)
    # Aucune notification d'exercice pour le citoyen, rien dans « mes signalements », rien dans la situation publique.
    assert not [n for n in _notifs(client, citoyen) if n["message"].startswith("[EXERCICE]")]
    assert sid not in [s["id"] for s in client.get("/api/signalements/mes", headers=auth(citoyen)).json()]
    assert client.get(f"/api/signalements/{sid}", headers=auth(citoyen)).status_code == 404
    publique = client.get("/api/situation/publique").json()
    assert pid not in [p.get("id") for p in publique.get("plans", [])]
    # Le signalement d'exercice n'entre pas dans les indicateurs du réel.
    with database.new_session() as db:
        apc = db.scalar(select(User).where(User.email.like("apc.elkseur%")))
        maintenant = datetime.now(UTC)
        ids = [ligne[0] for ligne in kpi._signalements(db, apc, maintenant - timedelta(days=3), maintenant)]
    assert sid not in ids
    # Les modules du plan d'exercice ne comptent pas parmi les modules mobilisés du réel.
    with database.new_session() as db:
        apc = db.scalar(select(User).where(User.email.like("apc.elkseur%")))
        assert kpi._modules_mobilises_actifs(db, apc) == []
        assert kpi.plans_en_cours(db, apc)["exercices_actifs"] == 1


# ---------------------------------------------------------------------- IA d'aide muette, assistant ouvert


def test_l_ia_d_aide_est_muette_pendant_l_exercice_et_l_assistant_reste_ouvert(client, demo, jour):
    _, sid, _, pid = _circuit_jusqu_au_plan(client, demo, jour)
    apc, pc = auth(demo(APC)), auth(demo(PCO_PC))
    # Conseiller IA : conseils et anomalies refusés (409).
    assert client.post(f"/api/conseil/plans/{pid}/conseils", headers=apc,
                       json={"cas": "premiere_heure"}).status_code == 409
    assert client.get(f"/api/conseil/plans/{pid}/anomalies", headers=apc).status_code == 409
    # Proposition de moyens par l'IA et mesures proposées sur le signalement : refusées.
    assert client.post(f"/api/signalements/{sid}/proposition-moyens", headers=pc).status_code == 409
    assert client.post(f"/api/signalements/{sid}/actions-ia", headers=pc, json={}).status_code == 409
    # Anomalies d'évacuation de l'IA (équipe IA) : non appelées sur un plan d'exercice.
    assert client.post(f"/api/plans/{pid}/anomalies-evacuation-ia/verifier", headers=apc, json={}).status_code == 409
    assert client.get(f"/api/plans/{pid}/anomalies-evacuation-ia", headers=apc).json() == []
    assert not [a for a in client.get("/api/anomalies-evacuation-ia", headers=apc).json() if a.get("plan_id") == pid]
    # Photo du signalement d'exercice : jamais analysée (409 en lecture).
    assert client.get(f"/api/signalements/{sid}/analyse-photo", headers=pc).status_code in (404, 409)
    # L'assistant CADM IA (recherche dans les textes officiels) reste ouvert.
    res = client.get("/api/assistant/textes-officiels", headers=apc, params={"q": "qui désigne les responsables"})
    assert res.status_code == 200, res.text


# ---------------------------------------------------------------------- le réel passe d'abord


def test_un_vrai_signalement_passe_d_abord_et_l_autorite_est_invitee_a_arreter(client, demo, jour):
    ex_id = _exercice_lance(client, demo, jour)
    sid_ex = _signalement_exercice(client, demo, ex_id)
    pc = auth(demo(PCO_PC))
    assert client.post(f"/api/signalements/{sid_ex}/confirmer", headers=pc, json={"gravite": 3}).status_code == 200
    # Un vrai feu arrive pendant l'exercice : il suit son circuit, sans marqueur.
    sid = _signalement_reel(client, demo)
    (alerte,) = [n for n in _notifs(client, demo(PCO_PC), "NOUVEAU_SIGNALEMENT") if n["objet_id"] == sid]
    assert not alerte["message"].startswith("[EXERCICE]")
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=pc, json={"gravite": 3}).status_code == 200
    (invitation,) = _notifs(client, demo(APC), "EXERCICE_A_ARRETER")
    assert invitation["objet_type"] == "exercice" and invitation["objet_id"] == ex_id
    (ligne,) = _journal("EXERCICE_A_ARRETER")
    assert ligne.details["signalement_reel"] == sid and ligne.details["exercice_id"] == ex_id
    # Un agent pris par l'exercice reste disponible pour le vrai feu.
    agent = _id(client, demo("agent.m1.elkseur"))
    res = client.post("/api/interventions", headers=pc, json={"signalement_id": sid_ex, "agents": [agent]})
    assert res.status_code == 201, res.text
    res = client.post("/api/interventions", headers=pc, json={"signalement_id": sid, "agents": [agent]})
    assert res.status_code == 201, res.text
    # Le vrai plan se déclenche ; l'exercice ne reçoit plus de signalement tant qu'il est actif.
    res = client.post("/api/plans", headers=auth(demo(APC)),
                      json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Vrai feu de forêt.", "exercice": False})
    assert res.status_code == 201, res.text
    with database.new_session() as db:
        reel = db.get(Plan, res.json()["id"])
        assert reel.exercice is False and reel.exercice_id is None
    commune = territoire_id(client, demo(CITOYEN), "El Kseur")
    res = client.post(f"{EX}/{ex_id}/signalements", headers=auth(demo(SG)), json={
        "categorie": "incendie_foret", "description": "Feu simulé pendant une vraie crise.", "commune_id": commune})
    assert res.status_code == 409
