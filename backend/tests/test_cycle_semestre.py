"""OC-10 (sprint 6) : semestres ORSEC (S1, S2), bascule automatique des désignations à l'échéance, rappel au
secrétaire général et à l'autorité (P/APC ou wali) un mois et demi avant, signalement d'un plan non remis, horloge de démonstration, reprise des
comptes existants.

- D13 (EQ02-349) : plan ORSEC par semestre et changement automatique des désignations au 1er janvier et au 1er juillet.
- D14 (EQ02-350) : rappel au SG et à l'autorité à partir du 15/11 (ou du 15/05) ; plan non remis à l'échéance signalé au SG, à
  l'autorité et à l'administrateur (« la pénalité sera décidée plus tard » : aucune sanction inventée).
Les dates sont toujours fixées (fixture « jour ») : le résultat ne dépend pas du jour où la suite est lancée.
Décret 19-59, art. 43 (règle du 03/12/2026) : les directeurs sont désignés par l'autorité du territoire (P/APC pour une
commune, wali pour la wilaya) ; le SG ne désigne plus.
"""

from datetime import UTC, date, datetime
from types import SimpleNamespace

import pytest
from sqlalchemy import delete, inspect, select, text

from app.core import database
from app.core.access.permissions import ROLES_MODULE
from app.modules.auth.models import User
from app.modules.designations import horloge
from app.modules.designations import periodes as calc
from app.modules.designations.bascule import CycleService
from app.modules.designations.models import AvisPeriode, CycleOrsec, Designation, Periode
from app.modules.journal.models import Journal
from app.modules.redaction.models import FichePlan, PlanOrsec
from tests.conftest import auth
from tests.oc10 import S1_2027, S2_2026, Scene, amizour, appliquer, designations


@pytest.fixture(autouse=True)
def _date_fixe(jour):
    return jour


def _avis(type_: str | None = None) -> list[AvisPeriode]:
    with database.new_session() as session:
        stmt = select(AvisPeriode).order_by(AvisPeriode.id)
        if type_:
            stmt = stmt.where(AvisPeriode.type == type_)
        return list(session.scalars(stmt))


def _journal(action: str) -> list[Journal]:
    with database.new_session() as session:
        return list(session.scalars(select(Journal).where(Journal.action == action)))


def _plan_en_vigueur(s: Scene, version: int = 1) -> int:
    """Plan ORSEC d'Amizour en vigueur pour S2 2026 (rédigé avant ; approuvé par arrêté)."""
    with database.new_session() as session:
        periode = horloge.periode(session, *S2_2026)
        plan = PlanOrsec(territoire_id=s.territoire("Amizour"), niveau="commune", version=version, etat="en_vigueur",
                         ouvert_par_id=s.id("sg"), arrete_numero="7/2026", en_vigueur_le=datetime(2026, 7, 1, tzinfo=UTC),
                         periode_id=periode.id)
        session.add(plan)
        session.commit()
        return plan.id


def _etat_plan(plan_id: int) -> tuple[str, int]:
    with database.new_session() as session:
        plan = session.get(PlanOrsec, plan_id)
        return plan.etat, plan.periode.cle


def test_calcul_des_semestres(client, admin_token):
    assert calc.semestre_de(date(2026, 11, 29)) == (2026, 2)
    assert calc.bornes(2026, 2) == (date(2026, 7, 1), date(2026, 12, 31))
    assert calc.bornes(2027, 1) == (date(2027, 1, 1), date(2027, 6, 30))
    assert calc.suivant(2026, 2) == (2027, 1) and calc.suivant(2027, 1) == (2027, 2)
    assert calc.precedent(2027, 1) == (2026, 2)
    assert calc.fenetre_debut(2027, 1) == date(2026, 11, 15) and calc.fenetre_debut(2027, 2) == date(2027, 5, 15)
    assert calc.libelle(2027, 1) == "ORSEC S1 2027" and calc.code(2) == "S2"
    s = Scene(client, admin_token)
    s.creer("sg", "SG d'Amizour", "secretaire_general")
    etat = client.get("/api/periodes/etat", headers=s.h("sg")).json()
    assert (etat["aujourdhui"], etat["en_cours"]["libelle"], etat["en_cours"]["debut"], etat["en_cours"]["fin"]) == (
        "2026-11-29", "ORSEC S2 2026", "2026-07-01", "2026-12-31")
    assert (etat["prochaine"]["libelle"], etat["prochaine"]["echeance"], etat["prochaine"]["fenetre_debut"]) == (
        "ORSEC S1 2027", "2027-01-01", "2026-11-15")
    assert etat["fenetre_ouverte"] is True and etat["mode_demo"] is False and etat["horloge_avancee"] is False
    assert etat["preparation"] == {"ouverte": True, "periode": etat["prochaine"], "echeance": "2027-01-01", "plan_etat": None}


