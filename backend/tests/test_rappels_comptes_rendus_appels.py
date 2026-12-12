"""OC-13 C7 (D43) : rappels automatiques des comptes rendus de module non remis (rappel au PCF, récapitulatif à
l'autorité) et des appels restés sans réponse (rappel à l'agent, liste au PCO de son module, relance par le PCO).

Plan de feux de forêt (C4) à El Kseur : modules mobilisés en urgence 1, 2, 3, 4, 7, 8, 10, 12, 13 (le module 5 ne
l'est pas). Délais par défaut (choix de l'application) : 360 min pour un compte rendu, 15 min pour un appel."""

from datetime import UTC, timedelta

from sqlalchemy import select

from app.modules.journal.models import Journal
from app.modules.organismes.models import Module
from app.modules.plans.models import Participation, Plan
from app.modules.plans.rappels import RappelService
from app.modules.rapports.models import CompteRenduModule
from tests.conftest import auth, evac_decl


def _plan(client, demo, exercice=False, type_code="C4"):
    res = client.post("/api/plans", headers=auth(demo("apc.elkseur")),
                      json={**evac_decl(type_code), "type_code": type_code, "motif": "Feux de forêt sur Djebel Arbalou.", "exercice": exercice})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _releve(client, demo, pid):
    res = client.post(f"/api/plans/{pid}/phase", headers=auth(demo("apc.elkseur")), json={"phase": "rehabilitation"})
    assert res.status_code == 200, res.text


def _notifs(client, token, evenement):
    return [n for n in client.get("/api/notifications", headers=auth(token), params={"limit": 200}).json()
            if n["evenement"] == evenement]


def _aware(value):
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _genres(envoyes, *genres):
    return [e for e in envoyes if e[0] in genres]


def _cr(db, pid, numero, phase="urgence"):
    return db.scalar(select(CompteRenduModule).join(Module, CompteRenduModule.module_id == Module.id).where(
        CompteRenduModule.plan_id == pid, CompteRenduModule.phase == phase, Module.numero == numero))


def _appel(client, token, pid):
    return next(a for a in client.get("/api/agents/moi/appels", headers=auth(token)).json() if a["plan"]["id"] == pid)


def _actions(db, pid, action):
    return list(db.scalars(select(Journal).where(Journal.objet_type == "plan", Journal.objet_id == pid,
                                                 Journal.action == action)))


# ---------------------------------------------------------------------- comptes rendus


