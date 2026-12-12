"""OC-13 C6 (D42) retiré par L1 (11/12) : « les modules qui ne sont pas prévus pour le type n'interviennent pas ».
La route POST /api/plans/{id}/modules n'existe plus ; les lignes supplémentaires d'avant L1 (et les modules libérés puis
mobilisés de nouveau) restent lues par la fiche du plan, l'historique, les effectifs, la main courante et le rapport.

Plan de feux de forêt (C4) à El Kseur : modules prévus en urgence 1, 2, 3, 4, 7, 8, 10, 12, 13 ; au relèvement 4, 7, 8,
12, 13. Le module 5 (solidarité) n'est prévu dans aucune des deux phases."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.core import database
from app.modules.auth.models import User
from app.modules.journal.service import journaliser
from app.modules.organismes.models import Module, ModuleParType
from app.modules.plans.models import ModuleMobilise, Participation, Plan
from app.modules.plans.service import PlanService
from tests.conftest import EVAC_DECL, auth
from tests.levee import remettre_comptes_rendus

MOTIF = "Familles sinistrées à reloger et à ravitailler."
MOTIF_REPRISE = "Reprise du feu sur le versant est : le module reprend ses missions."


def _plan(client, demo, exercice=False):
    res = client.post("/api/plans", headers=auth(demo("apc.elkseur")),
                      json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Feux de forêt sur Djebel Arbalou.", "exercice": exercice})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _ajouter(client, token, pid, numero=5, motif=MOTIF):
    """Ancienne mobilisation d'un module supplémentaire, telle que D42 l'écrivait avant L1 (la route est retirée) :
    ligne marquée supplémentaire, engagée, agents appelés, journal. Renvoie la fiche du plan relue."""
    with database.new_session() as session:
        plan = session.get(Plan, pid)
        apc = session.scalar(select(User).where(User.email == "apc.elkseur@cadm.dz"))
        module = session.scalar(select(Module).where(Module.numero == numero))
        PlanService(session)._mobiliser(plan, [module])
        ligne = session.scalars(select(ModuleMobilise).where(ModuleMobilise.plan_id == pid,
                                                              ModuleMobilise.module_id == module.id)
                                .order_by(ModuleMobilise.id.desc())).first()
        ligne.supplementaire, ligne.motif, ligne.mobilise_par_id, ligne.etat = True, motif, apc.id, "engage"
        journaliser(session, apc, "PLAN_MODULE_SUPPLEMENTAIRE", "plan", pid, module=numero, motif=motif, phase=plan.phase)
        session.commit()
    return client.get(f"/api/plans/{pid}", headers=auth(token))


def _notifs(client, token, evenement):
    return [n for n in client.get("/api/notifications", headers=auth(token)).json() if n["evenement"] == evenement]


def _module(plan, numero):
    return next((m for m in plan["modules"] if m["numero"] == numero), None)


def test_la_route_du_module_supplementaire_est_retiree(client, demo, db):
    lignes_avant = db.scalar(select(func.count()).select_from(ModuleParType))
    pid = _plan(client, demo)
    apc = demo("apc.elkseur")
    for corps in ({"module_numero": 5, "motif": MOTIF}, {"module_numero": 5, "motif_code": "ampleur"}):
        assert client.post(f"/api/plans/{pid}/modules", headers=auth(apc), json=corps).status_code in (404, 405)
    plan = client.get(f"/api/plans/{pid}", headers=auth(apc)).json()
    assert _module(plan, 5) is None and not any(m["supplementaire"] for m in plan["modules"])
    assert _notifs(client, demo("pcf.m5.elkseur"), "MODULE_SUPPLEMENTAIRE") == []
    assert not hasattr(PlanService, "mobiliser_module")
    assert db.scalar(select(func.count()).select_from(ModuleParType)) == lignes_avant


def test_ancienne_ligne_supplementaire_toujours_lue(client, demo):
    pid = _plan(client, demo)
    res = _ajouter(client, demo("apc.elkseur"), pid)
    assert res.status_code == 200, res.text
    m5 = _module(res.json(), 5)
    assert m5["supplementaire"] is True and m5["motif"] == MOTIF and m5["libere_le"] is None and m5["etat"] == "engage"
    assert _module(res.json(), 2)["supplementaire"] is False
    # Le PCO du module rend compte comme les autres (D37).
    point = client.post(f"/api/plans/{pid}/points-situation", headers=auth(demo("resp.m5.elkseur")), json={"heberges": 40})
    assert point.status_code == 201, point.text
    # Au relèvement, l'ancienne ligne reste mobilisée (comme avant L1).
    plan = client.post(f"/api/plans/{pid}/phase", headers=auth(demo("apc.elkseur")), json={"phase": "rehabilitation"}).json()
    assert _module(plan, 5)["libere_le"] is None and _module(plan, 2)["libere_le"] is not None


# ---------------------------------------------------------------------- module libéré puis mobilisé de nouveau
# Chaque mobilisation garde sa ligne et chaque appel sa participation (historique entier) ; la fiche du plan, les
# effectifs et le rapport de levée n'affichent qu'une entrée par module, et chaque agent une seule fois par module.


def _appels(client, token, pid):
    """Appels de l'agent sur ce plan, du plus récent au plus ancien."""
    return [a for a in client.get("/api/agents/moi/appels", headers=auth(token)).json() if a["plan"]["id"] == pid]