def test_la_bascule_applique_la_nouvelle_periode_et_est_idempotente(client, admin_token, jour):
    s = amizour(client, admin_token)
    # Le SG ne désigne plus les directeurs : c'est le P/APC (décret 19-59, art. 43).
    assert s.designer("sg", "karim", "directeur_module", module=3).status_code == 403
    assert s.designer("sg", "nadia", "directeur_module", "prochaine", module=3).status_code == 403
    s.designer_ok("apc", "karim", "directeur_module", module=3)
    s.designer_ok("karim", "lila", "responsable_module")
    s.designer_ok("apc", "nadia", "directeur_module", "prochaine", module=3)
    s.designer_ok("nadia", "yacine", "responsable_module", "prochaine")
    # Le 31/12, rien ne bascule encore.
    jour(date(2026, 12, 31))
    assert appliquer()["change"] is False
    assert s.moi("karim")["role_code"] == "directeur_module"
    # Le 01/01/2027 : S1 2027 entre en vigueur.
    jour(date(2027, 1, 1))
    rapport = appliquer()
    assert rapport["periode"] == "ORSEC S1 2027" and rapport["change"] is True
    assert sorted(rapport["entrees_en_vigueur"]) == [
        "Nadia Ouali — Directeur de la Santé et de la Population — PCF du module 3",
        "Yacine Belkacem — Suppléant (PCO) du module 3 — Amizour",
    ]
    assert designations(s.id("karim")) == [(S2_2026, "directeur_module", "terminee")]
    assert designations(s.id("nadia")) == [(S1_2027, "directeur_module", "en_vigueur")]
    # Le groupe des suppléants a une désignation prévue (Yacine) : il remplace l'ancien (Lila finit).
    assert designations(s.id("lila")) == [(S2_2026, "responsable_module", "terminee")]
    assert (s.moi("karim")["role_code"], s.moi("lila")["role_code"]) == ("sans_role", "sans_role")
    assert (s.moi("nadia")["role_code"], s.moi("nadia")["module_numero"]) == ("directeur_module", 3)
    assert s.moi("yacine")["role_code"] == "responsable_module"
    with database.new_session() as session:
        karim = session.scalar(select(Designation).where(Designation.compte_id == s.id("karim")))
        assert (karim.fin_le, karim.motif_fin) == (date(2026, 12, 31), "Fin du semestre")
    # Notification seulement aux comptes dont le rôle change.
    assert "vous êtes désormais Directeur de la Santé" in s.notifs("nadia", "BASCULE_SEMESTRE")[0]["message"]
    assert s.notifs("yacine", "BASCULE_SEMESTRE")
    # Deuxième passage (tâche toutes les minutes) : rien ne change, une seule ligne de journal.
    assert appliquer()["change"] is False
    assert len(_journal("BASCULE_SEMESTRE")) == 1 and len(s.notifs("nadia", "BASCULE_SEMESTRE")) == 1
    etat = client.get("/api/periodes/etat", headers=s.h("nadia")).json()
    assert etat["en_cours"]["libelle"] == "ORSEC S1 2027" and etat["prochaine"]["libelle"] == "ORSEC S2 2027"
    assert etat["fenetre_ouverte"] is False and etat["preparation"] is None


def test_module_sans_designation_reconduit_et_signale(client, admin_token, jour):
    s = amizour(client, admin_token)
    s.designer_ok("apc", "karim", "directeur_module", module=3)
    s.designer_ok("karim", "lila", "responsable_module")
    s.designer_ok("karim", "samir", "agent_module")
    s.designer_ok("apc", "omar", "directeur_module", module=5)
    jour(date(2027, 1, 1))
    rapport = appliquer()
    assert rapport["reconduites"] == 4 and rapport["reconductions"] == [{"territoire": "Amizour", "modules": [3, 5]}]
    for cle, role in (("karim", "directeur_module"), ("lila", "responsable_module"), ("samir", "agent_module"),
                      ("omar", "directeur_module")):
        assert designations(s.id(cle)) == [(S2_2026, role, "terminee"), (S1_2027, role, "reconduite")], cle
        assert s.moi(cle)["role_code"] == role
    with database.new_session() as session:
        copie = session.scalar(select(Designation).where(Designation.compte_id == s.id("karim"), Designation.etat == "reconduite"))
        assert copie.designe_par_id is None and copie.origine_id is not None and copie.motif_fin is None
    # Un seul avis par territoire, avec les modules ; prévenus : SG, P/APC, administrateur ; pas les reconduits.
    [avis] = _avis("reconduction")
    assert avis.modules == [3, 5] and "aucun directeur désigné pour le(s) module(s) 3, 5" in avis.message
    assert "Le président de l'APC ou le wali doit désigner les directeurs." in avis.message
    for cle in ("sg", "apc", "admin"):
        assert len(s.notifs(cle, "RECONDUCTION")) == 1, cle
    assert s.notifs("karim", "BASCULE_SEMESTRE") == [] and s.notifs("samir", "BASCULE_SEMESTRE") == []
    assert client.get("/api/designations/unites", headers=s.h("sg")).status_code == 403
    unites = client.get("/api/designations/unites", headers=s.h("apc")).json()
    assert unites[2]["reconduite"] is True and unites[2]["directeur"]["etat_libelle"] == "Reconduite faute de désignation"
    assert appliquer()["reconduites"] == 0 and len(_avis("reconduction")) == 1


def test_equipe_sans_directeur_garde_ses_droits_a_la_bascule(client, admin_token, demo, jour):
    """Commune de test A : PCO et agents, pas de PCF propre (leur PCF est celui de la wilaya). Personne sur place ne
    peut les désigner : au 1er janvier, ils gardent leurs droits (reconduits)."""
    pco, agent = demo("resp.m1.a"), demo("agent1.m1.a")
    jour(date(2027, 1, 1))
    appliquer()
    for jeton, role in ((pco, "responsable_module"), (agent, "agent_module")):
        moi = client.get("/api/auth/me", headers=auth(jeton)).json()
        assert (moi["role_code"], moi["module_numero"]) == (role, 1)
        assert moi["designation"]["etat"] == "reconduite" and moi["designation"]["periode"]["libelle"] == "ORSEC S1 2027"
    assert client.get("/api/module/alertes", headers=auth(pco)).status_code == 200
    # Commune sans secrétaire général : seuls les administrateurs sont prévenus, avec ce qu'il faut faire.
    with database.new_session() as session:
        avis = session.scalar(select(AvisPeriode).join(AvisPeriode.territoire).where(
            AvisPeriode.type == "reconduction").where(text("territoires.nom = 'Commune A (test)'")))
    assert avis is not None and "Aucun secrétaire général : créez son compte." in avis.message
    assert "Le président de l'APC ou le wali désigne les directeurs." in avis.message
    # Les comptes de démonstration gardent tous un rôle : aucun ne perd ses droits par oubli.
    with database.new_session() as session:
        assert session.scalar(select(User.id).where(User.role_code == "sans_role", User.email.like("%@cadm.dz"))) is None