def test_compte_rendu_rappele_une_fois_par_delai_puis_recapitulatif_a_l_autorite(client, demo, db):
    pid = _plan(client, demo)
    _releve(client, demo, pid)
    db.expire_all()
    cr = _cr(db, pid, 2)
    assert cr is not None and cr.etat == "a_rediger"
    t0 = _aware(cr.demande_le)
    service = RappelService(db)
    pcf, apc = demo("pcf.m2.elkseur"), demo("apc.elkseur")

    def rappels_du_cr():
        return [n for n in _notifs(client, pcf, "RAPPEL_COMPTE_RENDU") if n["objet_id"] == cr.id]

    # Avant le délai (6 h) : rien.
    assert _genres(service.rappeler(now=t0 + timedelta(minutes=300)), "rappel_compte_rendu", "recapitulatif") == []
    # Délai dépassé : un rappel au PCF de chaque module dont le compte rendu n'est pas remis.
    envoyes = service.rappeler(now=t0 + timedelta(minutes=361))
    assert ("rappel_compte_rendu", pid, cr.id) in envoyes
    assert _genres(envoyes, "recapitulatif") == []
    notes = rappels_du_cr()
    assert len(notes) == 1 and notes[0]["message"].startswith("Rappel n° 1 — Plan communal — El Kseur")
    assert "phase d'urgence" in notes[0]["message"] and "6 h 01" in notes[0]["message"]
    assert notes[0]["objet_type"] == "compte_rendu"
    # Pas de second rappel dans le même délai.
    assert _genres(service.rappeler(now=t0 + timedelta(minutes=500)), "rappel_compte_rendu") == []
    assert len(rappels_du_cr()) == 1
    # Au double du délai : nouveau rappel et récapitulatif à l'autorité du plan (une fois).
    envoyes = service.rappeler(now=t0 + timedelta(minutes=721))
    assert ("rappel_compte_rendu", pid, cr.id) in envoyes
    assert len(_genres(envoyes, "recapitulatif")) == 1
    assert rappels_du_cr()[0]["message"].startswith("Rappel n° 2")
    recap = _notifs(client, apc, "COMPTES_RENDUS_EN_RETARD")
    assert len(recap) == 1 and recap[0]["objet_type"] == "plan" and recap[0]["objet_id"] == pid
    assert "module 2 (" in recap[0]["message"] and "2 rappel(s) au PCF" in recap[0]["message"]
    assert "ne peut pas être levé" in recap[0]["message"]
    # Pas d'autre récapitulatif avant un nouveau délai.
    assert _genres(service.rappeler(now=t0 + timedelta(minutes=800)), "recapitulatif") == []
    assert len(_notifs(client, apc, "COMPTES_RENDUS_EN_RETARD")) == 1
    # Le PCF remet son compte rendu : plus de rappel pour lui.
    db.expire_all()
    cr = db.get(CompteRenduModule, cr.id)
    cr.etat = "remis"
    db.commit()
    envoyes = service.rappeler(now=t0 + timedelta(minutes=1100))
    assert ("rappel_compte_rendu", pid, cr.id) not in envoyes
    assert len(rappels_du_cr()) == 2
    # Journal et main courante : rappels et récapitulatif tracés, sans code brut.
    assert len(_actions(db, pid, "COMPTES_RENDUS_EN_RETARD")) == 2
    courante = client.get(f"/api/plans/{pid}/main-courante", headers=auth(apc),
                          params={"categorie": "compte_rendu", "limit": 200}).json()
    titres = {e["titre"] for e in courante["entrees"]}
    assert {"Rappel du compte rendu au PCF", "Comptes rendus en retard signalés à l'autorité"} <= titres
    assert all("_" not in e["libelle"] for e in courante["entrees"])
    # Chronologie du rapport de levée : les récapitulatifs y sont, pas chaque rappel (trop nombreux).
    from app.modules.rapports.service import RapportService

    db.expire_all()
    actions = [e["action"] for e in RapportService(db)._contenu(db.get(Plan, pid))["chronologie"]]
    assert "Comptes rendus en retard signalés à l'autorité" in actions
    assert "Rappel du compte rendu au PCF" not in actions


def test_ecran_des_comptes_rendus_en_retard_et_droits(client, demo, db):
    pid = _plan(client, demo)
    _releve(client, demo, pid)
    db.expire_all()
    cr = _cr(db, pid, 2)
    RappelService(db).rappeler(now=_aware(cr.demande_le) + timedelta(minutes=361))

    def lire(nom):
        return client.get(f"/api/plans/{pid}/comptes-rendus-retard", headers=auth(demo(nom)))

    res = lire("apc.elkseur")
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["delai_minutes"] == 360 and data["dernier_recapitulatif_le"] is None
    ligne = next(c for c in data["comptes_rendus"] if c["compte_rendu_id"] == cr.id)
    assert ligne["module_numero"] == 2 and ligne["phase"] == "urgence" and ligne["rappels"] == 1
    assert ligne["pcf"] and ligne["dernier_rappel_le"] is not None
    # Lu à l'heure réelle (juste après la demande) : pas encore en retard.
    assert ligne["en_retard"] is False and ligne["signale_autorite"] is False
    # Wali (niveau supérieur) et PCF d'un module mobilisé : lecture ; PCO, autre commune, module non mobilisé : refus.
    assert lire("wali").status_code == 200
    assert lire("pcf.m4.elkseur").status_code == 200
    assert lire("resp.m2.elkseur").status_code == 403
    assert lire("pcf.m5.elkseur").status_code == 403
    assert lire("apc.bejaia").status_code == 404