def _appel(client, token, pid):
    return _appels(client, token, pid)[0]


def _effectifs_module(client, token, pid, numero):
    effectifs = client.get(f"/api/plans/{pid}/effectifs", headers=auth(token)).json()
    return effectifs, [m for m in effectifs["modules"] if m["numero"] == numero]


def _lignes_module(db, pid, numero):
    module_id = db.scalar(select(Module.id).where(Module.numero == numero))
    return db.scalars(select(ModuleMobilise).where(ModuleMobilise.plan_id == pid, ModuleMobilise.module_id == module_id)
                      .order_by(ModuleMobilise.id)).all()


def _module_2_libere_puis_repris(client, demo, db=None, engage_depuis=None):
    """Plan C4 : un agent du module 2 confirme, l'autre se dit indisponible ; le passage en relèvement libère le module
    2 (prévu seulement en urgence), que l'autorité mobilise de nouveau avec un motif. `engage_depuis` : durée
    d'engagement du module en urgence (on recule son heure de mobilisation)."""
    pid = _plan(client, demo)
    apc, agent, agent2 = demo("apc.elkseur"), demo("agent.m2.elkseur"), demo("agent2.m2.elkseur")
    premiers = (_appel(client, agent, pid)["id"], _appel(client, agent2, pid)["id"])
    res = client.post(f"/api/participations/{premiers[0]}/confirmer", headers=auth(agent))
    assert res.status_code == 200, res.text
    res = client.post(f"/api/participations/{premiers[1]}/indisponible", headers=auth(agent2))
    assert res.status_code == 200, res.text
    if engage_depuis is not None:
        (ligne,) = _lignes_module(db, pid, 2)
        ligne.mobilise_le = datetime.now(UTC) - engage_depuis
        db.commit()
    plan = client.post(f"/api/plans/{pid}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).json()
    assert _module(plan, 2)["libere_le"] is not None
    avant, (m2_avant,) = _effectifs_module(client, apc, pid, 2)
    assert m2_avant["mobilise"] is False and sorted(a["etat"] for a in m2_avant["agents"]) == ["indisponible", "libere"]
    res = _ajouter(client, apc, pid, numero=2, motif=MOTIF_REPRISE)
    assert res.status_code == 200, res.text
    return {"pid": pid, "plan": res.json(), "avant": avant, "m2_avant": m2_avant, "premiers": premiers}


def test_un_module_libere_puis_repris_garde_son_historique(client, demo, db):
    r = _module_2_libere_puis_repris(client, demo)
    pid, avant, m2_avant = r["pid"], r["avant"], r["m2_avant"]
    apc, agent = demo("apc.elkseur"), demo("agent.m2.elkseur")
    # Fiche du plan : une seule entrée pour le module 2, sa mobilisation en cours, marquée supplémentaire.
    m2 = [m for m in r["plan"]["modules"] if m["numero"] == 2]
    assert len(m2) == 1
    assert m2[0]["libere_le"] is None and m2[0]["supplementaire"] is True and m2[0]["motif"] == MOTIF_REPRISE
    # En base : deux mobilisations ; la première (prévue pour l'urgence) reste libérée, telle qu'elle était.
    lignes = _lignes_module(db, pid, 2)
    assert [(mm.libere_le is None, mm.supplementaire, mm.motif) for mm in lignes] == [
        (False, False, None), (True, True, MOTIF_REPRISE)]
    # Effectifs : le module est mobilisé ; chaque agent une seule fois, avec son nouvel appel (libéré ou indisponible,
    # il est de nouveau appelable).
    apres, (m2_apres,) = _effectifs_module(client, apc, pid, 2)
    assert m2_apres["mobilise"] is True
    assert len({a["agent"] for a in m2_apres["agents"]}) == len(m2_apres["agents"]) == 2
    assert all(a["etat"] == "appele" and a["confirme_le"] is None for a in m2_apres["agents"])
    assert (m2_apres["appeles"], m2_apres["confirmes"], m2_apres["indisponibles"], m2_apres["liberes"]) == (2, 0, 0, 0)
    anciens = {a["participation_id"] for a in m2_avant["agents"]}
    assert anciens == set(r["premiers"])
    assert anciens.isdisjoint(a["participation_id"] for a in m2_apres["agents"])
    assert apres["total_appeles"] == avant["total_appeles"]
    # Les premiers appels gardent leur réponse : présence de l'un, indisponibilité de l'autre.
    db.expire_all()
    premiers = [db.get(Participation, i) for i in r["premiers"]]
    assert [(p.etat, p.confirme_le is not None) for p in premiers] == [("libere", True), ("indisponible", True)]
    assert db.scalar(select(func.count()).select_from(Participation)
                     .where(Participation.plan_id == pid, Participation.module_id == lignes[0].module_id)) == 4
    # L'agent voit ses deux appels (le plus récent d'abord) ; il répond au nouveau, pas à l'ancien (libéré).
    appels = _appels(client, agent, pid)
    assert [a["etat"] for a in appels] == ["appele", "libere"] and appels[1]["id"] == r["premiers"][0]
    assert len(_notifs(client, agent, "APPEL")) == 2
    assert client.post(f"/api/participations/{appels[1]['id']}/confirmer", headers=auth(agent)).status_code == 409
    assert client.post(f"/api/participations/{appels[0]['id']}/confirmer", headers=auth(agent)).status_code == 200
    # Comptes rendus : celui d'urgence (déjà demandé) et un seul de relèvement, pas de demande en double.
    phases = sorted(c["phase"] for c in client.get("/api/comptes-rendus", headers=auth(demo("pcf.m2.elkseur"))).json())
    assert phases == ["rehabilitation", "urgence"]


def test_une_reponse_au_premier_appel_ne_vaut_pas_pour_le_second(client, demo, db):
    """Réponse hors ligne faite au premier appel, reçue après la reprise du module : refusée (409). Elle ne touche pas
    au nouvel appel, qui attend la réponse de l'agent."""
    pid = _plan(client, demo)
    apc, agent = demo("apc.elkseur"), demo("agent.m2.elkseur")
    premier = _appel(client, agent, pid)
    t0 = datetime.now(UTC)  # le téléphone, hors ligne, répond au premier appel (heure du téléphone)

    def hors_ligne(action, secondes):
        corps = {"action_id": str(uuid.uuid4()), "fait_le": (t0 + timedelta(seconds=secondes)).isoformat(),
                 "envoye_le": datetime.now(UTC).isoformat()}
        return client.post(f"/api/participations/{premier['id']}/{action}", headers=auth(agent), json=corps)

    assert client.post(f"/api/plans/{pid}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 200
    assert hors_ligne("confirmer", 0).status_code == 409  # module libéré
    assert _ajouter(client, apc, pid, numero=2, motif=MOTIF_REPRISE).status_code == 200
    # Le téléphone se reconnecte et envoie une autre réponse faite avant la reprise : toujours le premier appel.
    assert hors_ligne("indisponible", 1).status_code == 409
    nouveau = _appel(client, agent, pid)
    assert nouveau["id"] != premier["id"] and nouveau["etat"] == "appele" and nouveau["confirme_le"] is None
    db.expire_all()
    p = db.get(Participation, premier["id"])
    assert p.etat == "libere" and p.confirme_le is None
    # Le nouvel appel reçoit sa propre réponse.
    assert client.post(f"/api/participations/{nouveau['id']}/confirmer", headers=auth(agent)).status_code == 200


LIBERE = "Refusé : votre module a été libéré de ce plan."
REPRIS = "Refusé : cet appel est terminé, votre module a été mobilisé de nouveau. Répondez au nouvel appel."


def test_reponse_a_un_appel_termine_renvoie_vers_le_nouvel_appel(client, demo):
    """Une réponse à l'ancien appel reste refusée (409). Module libéré : le message le dit. Module mobilisé de nouveau,
    nouvel appel en attente : le message renvoie l'agent vers ce nouvel appel. Nouvel appel déjà répondu : le message
    d'origine revient."""
    pid = _plan(client, demo)
    apc, agent = demo("apc.elkseur"), demo("agent.m2.elkseur")
    premier = _appel(client, agent, pid)["id"]

    def confirmer(appel_id):
        return client.post(f"/api/participations/{appel_id}/confirmer", headers=auth(agent))

    assert client.post(f"/api/plans/{pid}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 200
    res = confirmer(premier)
    assert res.status_code == 409 and res.json()["detail"] == LIBERE
    assert _ajouter(client, apc, pid, numero=2, motif=MOTIF_REPRISE).status_code == 200
    res = confirmer(premier)
    assert res.status_code == 409 and res.json()["detail"] == REPRIS
    # Réponse hors ligne faite au premier appel : même refus, même message.
    corps = {"action_id": str(uuid.uuid4()), "fait_le": datetime.now(UTC).isoformat(),
             "envoye_le": datetime.now(UTC).isoformat()}
    res = client.post(f"/api/participations/{premier}/indisponible", headers=auth(agent), json=corps)
    assert res.status_code == 409 and res.json()["detail"] == REPRIS
    nouveau = _appel(client, agent, pid)
    assert nouveau["id"] != premier and nouveau["etat"] == "appele"
    assert confirmer(nouveau["id"]).status_code == 200
    res = confirmer(premier)
    assert res.status_code == 409 and res.json()["detail"] == LIBERE


# ---------------------------------------------------------------------- effectifs : territoire du plan
# Les effectifs donnent le nom et le téléphone des agents appelés. Un PCO ou un PCF n'y a accès que pour un plan de son
# territoire (la commune et sa wilaya, ou la wilaya et ses communes), et seulement si son module est mobilisé.


def _effectifs(client, token, pid):
    return client.get(f"/api/plans/{pid}/effectifs", headers=auth(token))


def test_effectifs_reserves_aux_modules_du_territoire_du_plan(client, demo):
    pid = _plan(client, demo)
    # Module 2 mobilisé à El Kseur : son PCO et son PCF d'El Kseur lisent, celui de la wilaya aussi.
    for compte in ("resp.m2.elkseur", "pcf.m2.elkseur", "directeur.m2"):
        res = _effectifs(client, demo(compte), pid)
        assert res.status_code == 200, (compte, res.text)
        assert any(m["numero"] == 2 for m in res.json()["modules"])
    # Même module, autre commune (Béjaïa) : le plan d'El Kseur n'existe pas pour eux.
    for compte in ("resp.m2.bejaia", "pcf.m2.bejaia"):
        res = _effectifs(client, demo(compte), pid)
        assert res.status_code == 404 and res.json()["detail"] == "Plan introuvable.", (compte, res.text)
    # Module 5, non prévu pour les feux de forêt : refusé (403) à El Kseur tant qu'il n'est pas mobilisé.
    assert _effectifs(client, demo("resp.m5.elkseur"), pid).status_code == 403


def test_effectifs_ancien_module_supplementaire_reste_au_territoire_du_plan(client, demo):
    pid = _plan(client, demo)
    assert _ajouter(client, demo("apc.elkseur"), pid).status_code == 200
    # Le module 5 ajouté par l'autorité d'El Kseur : son PCO d'El Kseur lit les effectifs, pas celui de Béjaïa.
    res = _effectifs(client, demo("resp.m5.elkseur"), pid)
    assert res.status_code == 200, res.text
    assert next(m for m in res.json()["modules"] if m["numero"] == 5)["mobilise"] is True
    for compte in ("resp.m5.bejaia", "pcf.m5.bejaia"):
        assert _effectifs(client, demo(compte), pid).status_code == 404, compte


def test_points_de_situation_du_module_repris(client, demo):
    """Le PCO du module 2 rend compte en urgence, plus pendant sa libération, de nouveau après la reprise (D37)."""
    pid = _plan(client, demo)
    apc, pco = demo("apc.elkseur"), demo("resp.m2.elkseur")

    def point(heberges):
        return client.post(f"/api/plans/{pid}/points-situation", headers=auth(pco), json={"heberges": heberges})

    assert point(10).status_code == 201
    assert client.post(f"/api/plans/{pid}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 200
    assert point(20).status_code == 403
    assert _ajouter(client, apc, pid, numero=2, motif=MOTIF_REPRISE).status_code == 200
    assert point(30).status_code == 201
    lus = client.get(f"/api/plans/{pid}/points-situation", headers=auth(pco)).json()
    assert [p["heberges"] for p in lus] == [30, 10]
    bilan = client.get(f"/api/plans/{pid}/bilan", headers=auth(apc)).json()
    assert [p["heberges"] for p in bilan["derniers_points"] if p["module_numero"] == 2] == [30]


def _rapport(client, token, plan_id):
    resume = next(r for r in client.get("/api/rapports", headers=auth(token)).json() if r["plan_id"] == plan_id)
    return client.get(f"/api/rapports/{resume['id']}", headers=auth(token)).json()


def _lever(client, demo, pid):
    remettre_comptes_rendus(pid)  # la levée exige les comptes rendus des deux phases
    res = client.post(f"/api/plans/{pid}/lever", headers=auth(demo("apc.elkseur")),
                      json={"motif": "Feu éteint, retour au calme."})
    assert res.status_code == 200, res.text
    return _rapport(client, demo("wali"), pid)["contenu"]


def test_rapport_de_levee_module_repris_liste_une_seule_fois(client, demo):
    pid = _module_2_libere_puis_repris(client, demo)["pid"]
    contenu = _lever(client, demo, pid)
    assert [m["numero"] for m in contenu["modules"]].count(2) == 1
    m2 = next(m for m in contenu["modules"] if m["numero"] == 2)
    assert m2["supplementaire"] is True and m2["motif"] == MOTIF_REPRISE
    # Chaque agent une seule fois, avec ses réponses des deux appels : présent (il a confirmé le premier) et
    # indisponible (l'autre), même s'ils n'ont pas répondu au second.
    assert m2["appeles"] == len(m2["agents"]) == len({a["nom"] for a in m2["agents"]}) == 2
    assert sorted(a["etat"] for a in m2["agents"]) == ["indisponible", "present"]
    assert (m2["confirmes"], m2["indisponibles"]) == (1, 1)
    assert all(m["supplementaire"] is False and m["motif"] is None for m in contenu["modules"] if m["numero"] != 2)
    # Effectifs non doublés : agents distincts, chacun compté dans un seul module.
    for cle in ("appeles", "confirmes", "indisponibles"):
        assert contenu["effectifs"][cle] == sum(m[cle] for m in contenu["modules"])


def test_rapport_de_levee_garde_la_premiere_periode(client, demo, db):
    """Module 2 engagé 4 heures en urgence, libéré, mobilisé de nouveau ; l'agent présent pendant l'urgence ne répond pas
    au nouvel appel. Le rapport garde sa présence et additionne les deux périodes d'engagement du module."""
    r = _module_2_libere_puis_repris(client, demo, db, engage_depuis=timedelta(hours=4))
    pid = r["pid"]
    contenu = _lever(client, demo, pid)
    m2 = next(m for m in contenu["modules"] if m["numero"] == 2)
    assert 239 <= m2["duree_minutes"] <= 241, m2["duree_minutes"]
    # Première mobilisation (il y a 4 heures), dernière libération (la levée).
    debut = datetime.fromisoformat(m2["mobilise_le"])
    assert abs(debut - (datetime.now(UTC) - timedelta(hours=4))) < timedelta(minutes=1)
    fin, levee = datetime.fromisoformat(m2["libere_le"]), datetime.fromisoformat(contenu["plan"]["leve_le"])
    assert abs(fin - levee) < timedelta(seconds=5)
    assert m2["confirmes"] == 1 and "present" in [a["etat"] for a in m2["agents"]]
    assert contenu["effectifs"]["confirmes"] == 1
    assert [e["action"] for e in contenu["chronologie"]].count("Agent présent") == 1
    # Deux lignes en base, la première avec sa durée d'urgence intacte.
    db.expire_all()
    lignes = _lignes_module(db, pid, 2)
    assert len(lignes) == 2 and all(mm.libere_le is not None for mm in lignes)


def test_rapport_de_levee_libelle_du_module_supplementaire(client, demo):
    pid = _plan(client, demo)
    apc = demo("apc.elkseur")
    assert _ajouter(client, apc, pid).status_code == 200
    assert client.post(f"/api/plans/{pid}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 200
    contenu = _lever(client, demo, pid)
    m5 = next(m for m in contenu["modules"] if m["numero"] == 5)
    assert m5["supplementaire"] is True and m5["motif"] == MOTIF and m5["etat"] == "engage"
    # Chronologie lisible : le libellé de l'action, pas son code.
    actions = [e["action"] for e in contenu["chronologie"]]
    assert "Module supplémentaire mobilisé par l'autorité" in actions
    assert "PLAN_MODULE_SUPPLEMENTAIRE" not in actions