def test_le_groupe_prevu_remplace_l_ancien_les_autres_groupes_sont_reconduits(client, admin_token, jour):
    s = amizour(client, admin_token)
    s.designer_ok("apc", "karim", "directeur_module", module=3)
    for cle in ("lila", "yacine"):
        s.designer_ok("karim", cle, "responsable_module")
    for cle in ("samir", "kahina"):
        s.designer_ok("karim", cle, "agent_module")
    s.designer_ok("apc", "nadia", "directeur_module", "prochaine", module=3)
    s.designer_ok("nadia", "mourad", "responsable_module", "prochaine")
    jour(date(2027, 1, 1))
    rapport = appliquer()
    assert rapport["reconductions"] == []  # directeur désigné : pas d'avis, elle voit tout dans « Mon équipe »
    assert s.moi("nadia")["role_code"] == "directeur_module" and s.moi("mourad")["role_code"] == "responsable_module"
    for cle in ("karim", "lila", "yacine"):
        assert s.moi(cle)["role_code"] == "sans_role", cle
    for cle in ("samir", "kahina"):
        assert designations(s.id(cle))[-1] == (S1_2027, "agent_module", "reconduite")
        assert s.moi(cle)["role_code"] == "agent_module"
    equipe = client.get("/api/designations/mon-equipe", headers=s.h("nadia")).json()
    assert [d["nom_complet"] for d in equipe["suppleants"]] == ["Mourad Lounis"]
    assert sorted(d["nom_complet"] for d in equipe["agents"]) == ["Kahina Brahimi", "Samir Saidi"]
    assert _avis("reconduction") == []


def test_premier_passage_n_invente_ni_retard_ni_reconduction(client, admin_token):
    s = amizour(client, admin_token)
    s.designer_ok("apc", "karim", "directeur_module", module=3)
    with database.new_session() as session:
        session.execute(delete(CycleOrsec))
        session.commit()
    rapport = appliquer()
    assert rapport["premier_passage"] is True and rapport["periode"] == "ORSEC S2 2026"
    assert _avis("plan_en_retard") == [] and _avis("reconduction") == []
    assert designations(s.id("karim")) == [(S2_2026, "directeur_module", "en_vigueur")]
    # La préparation de S1 2027 est ouverte depuis le 15/11 : le SG reçoit le rappel.
    [rappel] = s.notifs("sg", "RAPPEL_PREPARATION")
    assert "Préparez ORSEC S1 2027" in rappel["message"] and "avant le 01/01/2027" in rappel["message"]
    with database.new_session() as session:
        cycle = session.get(CycleOrsec, 1)
        assert cycle.periode_initiale.libelle == "ORSEC S2 2026" and cycle.periode_appliquee.libelle == "ORSEC S2 2026"


def test_bascule_reportee_pendant_un_plan_declenche_puis_faite_apres_la_levee(client, admin_token, jour):
    from app.modules.plans.models import Plan

    s = amizour(client, admin_token)
    s.designer_ok("apc", "karim", "directeur_module", module=3)
    s.designer_ok("apc", "nadia", "directeur_module", "prochaine", module=3)
    plan = client.post("/api/plans", headers=s.h("apc"), json={"type_code": "C2", "motif": "Crue de l'oued."}).json()
    jour(date(2027, 1, 1))
    rapport = appliquer()
    # La chaîne de commandement ne change pas en pleine crise : Karim reste directeur, Nadia attend.
    assert rapport["bascules_reportees"] == ["Amizour"]
    assert designations(s.id("karim")) == [(S2_2026, "directeur_module", "en_vigueur")]
    assert designations(s.id("nadia")) == [(S1_2027, "directeur_module", "prevue")]
    assert s.moi("karim")["role_code"] == "directeur_module" and s.moi("nadia")["role_code"] == "sans_role"
    [avis] = _avis("bascule_reportee")
    assert avis.regle_le is None and "reste en place jusqu'à la levée" in avis.message
    for cle in ("sg", "apc", "admin"):
        assert len(s.notifs(cle, "BASCULE_REPORTEE")) == 1, cle
    assert appliquer()["bascules_reportees"] == ["Amizour"] and len(_avis("bascule_reportee")) == 1
    # Levée du plan : au passage suivant de la tâche, la bascule se fait et l'avis est réglé.
    with database.new_session() as session:
        session.get(Plan, plan["id"]).etat = "leve"
        session.commit()
    appliquer()
    assert designations(s.id("karim")) == [(S2_2026, "directeur_module", "terminee")]
    assert designations(s.id("nadia")) == [(S1_2027, "directeur_module", "en_vigueur")]
    assert s.moi("nadia")["role_code"] == "directeur_module" and s.moi("karim")["role_code"] == "sans_role"
    assert _avis("bascule_reportee")[0].regle_le is not None
    # Le retard de plan du territoire est constaté au passage qui suit la levée.
    assert [a.territoire.nom for a in _avis("plan_en_retard")] == ["Amizour"]