def test_pas_de_rappel_de_compte_rendu_ni_d_appel_apres_la_levee(client, demo, db):
    pid = _plan(client, demo)
    _releve(client, demo, pid)
    db.expire_all()
    plan = db.get(Plan, pid)
    t0 = _aware(plan.declenche_le)
    plan.etat = "leve"
    db.commit()
    assert RappelService(db).rappeler(now=t0 + timedelta(days=3)) == []
    # Relance manuelle refusée sur un plan levé.
    res = client.post(f"/api/plans/{pid}/agents-sans-reponse/relance", headers=auth(demo("resp.m4.elkseur")),
                      json={"participation_ids": [1], "message_code": "repondre"})
    assert res.status_code in (404, 409)


# ---------------------------------------------------------------------- appels sans réponse


def test_agent_sans_reponse_rappele_et_signale_une_seule_fois_au_pco(client, demo, db):
    pid = _plan(client, demo)
    # L'agent du module 3 répond tout de suite : il ne sera ni rappelé ni signalé.
    agent3 = demo("agent.m3.elkseur")
    assert client.post(f"/api/participations/{_appel(client, agent3, pid)['id']}/confirmer",
                       headers=auth(agent3)).status_code == 200
    db.expire_all()
    t0 = _aware(db.get(Plan, pid).declenche_le)
    service = RappelService(db)

    assert _genres(service.rappeler(now=t0 + timedelta(minutes=10)), "rappel_agent", "agents_sans_reponse") == []
    envoyes = service.rappeler(now=t0 + timedelta(minutes=16))
    modules = sorted(e[2] for e in _genres(envoyes, "agents_sans_reponse"))
    assert 1 in modules and 2 in modules and 5 not in modules
    # L'agent du module 2 reçoit un rappel, son PCO la liste de ses agents sans réponse.
    rappel = _notifs(client, demo("agent.m2.elkseur"), "RAPPEL_APPEL")
    assert len(rappel) == 1 and rappel[0]["objet_type"] == "participation"
    assert "Confirmez votre participation" in rappel[0]["message"]
    liste = _notifs(client, demo("resp.m2.elkseur"), "APPELS_SANS_REPONSE")
    assert len(liste) == 1 and "Agent module 2 — El Kseur (démo)" in liste[0]["message"]
    assert liste[0]["objet_type"] == "plan" and liste[0]["objet_id"] == pid
    # Plusieurs agents de la Protection civile : un seul message au PCO, qui les cite tous.
    liste1 = _notifs(client, demo("resp.m1.elkseur"), "APPELS_SANS_REPONSE")
    assert len(liste1) == 1 and "Agent 2 module 1" in liste1[0]["message"]
    assert _notifs(client, agent3, "RAPPEL_APPEL") == []
    liste3 = _notifs(client, demo("resp.m3.elkseur"), "APPELS_SANS_REPONSE")
    assert len(liste3) == 1 and "Agent module 3 — El Kseur (démo)" not in liste3[0]["message"]
    assert "Agent 2 module 3" in liste3[0]["message"]
    # Jamais renvoyé : ni rappel ni signalement de plus aux passages suivants.
    assert _genres(service.rappeler(now=t0 + timedelta(minutes=60)), "rappel_agent", "agents_sans_reponse") == []
    assert _genres(service.rappeler(now=t0 + timedelta(minutes=600)), "rappel_agent", "agents_sans_reponse") == []
    assert len(_notifs(client, demo("agent.m2.elkseur"), "RAPPEL_APPEL")) == 1
    assert len(_notifs(client, demo("resp.m2.elkseur"), "APPELS_SANS_REPONSE")) == 1
    # Main courante : nombre d'agents, sans nom.
    lignes = [e for e in client.get(f"/api/plans/{pid}/main-courante", headers=auth(demo("apc.elkseur")),
                                    params={"categorie": "module", "limit": 200}).json()["entrees"]
              if e["titre"] == "Agents sans réponse signalés au PCO"]
    assert lignes and all("Agent module" not in e["libelle"] for e in lignes)


