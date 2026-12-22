"""Ordre de changement n°08 : deux phases (urgence, relèvement) et compte rendu de chaque module engagé dans
chaque phase ; pas de levée depuis la phase d'urgence.

Contrôle de la levée : le plan ne se lève qu'une fois remis le compte rendu d'intervention de chaque module engagé dans
l'intervention et le compte rendu de relèvement de chaque module mobilisé pour le relèvement (demandé dès le
passage en relèvement, ou à la mobilisation du module pendant la phase)."""

from sqlalchemy import select

from app.modules.organismes.models import ModuleParType
from tests.lire_pdf import texte_continu
from tests.conftest import EVAC_DECL, auth


def _evenements(client, token):
    return [n for n in client.get("/api/notifications", headers=auth(token)).json()]


def _pcf_elkseur(numero: int) -> str:
    return "pcf.elkseur" if numero == 1 else f"pcf.m{numero}.elkseur"


def _attendus(client, demo, pid, autorite="apc.elkseur"):
    return client.get(f"/api/plans/{pid}", headers=auth(demo(autorite))).json()


def _remettre(client, demo, pid, phase=None, sauf=(), autorite="apc.elkseur", pcf=_pcf_elkseur):
    """Chaque PCF remet les comptes rendus attendus du plan (d'une phase, sauf certains modules)."""
    for c in _attendus(client, demo, pid, autorite)["comptes_rendus"]:
        if c["etat"] == "remis" or (phase and c["phase"] != phase) or c["module_numero"] in sauf:
            continue
        res = client.post(f"/api/comptes-rendus/{c['compte_rendu_id']}/remettre", headers=auth(demo(pcf(c["module_numero"]))),
                          json={"actions": f"Actions du module {c['module_numero']}."})
        assert res.status_code == 200, res.text