def test_rappel_au_sg_et_a_l_autorite_une_seule_fois_a_partir_du_15_11(client, admin_token, jour):
    s = Scene(client, admin_token)
    s.creer("sg", "SG d'Amizour", "secretaire_general")
    s.creer("apc", "P/APC d'Amizour", "president_apc")
    s.creer("libre", "Karim Haddad")
    jour(date(2026, 11, 14))
    assert appliquer()["rappels"] == []
    assert s.notifs("sg", "RAPPEL_PREPARATION") == [] and s.notifs("apc", "RAPPEL_PREPARATION") == []
    etat = client.get("/api/periodes/etat", headers=s.h("sg")).json()
    assert etat["fenetre_ouverte"] is False and etat["preparation"] is None
    # Préparation pas encore ouverte : l'autorité ne peut pas désigner pour le prochain semestre ; le SG, jamais.
    assert s.designer("apc", "libre", "directeur_module", "prochaine", module=1).status_code == 422
    assert s.designer("sg", "libre", "directeur_module", "prochaine", module=1).status_code == 403
    jour(date(2026, 11, 15))
    assert appliquer()["rappels"] == ["Amizour"]
    [rappel] = s.notifs("sg", "RAPPEL_PREPARATION")
    assert rappel["message"] == ("Préparez ORSEC S1 2027 : c'est le moment du plan ORSEC, à rédiger avant le 01/01/2027 "
                                 "(bascule automatique ce jour-là). Le président de l'APC ou le wali désigne les directeurs.")
    [rappel] = s.notifs("apc", "RAPPEL_PREPARATION")
    assert rappel["message"] == ("ORSEC S1 2027 se prépare : désignez les directeurs des 13 modules avant le 01/01/2027.")
    assert appliquer()["rappels"] == [] and len(s.notifs("sg", "RAPPEL_PREPARATION")) == 1
    assert len(s.notifs("apc", "RAPPEL_PREPARATION")) == 1
    etat = client.get("/api/periodes/etat", headers=s.h("sg")).json()
    assert etat["fenetre_ouverte"] is True and etat["preparation"]["echeance"] == "2027-01-01"
    # Un SG créé plus tard dans la fenêtre reçoit le rappel au passage suivant.
    s.creer("sg.kseur", "SG d'El Kseur", "secretaire_general", "El Kseur")
    assert appliquer()["rappels"] == ["El Kseur"]


def test_plan_non_remis_signale_en_retard_puis_regularise(client, admin_token, jour):
    s = amizour(client, admin_token)
    s.creer("wali", "Wali de Béjaïa", "wali", "Béjaïa", "wilaya")
    s.creer("apc.kseur", "P/APC d'El Kseur", "president_apc", "El Kseur")
    ancien = _plan_en_vigueur(s)
    jour(date(2027, 1, 1))
    rapport = appliquer()
    assert rapport["retards"] == ["Amizour"]
    [avis] = _avis("plan_en_retard")
    assert avis.message == (
        "Plan ORSEC S1 2027 d'Amizour non remis par le secrétaire général à l'échéance du 01/01/2027 (état : pas encore "
        "ouvert). Le plan doit être remis ; la pénalité sera décidée plus tard. Le plan de S2 2026 reste en vigueur en "
        "attendant.")
    # L'ancien plan reste en vigueur (un territoire n'est jamais sans plan).
    assert _etat_plan(ancien)[0] == "en_vigueur"
    # Visible par le SG, l'autorité (P/APC), le wali et l'administrateur ; pas par le P/APC d'une autre commune.
    for cle in ("sg", "apc", "wali", "admin"):
        lignes = client.get("/api/periodes/avis", headers=s.h(cle), params={"type": "plan_en_retard"}).json()
        assert [(a["territoire_nom"], a["regle"]) for a in lignes] == [("Amizour", False)], cle
    assert client.get("/api/periodes/avis", headers=s.h("apc.kseur")).json() == []
    assert client.get("/api/periodes/avis", headers=s.h("karim")).status_code == 403
    for cle in ("sg", "apc", "admin"):
        assert len(s.notifs(cle, "PLAN_EN_RETARD")) == 1, cle
    assert appliquer()["retards"] == []
    # Le SG remet enfin le plan, l'autorité l'approuve : le retard est régularisé, les mêmes sont prévenus.
    plan = client.post("/api/plans-orsec", headers=s.h("sg"), json={}).json()
    assert plan["periode"]["libelle"] == "ORSEC S1 2027" and plan["plan_futur"] is False
    with database.new_session() as session:
        session.get(PlanOrsec, plan["id"]).etat = "soumis"
        session.commit()
    res = client.post(f"/api/plans-orsec/{plan['id']}/decision", headers=s.h("apc"),
                      json={"approuver": True, "arrete_numero": "3/2027"})
    assert res.status_code == 200 and res.json()["etat"] == "vise_attente"
    res = client.post(f"/api/plans-orsec/{plan['id']}/visa", headers=s.h("wali"), json={"viser": True})
    assert res.status_code == 200 and res.json()["etat"] == "en_vigueur"
    assert _etat_plan(ancien)[0] == "archive"
    assert _avis("plan_en_retard")[0].regle_le is not None
    for cle in ("sg", "apc", "admin"):
        assert len(s.notifs(cle, "PLAN_RETARD_REGULARISE")) == 1, cle
    assert client.get("/api/periodes/avis", headers=s.h("apc")).json()[0]["regle"] is True