def test_ecran_des_agents_sans_reponse_et_relance_par_le_pco(client, demo, db):
    pid = _plan(client, demo)
    pco, pcf = demo("resp.m2.elkseur"), demo("pcf.m2.elkseur")

    def lire(token):
        return client.get(f"/api/plans/{pid}/agents-sans-reponse", headers=auth(token))

    data = lire(pco).json()
    assert data["peut_relancer"] is True and data["delai_minutes"] == 15 and data["relance_minutes"] == 2
    assert sorted(a["agent"] for a in data["agents"]) == ["Agent 2 module 2 — El Kseur (démo)",
                                                          "Agent module 2 — El Kseur (démo)"]
    agent = next(a for a in data["agents"] if a["agent"] == "Agent module 2 — El Kseur (démo)")
    assert agent["module_numero"] == 2 and agent["en_retard"] is False and agent["relances_pco"] == 0
    # Le PCF lit les agents de son module, sans relancer ; les autres rôles n'y ont pas accès.
    assert lire(pcf).json()["peut_relancer"] is False and len(lire(pcf).json()["agents"]) == 2
    assert lire(demo("resp.m5.elkseur")).status_code == 403
    assert lire(demo("apc.elkseur")).status_code == 403
    assert lire(demo("agent.m2.elkseur")).status_code == 403
    assert lire(demo("resp.m2.bejaia")).status_code == 404

    url = f"/api/plans/{pid}/agents-sans-reponse/relance"
    corps = {"participation_ids": [agent["participation_id"]], "message_code": "repondre",
             "precision": "Rendez-vous à la caserne."}
    # Validation : message hors liste, « autre » sans précision, aucun agent, agent d'un autre module, PCF.
    assert client.post(url, headers=auth(pco), json={**corps, "message_code": "libre"}).status_code == 422
    assert client.post(url, headers=auth(pco), json={**corps, "message_code": "autre", "precision": ""}).status_code == 422
    assert client.post(url, headers=auth(pco), json={**corps, "participation_ids": []}).status_code == 422
    autre = lire(demo("resp.m4.elkseur")).json()["agents"][0]["participation_id"]
    assert client.post(url, headers=auth(pco), json={**corps, "participation_ids": [autre]}).status_code == 404
    assert client.post(url, headers=auth(pcf), json=corps).status_code == 403

    res = client.post(url, headers=auth(pco), json=corps)
    assert res.status_code == 200, res.text
    assert res.json() == {"relances": 1, "deja_repondu": 0, "trop_recents": 0}
    note = _notifs(client, demo("agent.m2.elkseur"), "RELANCE_APPEL")
    assert len(note) == 1 and "Relance de votre PCO" in note[0]["message"]
    assert "Rendez-vous à la caserne." in note[0]["message"] and note[0]["objet_type"] == "participation"
    # Deux relances du même agent coup sur coup : refusé.
    assert client.post(url, headers=auth(pco), json=corps).status_code == 409
    relu = next(a for a in lire(pco).json()["agents"] if a["participation_id"] == agent["participation_id"])
    assert relu["relances_pco"] == 1 and relu["relance_pco_le"] is not None
    assert _actions(db, pid, "APPELS_RELANCES")

    # L'agent répond : il quitte la liste et ne peut plus être relancé.
    agent_token = demo("agent.m2.elkseur")
    assert client.post(f"/api/participations/{agent['participation_id']}/indisponible", headers=auth(agent_token),
                       json={}).status_code == 200
    assert agent["participation_id"] not in [a["participation_id"] for a in lire(pco).json()["agents"]]
    db.expire_all()
    p = db.get(Participation, agent["participation_id"])
    p.relance_pco_le = None
    db.commit()
    res = client.post(url, headers=auth(pco), json=corps)
    assert res.status_code == 409 and "déjà répondu" in res.json()["detail"]