def test_two_phases_reports_at_the_end_of_each_phase_and_no_lift_from_intervention(client, demo, db):
    apc = demo("apc.elkseur")
    plan = client.post("/api/plans", headers=auth(apc), json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Feux de forêt sur Djebel Arbalou."}).json()
    pid = plan["id"]
    assert plan["phase"] == "urgence"
    # La phase « évaluation et contrôle » n'existe plus ; on ne lève pas depuis l'intervention.
    assert client.post(f"/api/plans/{pid}/phase", headers=auth(apc), json={"phase": "evaluation"}).status_code == 422
    leve = client.post(f"/api/plans/{pid}/lever", headers=auth(apc), json={"motif": "Feu éteint."})
    assert leve.status_code == 409 and "relèvement" in leve.json()["detail"]
    pcf1 = demo("pcf.elkseur")
    assert client.get("/api/comptes-rendus", headers=auth(pcf1)).json() == []

    # Fin de l'intervention : un compte rendu par module engagé (fiche 02 : 1 à 4 et 6 à 13) ; début de la
    # relèvement : un compte rendu par module mobilisé pour elle (4, 6, 7, 9, 11, 12, 13), demandé tout de suite.
    assert client.post(f"/api/plans/{pid}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 200
    mien = client.get("/api/comptes-rendus", headers=auth(pcf1)).json()
    assert [(c["module_numero"], c["phase"], c["rapport"], c["plan_actif"]) for c in mien] == [(1, "urgence", None, True)]
    assert any(n["evenement"] == "COMPTE_RENDU_DEMANDE" and "urgence" in n["message"] for n in _evenements(client, pcf1))
    pcf4 = demo("pcf.m4.elkseur")
    assert sorted(c["phase"] for c in client.get("/api/comptes-rendus", headers=auth(pcf4)).json()) == ["rehabilitation", "urgence"]
    assert any(n["evenement"] == "COMPTE_RENDU_DEMANDE" and "relèvement" in n["message"] and "levé" in n["message"]
               for n in _evenements(client, pcf4))
    # Une phase ne revient pas en arrière ; le plan est déjà en relèvement.
    assert client.post(f"/api/plans/{pid}/phase", headers=auth(apc), json={"phase": "urgence"}).status_code == 409
    assert client.post(f"/api/plans/{pid}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 409
    # Le PCF remet son compte rendu d'urgence avant la levée : l'autorité du plan est prévenue.
    cr = mien[0]["id"]
    ok = client.post(f"/api/comptes-rendus/{cr}/remettre", headers=auth(pcf1), json={"actions": "Extinction de trois foyers."})
    assert ok.status_code == 200 and ok.json()["etat"] == "remis"
    assert any(n["evenement"] == "COMPTE_RENDU_REMIS" for n in _evenements(client, apc))

    # Les autres comptes rendus manquent encore : levée refusée.
    assert client.post(f"/api/plans/{pid}/lever", headers=auth(apc), json={"motif": "Feu éteint."}).status_code == 409
    _remettre(client, demo, pid)
    # Levée : comptes rendus du relèvement, seulement pour les modules qui y sont engagés (module 1 libéré).
    assert client.post(f"/api/plans/{pid}/lever", headers=auth(apc), json={"motif": "Feu éteint, reconstruction lancée."}).status_code == 200
    rapport = next(r for r in client.get("/api/rapports", headers=auth(demo("wali"))).json() if r["plan_id"] == pid)
    general = client.get(f"/api/rapports/{rapport['id']}", headers=auth(demo("wali"))).json()
    phases = {}
    for c in general["comptes_rendus"]:
        phases.setdefault(c["phase"], set()).add(c["module_numero"])
    assert phases["urgence"] == {1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13}
    assert phases["rehabilitation"] == {4, 6, 7, 9, 11, 12, 13} and 1 not in phases["rehabilitation"]
    assert all(c["rapport"] == general["reference"] and c["etat"] == "remis" for c in general["comptes_rendus"])
    assert [c["module_numero"] for c in client.get("/api/comptes-rendus", headers=auth(pcf1)).json()] == [1]


def test_type_table_has_no_evaluation_stage_any_more(client, demo, db):
    assert db.scalar(select(ModuleParType).where(ModuleParType.etape == "evaluation")) is None
    etapes = {e for e in db.scalars(select(ModuleParType.etape))}
    assert etapes == {"urgence", "rehabilitation"}


def test_existing_database_keeps_its_old_lift_reports(client, demo, db):
    """Base d'avant le sprint 5 : les comptes rendus faits à la levée (ancienne table) sont repris avec leur numéro,
    comme comptes rendus de la dernière phase du plan ; un plan en « évaluation » revient en intervention."""
    from sqlalchemy import text

    from app.modules.rapports.models import CompteRenduModule
    from app.seed import _deux_phases

    apc = demo("apc.elkseur")
    leve = client.post("/api/plans", headers=auth(apc), json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Feux (ancienne base)."}).json()
    assert client.post(f"/api/plans/{leve['id']}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 200
    _remettre(client, demo, leve["id"])
    assert client.post(f"/api/plans/{leve['id']}/lever", headers=auth(apc), json={"motif": "Feu éteint."}).status_code == 200
    en_cours = client.post("/api/plans", headers=auth(apc), json={"evacuation": EVAC_DECL, "type_code": "C2", "motif": "Crue (ancienne base)."}).json()
    rapport_id = db.execute(text("SELECT id FROM rapports_levee WHERE plan_id = :p"), {"p": leve["id"]}).scalar_one()
    m1, m4 = (db.execute(text("SELECT id FROM modules WHERE numero = :n"), {"n": n}).scalar_one() for n in (1, 4))
    # État d'avant : pas de compte rendu par phase, l'ancienne table, un plan en « évaluation ».
    db.execute(text("DELETE FROM comptes_rendus_phase"))
    db.execute(text(
        "CREATE TABLE comptes_rendus_module (id INTEGER PRIMARY KEY, rapport_id INTEGER, module_id INTEGER, "
        "redacteur_id INTEGER, etat VARCHAR(16), actions TEXT, ressources_humaines TEXT, moyens_materiels TEXT, "
        "bilan TEXT, difficultes TEXT, remis_le DATETIME, maj_le DATETIME)"))
    db.execute(text(
        "INSERT INTO comptes_rendus_module (id, rapport_id, module_id, etat, actions, ressources_humaines, "
        "moyens_materiels, bilan, difficultes, maj_le) VALUES "
        "(41, :r, :m1, 'remis', 'Trois foyers éteints.', '', '', '', '', CURRENT_TIMESTAMP), "
        "(42, :r, :m4, 'a_rediger', '', '', '', '', '', CURRENT_TIMESTAMP)"), {"r": rapport_id, "m1": m1, "m4": m4})
    db.execute(text("UPDATE plans SET phase = 'evaluation' WHERE id = :p"), {"p": en_cours["id"]})
    db.commit()

    for _ in range(2):  # idempotent : deux démarrages
        _deux_phases(db)
        db.commit()
    repris = sorted(db.scalars(select(CompteRenduModule)), key=lambda c: c.id)
    assert [(c.id, c.plan_id, c.phase, c.module.numero, c.etat) for c in repris] == [
        (41, leve["id"], "rehabilitation", 1, "remis"), (42, leve["id"], "rehabilitation", 4, "a_rediger"),
    ]
    assert repris[0].actions == "Trois foyers éteints."
    assert db.execute(text("SELECT phase FROM plans WHERE id = :p"), {"p": en_cours["id"]}).scalar_one() == "urgence"
    general = client.get(f"/api/rapports/{rapport_id}", headers=auth(demo("wali"))).json()
    assert [(c["id"], c["phase_libelle"]) for c in general["comptes_rendus"]] == [(41, "Relèvement"), (42, "Relèvement")]


def test_report_chronology_is_readable_and_complete_report_is_announced(client, demo, db):
    """La chronologie du rapport n'affiche pas de code brut ; le rapport complet est annoncé dès la levée quand tous les
    comptes rendus sont déjà remis (aucun module engagé en relèvement). Les points de situation, rappels et retards
    (OC-13 C1) ne sont pas repris un à un dans la chronologie : le rapport les résume dans une section à part."""
    from datetime import UTC, timedelta

    from app.modules.organismes.models import ModuleParType
    from app.modules.plans.models import Plan
    from app.modules.plans.points_situation import PointSituationService
    from app.modules.rapports.pdf import rapport_pdf
    from app.modules.rapports.service import ACTION_LIBELLE, ACTIONS_POINT_SITUATION
    from sqlalchemy import delete

    db.execute(delete(ModuleParType).where(ModuleParType.etape == "rehabilitation"))
    db.commit()
    apc = demo("apc.elkseur")
    pid = client.post("/api/plans", headers=auth(apc), json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Feux de forêts (essai)."}).json()["id"]
    # En urgence : un point de situation du module 2, puis rappel et retard de la Protection civile, qui n'a rien envoyé.
    point = client.post(f"/api/plans/{pid}/points-situation", headers=auth(demo("resp.m2.elkseur")),
                        json={"deces": 1, "blesses": 3, "sinistres": 12, "heberges": 8,
                              "precision_moyens": "Barrières posées.",
                              "besoins_modules": [{"module_numero": 3, "missions": ["M3-X-001"],
                                                   "precision": "Deux ambulances."}]})
    assert point.status_code == 201, point.text
    declenche = db.get(Plan, pid).declenche_le
    t0 = declenche if declenche.tzinfo else declenche.replace(tzinfo=UTC)
    assert sorted(PointSituationService(db).rappeler(now=t0 + timedelta(minutes=61))) == [(pid, "rappel"), (pid, "retard")]
    assert client.post(f"/api/plans/{pid}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 200
    for email in ("pcf.elkseur",) + tuple(f"pcf.m{n}.elkseur" for n in range(2, 14)):
        token = demo(email)
        for c in client.get("/api/comptes-rendus", headers=auth(token)).json():
            if c["plan_id"] == pid:
                assert client.post(f"/api/comptes-rendus/{c['id']}/remettre", headers=auth(token),
                                   json={"actions": "Actions menées."}).status_code == 200
    assert client.post(f"/api/plans/{pid}/lever", headers=auth(apc), json={"motif": "Feu éteint."}).status_code == 200
    wali = demo("wali")
    rapport = next(r for r in client.get("/api/rapports", headers=auth(wali)).json() if r["plan_id"] == pid)
    contenu = client.get(f"/api/rapports/{rapport['id']}", headers=auth(wali)).json()["contenu"]
    actions = [e["action"] for e in contenu["chronologie"]]
    assert all(not a.isupper() for a in actions), actions
    assert "Déclenchement du plan" in actions and "Levée du plan" in actions
    # Ni code ni libellé des points de situation dans la chronologie (les libellés servent ailleurs que dans le rapport).
    assert not set(actions) & (set(ACTIONS_POINT_SITUATION) | {ACTION_LIBELLE[a] for a in ACTIONS_POINT_SITUATION})
    points = contenu["points_situation"]
    assert (points["total"], points["rappels"], points["retards"]) == (1, 1, 1)
    assert [(p["module_numero"], p["territoire"], p["deces"], p["blesses"], p["disparus"], p["sinistres"],
             p["heberges"], p["besoins"]) for p in points["derniers"]] == [(2, "El Kseur", 1, 3, 0, 12, 8, "")]
    assert points["derniers"][0]["moyens_engages"] == "Barrières posées." and points["derniers"][0]["moyens"] == []
    assert points["derniers"][0]["besoins_modules"] == [{
        "module_numero": 3, "module_nom": points["derniers"][0]["besoins_modules"][0]["module_nom"],
        "missions": ["Envoyez une ambulance médicalisée au point de rendez-vous."], "precision": "Deux ambulances."}]
    assert points["derniers"][0]["module_nom"] and points["derniers"][0]["cree_le"]
    # Le PDF les résume en bref ; un rapport levé avant (sans la section) reste lisible, sans elle.
    brut = texte_continu(rapport_pdf(contenu, compression=False))
    assert "Points de situation" in brut and "Deux ambulances." in brut and "POINT_SITUATION" not in brut
    assert "Module 3 " in brut and "Barrières posées." in brut
    ancien = texte_continu(rapport_pdf({k: v for k, v in contenu.items() if k != "points_situation"}, compression=False))
    assert "Points de situation" not in ancien and "Chronologie" in ancien
    assert any(n["evenement"] == "RAPPORT_GENERAL_COMPLET" for n in _evenements(client, apc))


# ---------------------------------------------------------------------- contrôle de la levée


def test_lift_is_refused_until_both_phases_reports_are_handed_in(client, demo):
    apc = demo("apc.elkseur")
    pid = client.post("/api/plans", headers=auth(apc), json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Feux sur le Djebel Arbalou."}).json()["id"]
    # En intervention : comptes rendus à venir (demandés au passage en relèvement), levée impossible.
    vue = _attendus(client, demo, pid)
    assert {(c["phase"], c["etat"]) for c in vue["comptes_rendus"]} == {("urgence", "a_venir")}
    assert vue["levee_possible"] is False and "relèvement" in vue["levee_raison"]
    assert client.post(f"/api/plans/{pid}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 200

    vue = _attendus(client, demo, pid)
    par_phase = {}
    for c in vue["comptes_rendus"]:
        par_phase.setdefault(c["phase"], set()).add(c["module_numero"])
        assert c["etat"] == "a_rediger" and c["pcf"] and c["redacteur"]
    assert par_phase == {"urgence": {1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13},
                         "rehabilitation": {4, 6, 7, 9, 11, 12, 13}}
    assert vue["levee_possible"] is False and "19 compte(s) rendu(s)" in vue["levee_raison"]

    # Intervention remise, relèvement pas encore : le refus ne cite que le relèvement, module par module.
    _remettre(client, demo, pid, phase="urgence")
    refus = client.post(f"/api/plans/{pid}/lever", headers=auth(apc), json={"motif": "Feu éteint."})
    assert refus.status_code == 409
    detail = refus.json()["detail"]
    assert "phase de relèvement" in detail and "phase d'urgence" not in detail
    assert "module 4 (" in detail and "module 13 (" in detail and "module 1 (" not in detail

    # Un seul manquant : le message le nomme ; une fois remis, la levée passe.
    _remettre(client, demo, pid, sauf=(13,))
    refus = client.post(f"/api/plans/{pid}/lever", headers=auth(apc), json={"motif": "Feu éteint."})
    assert refus.status_code == 409 and "1 compte(s) rendu(s)" in refus.json()["detail"] and "module 13 (" in refus.json()["detail"]
    _remettre(client, demo, pid)
    vue = _attendus(client, demo, pid)
    assert vue["levee_possible"] is True and vue["levee_raison"] is None
    assert any("peut être levé" in n["message"] for n in _evenements(client, apc))
    leve = client.post(f"/api/plans/{pid}/lever", headers=auth(apc), json={"motif": "Feu éteint."})
    assert leve.status_code == 200 and leve.json()["etat"] == "leve" and leve.json()["levee_possible"] is False
    # Rapport général complet dès la levée.
    assert any(n["evenement"] == "RAPPORT_GENERAL_COMPLET" for n in _evenements(client, apc))


def test_module_mobilised_during_rehabilitation_gets_its_report(client, demo, db):
    """Renfort pendant le relèvement : compte rendu demandé à la mobilisation ; un plan passé en relèvement
    avant le contrôle (sans compte rendu de relèvement demandé) le rattrape au démarrage ou à la levée."""
    from sqlalchemy import text

    from app.core.database import atomic
    from app.modules.organismes.models import Module
    from app.modules.plans.models import Plan
    from app.modules.plans.service import PlanService
    from app.seed import _comptes_rendus_rehabilitation

    apc = demo("apc.elkseur")
    pid = client.post("/api/plans", headers=auth(apc), json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Feux de forêt (renfort)."}).json()["id"]
    assert client.post(f"/api/plans/{pid}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 200
    _remettre(client, demo, pid)
    assert _attendus(client, demo, pid)["levee_possible"] is True

    # Le module 1 revient en renfort pendant le relèvement : son compte rendu de la phase est demandé.
    plan = db.get(Plan, pid)
    with atomic(db):
        PlanService(db)._mobiliser(plan, [db.scalar(select(Module).where(Module.numero == 1))])
    pcf1 = demo("pcf.elkseur")
    assert sorted(c["phase"] for c in client.get("/api/comptes-rendus", headers=auth(pcf1)).json()) == ["rehabilitation", "urgence"]
    assert any("mobilisé pour la phase de relèvement" in n["message"] for n in _evenements(client, pcf1))
    refus = client.post(f"/api/plans/{pid}/lever", headers=auth(apc), json={"motif": "Feu éteint."})
    assert refus.status_code == 409 and "phase de relèvement — module 1 (" in refus.json()["detail"]

    # Plan passé en relèvement avant le contrôle : pas de compte rendu de relèvement demandé.
    db.execute(text("DELETE FROM comptes_rendus_phase WHERE plan_id = :p AND phase = 'rehabilitation'"), {"p": pid})
    db.commit()
    vue = _attendus(client, demo, pid)
    assert {c["etat"] for c in vue["comptes_rendus"] if c["phase"] == "rehabilitation"} == {"non_demande"}
    assert vue["levee_possible"] is False and "pas encore demandé" in vue["levee_raison"]
    # Au démarrage, ils sont demandés (idempotent).
    for _ in range(2):
        _comptes_rendus_rehabilitation(db)
        db.commit()
    assert {c["etat"] for c in _attendus(client, demo, pid)["comptes_rendus"] if c["phase"] == "rehabilitation"} == {"a_rediger"}
    # Sinon, la levée refusée le demande quand même, et la demande reste.
    db.execute(text("DELETE FROM comptes_rendus_phase WHERE plan_id = :p AND phase = 'rehabilitation' AND module_id = "
                    "(SELECT id FROM modules WHERE numero = 4)"), {"p": pid})
    db.commit()
    assert client.post(f"/api/plans/{pid}/lever", headers=auth(apc), json={"motif": "Feu éteint."}).status_code == 409
    assert ("rehabilitation", "a_rediger") in {
        (c["phase"], c["etat"]) for c in client.get("/api/comptes-rendus", headers=auth(demo("pcf.m4.elkseur"))).json()
    }
    _remettre(client, demo, pid)
    assert client.post(f"/api/plans/{pid}/lever", headers=auth(apc), json={"motif": "Feu éteint."}).status_code == 200


def test_module_without_pcf_blocks_the_lift_until_the_account_exists(client, demo, db):
    """Règle sûre : seul le PCF rédige ; sans compte de PCF sur le territoire, la levée reste bloquée et le message
    demande de créer le compte."""
    from app.modules.auth.models import User

    pcf4 = db.scalar(select(User).where(User.email == "pcf.m4.elkseur@cadm.dz"))
    pcf4.actif = False
    db.commit()
    apc = demo("apc.elkseur")
    pid = client.post("/api/plans", headers=auth(apc), json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Feux (module sans PCF)."}).json()["id"]
    assert client.post(f"/api/plans/{pid}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 200
    _remettre(client, demo, pid, sauf=(4,))
    vue = _attendus(client, demo, pid)
    sans = [c for c in vue["comptes_rendus"] if not c["pcf"]]
    assert {(c["phase"], c["module_numero"]) for c in sans} == {("urgence", 4), ("rehabilitation", 4)}
    refus = client.post(f"/api/plans/{pid}/lever", headers=auth(apc), json={"motif": "Feu éteint."})
    assert refus.status_code == 409
    detail = refus.json()["detail"]
    assert "Aucun compte de PCF" in detail and "El Kseur" in detail and "créez-le" in detail
    # Le compte du PCF est (re)créé : il trouve ses comptes rendus, les remet, et le plan se lève.
    pcf4.actif = True
    db.commit()
    assert len(client.get("/api/comptes-rendus", headers=auth(demo("pcf.m4.elkseur"))).json()) == 2
    _remettre(client, demo, pid)
    assert client.post(f"/api/plans/{pid}/lever", headers=auth(apc), json={"motif": "Feu éteint."}).status_code == 200