def test_plan_approuve_pour_la_prochaine_periode_entre_en_vigueur_a_l_echeance(client, admin_token, jour):
    s = amizour(client, admin_token)
    s.creer("wali", "Wali de Béjaïa", "wali", "Béjaïa", "wilaya")
    ancien = _plan_en_vigueur(s)
    s.designer_ok("apc", "nadia", "directeur_module", "prochaine", module=3)
    # Pendant la préparation, le SG ouvre le plan d'ORSEC S1 2027 : la fiche du module 3 va à Nadia (désignée).
    res = client.post("/api/plans-orsec", headers=s.h("sg"), json={"periode": "prochaine"})
    assert res.status_code == 201, res.text
    plan = res.json()
    assert plan["periode"]["libelle"] == "ORSEC S1 2027" and plan["plan_futur"] is True and plan["echeance"] == "2026-12-31"
    fiche = next(f for f in plan["fiches"] if f["module_numero"] == 3)
    assert fiche["redacteur"] == "Nadia Ouali"
    # Nadia, encore sans rôle, prépare la fiche de son module (droits de préparation) avec les comptes désignés.
    mes_fiches = client.get("/api/fiches/mon-module", headers=s.h("nadia")).json()
    assert [f["id"] for f in mes_fiches] == [fiche["id"]] and mes_fiches[0]["peut_modifier"] is True
    comptes = client.get(f"/api/fiches/{fiche['id']}/comptes", headers=s.h("nadia")).json()
    assert [(c["nom"], c["role"], c["fonction"]) for c in comptes] == [
        ("Ouali", "directeur_module", "Directeur de la Santé et de la Population — PCF du module 3")]
    assert client.get(f"/api/fiches/{fiche['id']}", headers=s.h("nadia")).json()["redacteur_libelle_epoque"] == (
        "Directeur de la Santé et de la Population — PCF du module 3")
    assert client.get(f"/api/fiches/{fiche['id']}/comptes", headers=s.h("karim")).status_code == 403
    # Un second plan pour ce semestre ne s'ouvre pas tant que celui-ci est en cours.
    assert client.post("/api/plans-orsec", headers=s.h("sg"), json={"periode": "prochaine"}).status_code == 409
    # Approuvé avant l'échéance : « approuvé », il n'entre en vigueur qu'au 01/01/2027.
    with database.new_session() as session:
        session.get(PlanOrsec, plan["id"]).etat = "soumis"
        session.commit()
    res = client.post(f"/api/plans-orsec/{plan['id']}/decision", headers=s.h("apc"),
                      json={"approuver": True, "arrete_numero": "40/2026"})
    assert res.status_code == 200 and res.json()["etat"] == "vise_attente"
    res = client.post(f"/api/plans-orsec/{plan['id']}/visa", headers=s.h("wali"), json={"viser": True})
    assert res.status_code == 200 and res.json()["etat"] == "approuve"
    assert res.json()["etat_libelle"] == "Approuvé — en vigueur à l'échéance"
    assert _etat_plan(ancien)[0] == "en_vigueur"
    assert any("il entrera en vigueur le 01/01/2027" in n["message"] for n in s.notifs("sg", "PLAN_APPROUVE"))
    assert client.post("/api/plans-orsec", headers=s.h("sg"), json={"periode": "prochaine"}).status_code == 409
    assert client.get("/api/periodes/etat", headers=s.h("sg")).json()["preparation"]["plan_etat"] == "approuve"
    # Le jour de l'échéance, il entre en vigueur ; l'ancien est archivé ; pas de retard.
    jour(date(2027, 1, 1))
    rapport = appliquer()
    assert rapport["plans_en_vigueur"] == ["Amizour"] and rapport["retards"] == []
    assert _etat_plan(plan["id"]) == ("en_vigueur", S1_2027) and _etat_plan(ancien)[0] == "archive"
    assert _avis("plan_en_retard") == []


def test_horloge_demo_desactivee_par_defaut(client, admin_token):
    s = Scene(client, admin_token)
    s.creer("sg", "SG d'Amizour", "secretaire_general")
    s.creer("libre", "Karim Haddad")
    etat = client.get("/api/admin/horloge", headers=auth(admin_token))
    assert etat.status_code == 200 and etat.json()["active"] is False and etat.json()["en_cours"]["libelle"] == "ORSEC S2 2026"
    vers = {"vers": {"annee": 2027, "semestre": 1}}
    for chemin, corps in (("avancer", vers), ("preparation", vers), ("reelle", {})):
        res = client.post(f"/api/admin/horloge/{chemin}", headers=auth(admin_token), json=corps)
        assert res.status_code == 404 and res.json()["detail"] == "Mode démonstration de l'horloge désactivé sur ce serveur."
        # Autres comptes : refus de la permission, avant même de savoir si le mode est actif.
        assert client.post(f"/api/admin/horloge/{chemin}", headers=s.h("sg"), json=corps).status_code == 403
        assert client.post(f"/api/admin/horloge/{chemin}", headers=s.h("libre"), json=corps).status_code == 403
    assert client.get("/api/admin/horloge", headers=s.h("sg")).status_code == 403
    # Une date simulée enregistrée est ignorée quand le mode est désactivé.
    with database.new_session() as session:
        session.get(CycleOrsec, 1).date_simulee = date(2027, 1, 1)
        session.commit()
    assert client.get("/api/periodes/etat", headers=s.h("sg")).json()["aujourdhui"] == "2026-11-29"