def test_delais_reglables_par_l_administrateur(client, demo, db, admin_token):
    params = client.get("/api/admin/parametres", headers=auth(admin_token)).json()
    assert params["rappel_compte_rendu_minutes"] == 360 and params["appel_sans_reponse_minutes"] == 15
    assert client.patch("/api/admin/parametres", headers=auth(admin_token),
                        json={"appel_sans_reponse_minutes": 1}).status_code == 422
    assert client.patch("/api/admin/parametres", headers=auth(admin_token),
                        json={"rappel_compte_rendu_minutes": 3000}).status_code == 422
    res = client.patch("/api/admin/parametres", headers=auth(admin_token),
                       json={"appel_sans_reponse_minutes": 5, "rappel_compte_rendu_minutes": 30})
    assert res.status_code == 200
    assert res.json()["appel_sans_reponse_minutes"] == 5 and res.json()["rappel_compte_rendu_minutes"] == 30
    pid = _plan(client, demo)
    db.expire_all()
    t0 = _aware(db.get(Plan, pid).declenche_le)
    assert _genres(RappelService(db).rappeler(now=t0 + timedelta(minutes=6)), "agents_sans_reponse")
    _releve(client, demo, pid)
    db.expire_all()
    cr = _cr(db, pid, 2)
    envoyes = RappelService(db).rappeler(now=_aware(cr.demande_le) + timedelta(minutes=31))
    assert ("rappel_compte_rendu", pid, cr.id) in envoyes


def test_exercice_marque_les_rappels(client, demo, db):
    pid = _plan(client, demo, exercice=True)
    db.expire_all()
    t0 = _aware(db.get(Plan, pid).declenche_le)
    RappelService(db).rappeler(now=t0 + timedelta(minutes=16))
    assert _notifs(client, demo("agent.m2.elkseur"), "RAPPEL_APPEL")[0]["message"].startswith("[EXERCICE] ")
    assert _notifs(client, demo("resp.m2.elkseur"), "APPELS_SANS_REPONSE")[0]["message"].startswith("[EXERCICE] ")
    _releve(client, demo, pid)
    db.expire_all()
    cr = _cr(db, pid, 2)
    RappelService(db).rappeler(now=_aware(cr.demande_le) + timedelta(minutes=721))
    assert _notifs(client, demo("pcf.m2.elkseur"), "RAPPEL_COMPTE_RENDU")[0]["message"].startswith("[EXERCICE] ")
    assert _notifs(client, demo("apc.elkseur"), "COMPTES_RENDUS_EN_RETARD")[0]["message"].startswith("[EXERCICE] ")


def test_deux_passages_simultanes_ne_doublent_rien(client, demo, db):
    """Deux planificateurs (deux sessions) au même moment : chaque rappel ne part qu'une fois."""
    from app.core import database

    pid = _plan(client, demo)
    db.expire_all()
    t0 = _aware(db.get(Plan, pid).declenche_le)
    with database.new_session() as autre:
        premier = RappelService(db).rappeler(now=t0 + timedelta(minutes=16))
        second = RappelService(autre).rappeler(now=t0 + timedelta(minutes=16))
    assert _genres(premier, "rappel_agent") and _genres(second, "rappel_agent", "agents_sans_reponse") == []
    assert len(_notifs(client, demo("agent.m2.elkseur"), "RAPPEL_APPEL")) == 1


# ---------------------------------------------------------------------- corrections de la vérification