def test_horloge_demo_avance_et_applique_la_vraie_bascule(client, admin_token, monkeypatch):
    monkeypatch.setattr(horloge, "get_settings", lambda: SimpleNamespace(demo_horloge=True))
    s = amizour(client, admin_token)
    s.designer_ok("apc", "karim", "directeur_module", module=3)
    s.designer_ok("karim", "lila", "responsable_module")
    s.designer_ok("apc", "nadia", "directeur_module", "prochaine", module=3)
    s.designer_ok("nadia", "yacine", "responsable_module", "prochaine")
    etat = client.get("/api/admin/horloge", headers=auth(admin_token)).json()
    assert etat["active"] is True and etat["date_simulee"] is None and etat["preparation_date"] is None
    # Un « vers » qui n'est pas le prochain semestre (double clic, deux onglets) : refusé.
    res = client.post("/api/admin/horloge/avancer", headers=auth(admin_token), json={"vers": {"annee": 2027, "semestre": 2}})
    assert res.status_code == 409
    res = client.post("/api/admin/horloge/avancer", headers=auth(admin_token), json={"vers": {"annee": 2027, "semestre": 1}})
    assert res.status_code == 200, res.text
    corps = res.json()
    assert corps["rapport"]["periode"] == "ORSEC S1 2027" and len(corps["rapport"]["entrees_en_vigueur"]) == 2
    assert corps["horloge"]["aujourdhui"] == "2027-01-01" and corps["horloge"]["horloge_avancee"] is True
    # Même résultat que la bascule automatique du 01/01/2027.
    assert designations(s.id("karim")) == [(S2_2026, "directeur_module", "terminee")]
    assert designations(s.id("nadia")) == [(S1_2027, "directeur_module", "en_vigueur")]
    assert designations(s.id("lila")) == [(S2_2026, "responsable_module", "terminee")]
    assert (s.moi("nadia")["role_code"], s.moi("karim")["role_code"]) == ("directeur_module", "sans_role")
    etat = client.get("/api/periodes/etat", headers=s.h("nadia")).json()
    assert (etat["mode_demo"], etat["horloge_avancee"], etat["en_cours"]["libelle"]) == (True, True, "ORSEC S1 2027")
    # Deuxième clic avec le même « vers » : pas de second saut.
    res = client.post("/api/admin/horloge/avancer", headers=auth(admin_token), json={"vers": {"annee": 2027, "semestre": 1}})
    assert res.status_code == 409 and res.json()["detail"] == "L'horloge est déjà en ORSEC S1 2027 : rechargez la page."
    # Facultatif : aller au début de la préparation de S2 2027 (15/05/2027) montre le rappel au SG.
    assert client.get("/api/admin/horloge", headers=auth(admin_token)).json()["preparation_date"] == "2027-05-15"
    res = client.post("/api/admin/horloge/preparation", headers=auth(admin_token), json={"vers": {"annee": 2027, "semestre": 2}})
    assert res.status_code == 200 and res.json()["horloge"]["aujourdhui"] == "2027-05-15"
    assert any("Préparez ORSEC S2 2027" in n["message"] for n in s.notifs("sg", "RAPPEL_PREPARATION"))
    res = client.post("/api/admin/horloge/preparation", headers=auth(admin_token), json={"vers": {"annee": 2027, "semestre": 2}})
    assert res.status_code == 409 and "déjà ouverte" in res.json()["detail"]
    # Retour à l'horloge réelle : rien ne recule.
    res = client.post("/api/admin/horloge/reelle", headers=auth(admin_token), json={})
    assert res.status_code == 200 and res.json()["horloge"]["date_simulee"] is None
    assert "Les désignations déjà basculées restent" in res.json()["message"]
    etat = client.get("/api/periodes/etat", headers=s.h("nadia")).json()
    assert etat["aujourdhui"] == "2026-11-29" and etat["en_cours"]["libelle"] == "ORSEC S1 2027" and etat["horloge_avancee"] is True
    assert s.moi("nadia")["role_code"] == "directeur_module"
    assert [j.details["operation"] for j in sorted(_journal("HORLOGE_DEMO"), key=lambda j: j.id)] == ["avancer", "preparation", "reelle"]
    # Même après coup, le mode désactivé ignore la date simulée, mais la base reste marquée « avancée ».
    monkeypatch.setattr(horloge, "get_settings", lambda: SimpleNamespace(demo_horloge=False))
    etat = client.get("/api/periodes/etat", headers=s.h("nadia")).json()
    assert etat["mode_demo"] is False and etat["horloge_avancee"] is True


def test_plan_en_redaction_reporte_au_semestre_suivant_sans_perte(client, admin_token, jour):
    s = amizour(client, admin_token)
    _plan_en_vigueur(s)
    plan = client.post("/api/plans-orsec", headers=s.h("sg"), json={}).json()
    assert plan["periode"]["libelle"] == "ORSEC S2 2026"
    with database.new_session() as session:
        fiche = session.scalar(select(FichePlan).where(FichePlan.plan_id == plan["id"]).order_by(FichePlan.module_id))
        fiche.missions = ["Mission écrite avant le 1er janvier."]
        session.commit()
    jour(date(2027, 1, 1))
    rapport = appliquer()
    assert rapport["plans_reportes"] == ["Amizour"]
    assert _etat_plan(plan["id"]) == ("en_redaction", S1_2027)
    with database.new_session() as session:
        fiches = list(session.scalars(select(FichePlan).where(FichePlan.plan_id == plan["id"]).order_by(FichePlan.module_id)))
        assert len(fiches) == 13 and fiches[0].missions == ["Mission écrite avant le 1er janvier."]
    [entree] = _journal("PLAN_ORSEC_REPORTE")
    assert entree.objet_id == plan["id"]
    [avis] = _avis("plan_en_retard")
    assert "(état : en rédaction)" in avis.message and "pénalité sera décidée plus tard" in avis.message


def test_retard_distingue_plan_non_remis_et_plan_en_attente_d_approbation(client, admin_token, jour):
    s = amizour(client, admin_token)
    s.creer("sg.akbou", "SG d'Akbou", "secretaire_general", "Akbou")
    _plan_en_vigueur(s)
    plan = client.post("/api/plans-orsec", headers=s.h("sg"), json={}).json()
    with database.new_session() as session:
        p = session.get(PlanOrsec, plan["id"])
        p.etat, p.soumis_le = "soumis", datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
        session.commit()
    jour(date(2027, 1, 1))
    assert sorted(appliquer()["retards"]) == ["Akbou", "Amizour"]
    messages = {a.territoire.nom: a.message for a in _avis("plan_en_retard")}
    # Le SG d'Amizour a remis à temps : c'est l'approbation qui manque, pas de « pénalité » pour lui.
    assert messages["Amizour"] == ("Plan ORSEC S1 2027 d'Amizour remis le 20/12/2026, en attente d'approbation par le "
                                   "président de l'APC. Le plan de S2 2026 reste en vigueur en attendant.")
    assert "pénalité" not in messages["Amizour"]
    assert "non remis par le secrétaire général" in messages["Akbou"] and "pénalité sera décidée plus tard" in messages["Akbou"]


def test_reprise_des_comptes_existants_sans_perte_de_droits(client, demo, db):
    from app.seed import seed

    comptes = list(db.scalars(select(User).where(User.role_code.in_(sorted(ROLES_MODULE)))))
    avant = {u.id: (u.role_code, u.module_id, u.territoire_id) for u in comptes}
    assert len(comptes) > 100
    actives = list(db.scalars(select(Designation).where(Designation.etat == "en_vigueur")))
    par_compte = {d.compte_id: d for d in actives}
    assert set(par_compte) == set(avant)
    for u in comptes:
        d = par_compte[u.id]
        assert (d.role_code, d.module_id, d.territoire_id) == avant[u.id]
        assert d.periode.libelle == "ORSEC S2 2026" and d.designe_par_id is None and d.debut_le == date(2026, 7, 1)
        # Le profil n'est pas déduit à la reprise : l'ancien compte garde le contrôle des numéros d'avant l'OC-10.
        assert u.profil is None
    pcf = next(d for d in actives if d.compte.email == "pcf.m3.elkseur@cadm.dz")
    assert pcf.libelle == "Directeur de la Santé et de la Population — PCF du module 3"
    # Deuxième reprise (redémarrage) : aucun doublon, aucun droit changé.
    nombre = db.scalar(select(text("count(*)")).select_from(Designation))
    assert CycleService(db).reprendre() == []
    seed(db)
    db.expire_all()
    assert db.scalar(select(text("count(*)")).select_from(Designation)) == nombre
    assert {u.id: (u.role_code, u.module_id, u.territoire_id) for u in db.scalars(
        select(User).where(User.id.in_(list(avant))))} == avant
    assert db.scalar(select(Journal).where(Journal.action == "DESIGNATION_REPRISE")) is not None


def test_colonnes_periode_ajoutees_sans_perte(tmp_path):
    from sqlalchemy import create_engine

    moteur = create_engine(f"sqlite:///{tmp_path / 'avant-oc10.db'}")
    with moteur.begin() as conn:
        conn.execute(text("CREATE TABLE plans_orsec_redaction (id INTEGER PRIMARY KEY, territoire_id INTEGER, "
                          "version INTEGER, etat VARCHAR(14), rappel_revision_le TIMESTAMP)"))
        conn.execute(text("CREATE TABLE plans (id INTEGER PRIMARY KEY, territoire_id INTEGER, etat VARCHAR(12))"))
        conn.execute(text("INSERT INTO plans_orsec_redaction (territoire_id, version, etat) VALUES (8, 2, 'en_vigueur')"))
        conn.execute(text("INSERT INTO plans (territoire_id, etat) VALUES (8, 'leve')"))
    database._upgrade_schema(moteur)
    database._upgrade_schema(moteur)
    for table in ("plans_orsec_redaction", "plans"):
        assert "periode_id" in {c["name"] for c in inspect(moteur).get_columns(table)}, table
    with moteur.connect() as conn:
        assert conn.execute(text("SELECT territoire_id, version, etat, periode_id FROM plans_orsec_redaction")).all() == [
            (8, 2, "en_vigueur", None)]
        assert conn.execute(text("SELECT territoire_id, etat, periode_id FROM plans")).all() == [(8, "leve", None)]
    moteur.dispose()


def test_les_plans_existants_sont_rattaches_a_leur_semestre(client, demo, db):
    """Reprise des données (migrations) : plans ORSEC et plans déclenchés sans semestre rattachés, idempotent."""
    from app.migrations import migrer

    plans = list(db.scalars(select(PlanOrsec)))
    assert plans and all(p.periode_id is None for p in plans)  # jeu d'essai créé après le démarrage
    migrer(db)
    db.expire_all()
    for p in db.scalars(select(PlanOrsec)):
        assert p.periode is not None and p.periode.libelle == "ORSEC S2 2026"
    nombre = db.scalar(select(text("count(*)")).select_from(Periode))
    migrer(db)
    assert db.scalar(select(text("count(*)")).select_from(Periode)) == nombre


# ---------------------------------------------------------------------- relecture : bascule reportée, dates, reconduction


def _lever(plan_id: int) -> None:
    from app.modules.plans.models import Plan

    with database.new_session() as session:
        session.get(Plan, plan_id).etat = "leve"
        session.commit()


def test_territoire_bloque_sans_equipe_son_retard_est_signale_apres_la_levee(client, admin_token, jour):
    """Amizour : un SG et un P/APC, aucun compte de module. Plan déclenché à cheval sur le 01/01/2027."""
    s = Scene(client, admin_token)
    s.creer("sg", "SG d'Amizour", "secretaire_general")
    s.creer("apc", "P/APC d'Amizour", "president_apc")
    plan = client.post("/api/plans", headers=s.h("apc"), json={"type_code": "C2", "motif": "Crue de l'oued."}).json()
    jour(date(2027, 1, 1))
    rapport = appliquer()
    # Pas de retard en pleine crise, mais la bascule reportée est signalée (SG, autorité, administrateur).
    assert rapport["retards"] == [] and rapport["bascules_reportees"] == ["Amizour"]
    [avis] = _avis("bascule_reportee")
    assert avis.regle_le is None and "se fera après la levée" in avis.message
    assert len(s.notifs("apc", "BASCULE_REPORTEE")) == 1
    _lever(plan["id"])
    jour(date(2027, 1, 5))
    assert appliquer()["retards"] == ["Amizour"]
    appliquer()
    assert [(a.territoire.nom, a.regle_le) for a in _avis("plan_en_retard")] == [("Amizour", None)]


def test_directeur_prevu_seul_bascule_reportee_signalee_puis_retard(client, admin_token, jour):
    s = amizour(client, admin_token)
    s.designer_ok("apc", "nadia", "directeur_module", "prochaine", module=3)
    plan = client.post("/api/plans", headers=s.h("apc"), json={"type_code": "C2", "motif": "Crue de l'oued."}).json()
    jour(date(2027, 1, 1))
    assert appliquer()["bascules_reportees"] == ["Amizour"]
    assert designations(s.id("nadia")) == [(S1_2027, "directeur_module", "prevue")]
    assert len(s.notifs("sg", "BASCULE_REPORTEE")) == 1
    _lever(plan["id"])
    appliquer()
    assert designations(s.id("nadia")) == [(S1_2027, "directeur_module", "en_vigueur")]
    assert [a.territoire.nom for a in _avis("plan_en_retard")] == ["Amizour"]