def test_compte_rendu_du_relevement_jamais_en_retard_pendant_la_phase(client, demo, db):
    """Le compte rendu du relèvement, demandé dès le début de la phase, se rédige au fil de celle-ci : ni rappel au
    PCF ni récapitulatif à l'autorité pendant le relèvement, et l'écran ne le dit pas « en retard »."""
    pid = _plan(client, demo)
    _releve(client, demo, pid)
    db.expire_all()
    urgence = list(db.scalars(select(CompteRenduModule).where(
        CompteRenduModule.plan_id == pid, CompteRenduModule.phase == "urgence")))
    releve = list(db.scalars(select(CompteRenduModule).where(
        CompteRenduModule.plan_id == pid, CompteRenduModule.phase == "rehabilitation")))
    assert urgence and releve
    for cr in urgence:
        cr.etat = "remis"
    db.commit()
    t0 = _aware(releve[0].demande_le)
    service = RappelService(db)
    for minutes in (361, 721, 3000, 7200):
        assert _genres(service.rappeler(now=t0 + timedelta(minutes=minutes)), "rappel_compte_rendu",
                       "recapitulatif") == [], minutes
    assert _notifs(client, demo("apc.elkseur"), "COMPTES_RENDUS_EN_RETARD") == []
    assert _actions(db, pid, "COMPTES_RENDUS_EN_RETARD") == []
    db.expire_all()
    plan = db.get(Plan, pid)
    plan.declenche_le = plan.declenche_le - timedelta(days=5)
    for cr in db.scalars(select(CompteRenduModule).where(CompteRenduModule.plan_id == pid)):
        cr.demande_le = cr.demande_le - timedelta(days=5)
    db.commit()
    data = client.get(f"/api/plans/{pid}/comptes-rendus-retard", headers=auth(demo("apc.elkseur"))).json()
    assert data["comptes_rendus"]
    for ligne in data["comptes_rendus"]:
        assert ligne["phase"] == "rehabilitation" and ligne["au_fil_de_la_phase"] is True
        assert ligne["en_retard"] is False and ligne["signale_autorite"] is False
        assert ligne["module_nom_arabe"]


def test_main_courante_retards_et_appels_selon_les_droits_des_routes(client, demo, db):
    """Comptes rendus en retard : autorité et PCF seulement (la route refuse le PCO). Agents sans réponse : chaque PCO
    ou PCF ne lit que les lignes de son module."""
    pid = _plan(client, demo)
    db.expire_all()
    t0 = _aware(db.get(Plan, pid).declenche_le)
    RappelService(db).rappeler(now=t0 + timedelta(minutes=16))
    _releve(client, demo, pid)
    db.expire_all()
    cr = _cr(db, pid, 2)
    RappelService(db).rappeler(now=_aware(cr.demande_le) + timedelta(minutes=721))
    retards = {"Rappel du compte rendu au PCF", "Comptes rendus en retard signalés à l'autorité"}

    def titres(compte, categorie):
        res = client.get(f"/api/plans/{pid}/main-courante", headers=auth(demo(compte)),
                         params={"categorie": categorie, "limit": 200})
        assert res.status_code == 200, (compte, res.text)
        return res.json()["entrees"]

    assert retards <= {e["titre"] for e in titres("apc.elkseur", "compte_rendu")}
    assert retards <= {e["titre"] for e in titres("pcf.m4.elkseur", "compte_rendu")}
    assert client.get(f"/api/plans/{pid}/comptes-rendus-retard", headers=auth(demo("resp.m2.elkseur"))).status_code == 403
    assert not retards & {e["titre"] for e in titres("resp.m2.elkseur", "compte_rendu")}

    def modules_appels(compte):
        return sorted(e["module_numero"] for e in titres(compte, "module") if e["titre"] == "Agents sans réponse signalés au PCO")

    assert len(modules_appels("apc.elkseur")) > 1
    assert modules_appels("resp.m2.elkseur") == [2]
    assert modules_appels("pcf.m4.elkseur") in ([], [4])