def test_bascule_apres_la_levee_dates_de_l_historique_sans_trou(client, admin_token, jour):
    s = amizour(client, admin_token)
    s.designer_ok("apc", "karim", "directeur_module", module=3)
    s.designer_ok("apc", "nadia", "directeur_module", "prochaine", module=3)
    plan = client.post("/api/plans", headers=s.h("apc"), json={"type_code": "C2", "motif": "Crue."}).json()
    jour(date(2027, 1, 1))
    appliquer()
    jour(date(2027, 1, 10))
    _lever(plan["id"])
    appliquer()
    with database.new_session() as session:
        karim = session.scalar(select(Designation).where(Designation.compte_id == s.id("karim")))
        nadia = session.scalar(select(Designation).where(Designation.compte_id == s.id("nadia")))
        # Karim a gardé ses droits de PCF jusqu'à la levée : l'historique le dit.
        assert (karim.etat, karim.fin_le) == ("terminee", date(2027, 1, 9))
        assert (nadia.etat, nadia.debut_le) == ("en_vigueur", date(2027, 1, 10))


def test_plus_de_deux_suppleants_repris_tous_reconduits(client, admin_token, jour):
    """La reprise a gardé trois PCO dans une unité (signalés « à vérifier ») : la bascule n'en retire aucun."""
    s = amizour(client, admin_token)
    s.designer_ok("apc", "karim", "directeur_module", module=1)
    s.designer_ok("karim", "lila", "responsable_module")
    s.designer_ok("karim", "yacine", "responsable_module")
    with database.new_session() as session:
        omar = session.get(User, s.id("omar"))
        omar.role_code, omar.module_id = "responsable_module", s.module(1)
        session.commit()
    appliquer()
    [reprise] = [j for j in _journal("DESIGNATION_REPRISE") if j.details["compte"] == s.id("omar")]
    assert reprise.details["a_verifier"] is True
    jour(date(2027, 1, 1))
    rapport = appliquer()
    assert rapport["non_reconduits"] == []
    for cle in ("lila", "yacine", "omar"):
        assert designations(s.id(cle)) == [(S2_2026, "responsable_module", "terminee"),
                                            (S1_2027, "responsable_module", "reconduite")], cle
        assert s.moi(cle)["role_code"] == "responsable_module", cle


def test_agent_de_l_equipe_de_wilaya_garde_son_role_pendant_le_plan_de_sa_commune(client, admin_token, jour):
    s = Scene(client, admin_token)
    s.creer("sgw", "SG de la wilaya", "secretaire_general", "Béjaïa", "wilaya")
    s.creer("dirw", "Karim Haddad", territoire="Béjaïa", type_="wilaya")
    s.creer("x", "Samir Saidi", territoire="El Kseur", profil="agent")
    s.creer("y", "Kahina Brahimi", territoire="Amizour", profil="agent")
    s.creer("apck", "P/APC d'El Kseur", "president_apc", "El Kseur")
    s.creer("wali", "Wali de Béjaïa", "wali", "Béjaïa", "wilaya")
    # Le SG de la wilaya ne désigne plus les directeurs : c'est le wali.
    assert s.designer("sgw", "dirw", "directeur_module", module=1).status_code == 403
    s.designer_ok("wali", "dirw", "directeur_module", module=1)
    s.designer_ok("dirw", "x", "agent_module")
    s.designer_ok("wali", "dirw", "directeur_module", "prochaine", module=1)
    s.designer_ok("dirw", "y", "agent_module", "prochaine")
    plan = client.post("/api/plans", headers=s.h("apck"), json={"type_code": "C2", "motif": "Crue."})
    assert plan.status_code == 201, plan.text
    jour(date(2027, 1, 1))
    rapport = appliquer()
    # X est appelable par le plan d'El Kseur : il reste agent jusqu'à la levée ; le groupe choisi entre en vigueur.
    assert designations(s.id("x")) == [(S2_2026, "agent_module", "en_vigueur")]
    assert s.moi("x")["role_code"] == "agent_module"
    assert [a for a in rapport["agents_maintenus"] if a.startswith("Samir Saidi")]
    assert designations(s.id("y")) == [(S1_2027, "agent_module", "en_vigueur")]
    assert appliquer()["reconduites"] == 0
    assert designations(s.id("x")) == [(S2_2026, "agent_module", "en_vigueur")]
    jour(date(2027, 1, 4))
    _lever(plan.json()["id"])
    appliquer()
    # Après la levée : X n'est pas dans le groupe choisi pour S1 2027, il n'est pas reconduit.
    assert designations(s.id("x")) == [(S2_2026, "agent_module", "terminee")]
    assert s.moi("x")["role_code"] == "sans_role"
    with database.new_session() as session:
        assert session.scalar(select(Designation.fin_le).where(Designation.compte_id == s.id("x"))) == date(2027, 1, 3)


def test_apres_retour_a_la_date_reelle_les_dates_restent_dans_le_semestre(client, admin_token, monkeypatch):
    monkeypatch.setattr(horloge, "get_settings", lambda: SimpleNamespace(demo_horloge=True))
    s = amizour(client, admin_token)
    s.designer_ok("apc", "karim", "directeur_module", module=3)
    res = client.post("/api/admin/horloge/avancer", headers=auth(admin_token), json={"vers": {"annee": 2027, "semestre": 1}})
    assert res.status_code == 200, res.text
    assert client.post("/api/admin/horloge/reelle", headers=auth(admin_token), json={}).status_code == 200
    d = s.designer_ok("apc", "lila", "directeur_module", module=4)
    assert (d["periode"]["libelle"], d["debut_le"]) == ("ORSEC S1 2027", "2027-01-01")
    # Remplacement de Karim (reconduit en S1 2027) : fin jamais avant le début.
    s.designer_ok("apc", "omar", "directeur_module", module=3)
    with database.new_session() as session:
        karim = session.scalar(select(Designation).join(Periode, Designation.periode_id == Periode.id).where(
            Designation.compte_id == s.id("karim"), Periode.annee == 2027))
        assert (karim.etat, karim.debut_le, karim.fin_le) == ("terminee", date(2027, 1, 1), date(2027, 1, 1))
