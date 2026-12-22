"""Suite 2, tâche 14 : les décisions de l'utilisateur du 14/12 sur les points à faire valider (un test par décision).

1. Un plan d'exercice ne bloque jamais le vrai plan du même type ; l'autorité est invitée à arrêter l'exercice.
2. La levée d'un plan communal rattaché reste au P/APC (le wali ne lève pas).
3. Suivi GPS : le PCO voit aussi les agents venus d'une autre commune en renfort qu'il dirige, pendant ce renfort.
4. Suivi GPS : une position de plus de 30 minutes ne sert pas aux « agents proches » (l'agent reste, sans distance).
5. Suivi GPS : le wali télécharge les traces d'un plan communal rattaché (journalisé, P/APC prévenu).
6. Dictée : la tâche 9 reste telle quelle (rien à tester ici).
7. Exercice d'un autre territoire : 404 partout.
8. Anomalies d'évacuation : autorité, PCO et PCF de la Protection civile ; jamais les agents.
9. Marqueur d'exercice sur les signalements quand le seul plan actif du territoire est un exercice (revu par la
   suite 3, tâche 18 : un signalement de citoyen n'est jamais marqué).
10. Un exercice ne prend jamais de signalement réel.
11. L'avis de levée va à tous les modules mobilisés pendant le plan, même libérés avant.
12. Décisions du PCF : les PCO des modules concernés sont aussi prévenus.
13. KPI : la période affichée glisse d'elle-même pendant une crise (30 s aussi pendant un exercice).
14. Suivi GPS : journaux dans la main courante ; la carte suit le flux en direct (sondage en secours).
15. Délégation : « responsable de module (PCO) » au lieu de « suppléant ».
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from app.core import database
from app.modules.interventions.models import AffectationAgent
from app.modules.journal.models import Journal
from app.modules.notifications import flux
from app.modules.organismes.models import Module
from app.modules.plans.models import Plan
from app.modules.suivi_gps.models import PositionSuivi
from tests.conftest import EVAC_DECL, auth, evac_decl, territoire_id
from tests.test_circuit_pcf_a_pcf import _renfort_valide, _signalement_et_intervention
from tests.test_wali_plans_rattaches import _crise_rattachee

APC, WALI = "apc.elkseur", "wali"
FRONT = Path(__file__).resolve().parents[2] / "frontend" / "src"


def _declencher(client, token, type_code="C4", exercice=False, motif="Feux de forêt sur Djebel Arbalou."):
    return client.post("/api/plans", headers=auth(token),
                       json={**evac_decl(type_code), "type_code": type_code, "motif": motif, "exercice": exercice})


def _plan(client, demo, type_code="C4", exercice=False) -> int:
    res = _declencher(client, demo(APC), type_code, exercice)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _notifs(client, token, evenement=None) -> list[dict]:
    rows = client.get("/api/notifications", headers=auth(token), params={"limit": 200}).json()
    return [n for n in rows if evenement is None or n["evenement"] == evenement]


def _id(client, token) -> int:
    return client.get("/api/auth/me", headers=auth(token)).json()["id"]


def _journal(action, objet_type="plan", objet_id=None) -> list[Journal]:
    with database.new_session() as s:
        stmt = select(Journal).where(Journal.action == action, Journal.objet_type == objet_type)
        if objet_id is not None:
            stmt = stmt.where(Journal.objet_id == objet_id)
        return list(s.scalars(stmt.order_by(Journal.id)))


def _module_id(numero) -> int:
    with database.new_session() as s:
        return s.scalar(select(Module.id).where(Module.numero == numero))


def _position(plan_id, compte_id, numero, fonction="agent", age=timedelta(0), lat=36.684, lng=4.851):
    with database.new_session() as s:
        exercice = bool(s.get(Plan, plan_id).exercice)
        s.add(PositionSuivi(plan_id=plan_id, compte_id=compte_id, fonction=fonction, module_id=_module_id(numero),
                            latitude=lat, longitude=lng, source="carte", releve_le=datetime.now(UTC) - age,
                            recu_le=datetime.now(UTC), exercice=exercice))
        s.commit()


def _signaler(client, demo, description="Le feu avance vers la route nationale."):
    citoyen = demo("citoyen.elkseur")
    res = client.post("/api/signalements", headers=auth(citoyen), data={
        "categorie": "incendie_foret", "description": description,
        "commune_id": str(territoire_id(client, citoyen, "El Kseur")), "latitude": "36.68", "longitude": "4.85",
    })
    assert res.status_code == 201, res.text
    return res.json()["id"]


# ---------------------------------------------------------------------- 1. l'exercice ne bloque pas le plan réel


def test_d1_le_plan_reel_se_declenche_pendant_un_exercice_du_meme_type(client, demo):
    apc = demo(APC)
    exercice = _plan(client, demo, "C4", exercice=True)
    res = _declencher(client, apc, "C4")
    assert res.status_code == 201, res.text
    reel = res.json()["id"]
    assert reel != exercice
    # Les deux restent séparés : chacun garde sa nature.
    assert client.get(f"/api/plans/{exercice}", headers=auth(apc)).json()["exercice"] is True
    assert client.get(f"/api/plans/{reel}", headers=auth(apc)).json()["exercice"] is False
    # L'autorité est invitée à arrêter l'exercice (notification marquée d'exercice, sur le plan d'exercice).
    (note,) = _notifs(client, apc, "EXERCICE_A_ARRETER")
    assert note["objet_type"] == "plan" and note["objet_id"] == exercice and note["message"].startswith("[EXERCICE]")
    (ligne,) = _journal("EXERCICE_A_ARRETER", objet_id=exercice)
    assert ligne.details["plan_reel"] == reel and ligne.details["exercice"] is True
    # Toujours un seul plan réel du type ; un second exercice du type reste refusé (réel ou exercice en cours).
    assert _declencher(client, apc, "C4").status_code == 409
    assert _declencher(client, apc, "C4", exercice=True).status_code == 409


def test_d1_un_plan_reel_sans_exercice_n_invite_personne(client, demo):
    _plan(client, demo, "C4")
    assert _notifs(client, demo(APC), "EXERCICE_A_ARRETER") == []


# ---------------------------------------------------------------------- 2. levée du plan rattaché


def test_d2_la_levee_du_plan_communal_rattache_reste_au_p_apc(client, demo):
    cid, _ = _crise_rattachee(client, demo)
    vu = client.get(f"/api/plans/{cid}", headers=auth(demo(WALI))).json()
    assert vu["peut_gerer"] is True and vu["peut_lever"] is False
    assert client.post(f"/api/plans/{cid}/lever", headers=auth(demo(WALI)),
                       json={"motif": "Décrue constatée."}).status_code == 403
    assert client.get(f"/api/plans/{cid}", headers=auth(demo(APC))).json()["peut_lever"] is True


# ---------------------------------------------------------------------- 3. agents en renfort venus d'une autre commune


def test_d3_le_pco_voit_les_agents_d_une_autre_commune_pendant_le_renfort(client, demo):
    pid = _plan(client, demo)
    iid = _signalement_et_intervention(client, demo)
    aid = _renfort_valide(client, demo, iid)
    agent_local = _id(client, demo("agent.m2.elkseur"))
    res = client.post(f"/api/demandes-renfort/{aid}/envoyer", headers=auth(demo("pcf.m2.elkseur")),
                      json={"agents": [agent_local]})
    assert res.status_code == 200, res.text
    pco = demo("resp.m2.elkseur")
    iid2 = next(i["id"] for i in client.get("/api/interventions", headers=auth(pco)).json()
                if i["module"]["numero"] == 2)
    # Un agent du module 2 de Béjaïa rejoint ce renfort ; un autre agent de Béjaïa n'y est pas.
    venu, absent = _id(client, demo("agent.m2.bejaia")), _id(client, demo("agent2.m2.bejaia"))
    with database.new_session() as s:
        s.add(AffectationAgent(intervention_id=iid2, agent_id=venu))
        s.commit()
    _position(pid, venu, 2)
    _position(pid, absent, 2)

    def visibles(token):
        res = client.get(f"/api/plans/{pid}/suivi", headers=auth(token))
        assert res.status_code == 200, res.text
        return {p["compte_id"] for p in res.json()["positions"]}

    assert venu in visibles(pco) and absent not in visibles(pco)
    # Le PCO d'un autre module ne le voit pas.
    assert venu not in visibles(demo("resp.m1.elkseur"))
    # Fin du renfort pour cet agent (libéré) : il sort de la carte du PCO.
    with database.new_session() as s:
        aff = s.scalars(select(AffectationAgent).where(AffectationAgent.agent_id == venu)).one()
        aff.etat = "termine"
        s.commit()
    assert venu not in visibles(pco)


# ---------------------------------------------------------------------- 4. positions de plus de 30 minutes


def test_d4_agents_proches_sans_les_positions_de_plus_de_30_minutes(client, demo):
    pid = _plan(client, demo)
    ancien, recent = _id(client, demo("agent.m1.elkseur")), _id(client, demo("agent2.m1.elkseur"))
    _position(pid, ancien, 1, age=timedelta(minutes=31))
    _position(pid, recent, 1, age=timedelta(minutes=29))
    agents = client.get("/api/suivi/agents-proches", headers=auth(demo("pcf.elkseur")),
                        params={"latitude": 36.684, "longitude": 4.851}).json()["agents"]
    par_id = {a["id"]: a for a in agents}
    assert par_id[recent]["distance_km"] == 0.0
    # L'agent à la position trop ancienne reste dans la liste, sans distance, avec l'heure de sa position.
    assert par_id[ancien]["distance_km"] is None and par_id[ancien]["position_le"] is not None
    assert agents[0]["id"] == recent


# ---------------------------------------------------------------------- 5. traces d'un plan rattaché pour le wali


def test_d5_le_wali_telecharge_les_traces_d_un_plan_communal_rattache(client, demo):
    cid, _ = _crise_rattachee(client, demo)
    _position(cid, _id(client, demo("resp.m1.elkseur")), 1, fonction="pco")
    wali = auth(demo(WALI))
    assert client.get(f"/api/plans/{cid}/suivi", headers=wali).json()["peut_telecharger"] is True
    res = client.get(f"/api/plans/{cid}/suivi/traces.csv", headers=wali)
    assert res.status_code == 200, res.text
    (ligne,) = _journal("SUIVI_TRACES_TELECHARGEES", objet_id=cid)
    assert ligne.details["par_wali"] is True and ligne.acteur_id == _id(client, demo(WALI))
    (note,) = _notifs(client, demo(APC), "TRACES_SUIVI_TELECHARGEES")
    assert note["objet_id"] == cid and "CSV" in note["message"]
    # Le P/APC télécharge toujours les traces de son plan, sans prévenir personne.
    assert client.get(f"/api/plans/{cid}/suivi/traces.gpx", headers=auth(demo(APC))).status_code == 200
    assert len(_notifs(client, demo(APC), "TRACES_SUIVI_TELECHARGEES")) == 1


def test_d5_sans_rattachement_le_wali_lit_la_carte_sans_telecharger(client, demo):
    pid = _plan(client, demo, "C4")
    _position(pid, _id(client, demo("resp.m1.elkseur")), 1, fonction="pco")
    wali = auth(demo(WALI))
    lecture = client.get(f"/api/plans/{pid}/suivi", headers=wali)
    assert lecture.status_code == 200 and lecture.json()["peut_telecharger"] is False
    assert client.get(f"/api/plans/{pid}/suivi/traces.csv", headers=wali).status_code == 403


# ---------------------------------------------------------------------- 7. exercice d'un autre territoire : 404


def test_d7_exercice_d_un_autre_territoire_404_partout(client, demo, jour):
    res = client.post("/api/exercices", headers=auth(demo(APC)), json={"date_prevue": "2026-12-01", "type_code": "C2"})
    assert res.status_code == 201, res.text
    url = f"/api/exercices/{res.json()['id']}"
    autre_apc, autre_pcf = auth(demo("apc.bejaia")), auth(demo("pcf.bejaia"))
    assert client.post(f"{url}/avis", headers=autre_pcf, json={"avis": "favorable"}).status_code == 404
    assert client.post(f"{url}/arreter", headers=autre_apc).status_code == 404
    assert client.post(f"{url}/lancer", headers=autre_apc, json={}).status_code == 404
    assert client.post(f"{url}/annuler", headers=autre_apc, json={"motif": "autre", "precision": "Essai de contrôle."}
                       ).status_code == 404
    # Un exercice qui n'existe pas : 404 aussi.
    assert client.post("/api/exercices/999999/arreter", headers=auth(demo(APC))).status_code == 404


# ---------------------------------------------------------------------- 8. anomalies d'évacuation


def test_d8_anomalies_lues_par_l_autorite_et_la_protection_civile_pas_par_les_agents(client, demo):
    apc = demo(APC)
    pid = client.post("/api/plans", headers=auth(apc), json={"type_code": "C2", "motif": "Crue de l'oued Soummam.",
                                                              "evacuation": EVAC_DECL}).json()["id"]
    e = client.get(f"/api/plans/{pid}/evacuations", headers=auth(apc)).json()[0]
    res = client.post(f"/api/evacuations/{e['id']}/anomalies", headers=auth(demo("resp.m1.elkseur")),
                      json={"nature": "non_faite", "motif_code": "refus_habitants", "precision": "Famille X rue Y."})
    assert res.status_code == 201, res.text
    url = f"/api/plans/{pid}/anomalies-evacuation"
    for compte in (APC, "resp.m1.elkseur", "pcf.elkseur"):
        assert len(client.get(url, headers=auth(demo(compte))).json()) == 1, compte
    for compte in ("agent.m1.elkseur", "agent.m2.elkseur"):
        res = client.get(url, headers=auth(demo(compte)))
        assert res.status_code in (403, 404) or res.json() == [], compte
        assert "Famille X" not in res.text


# ---------------------------------------------------------------------- 9 et 10. exercice et signalements


def test_d9_signalement_citoyen_jamais_marque_meme_si_le_seul_plan_actif_est_un_exercice(client, demo):
    # Suite 3, tâche 18 : la décision 9 est revue pour la sécurité. Un vrai signalement arrive toujours comme réel.
    _plan(client, demo, "C4", exercice=True)
    sid = _signaler(client, demo)
    notes = [n for n in _notifs(client, demo("resp.m1.elkseur"))
             if n["objet_type"] in ("signalement", "intervention") and n["objet_id"] == sid]
    assert notes and not any(n["message"].startswith("[EXERCICE]") for n in notes)
    lignes = _journal("SIGNALEMENT_CREE", "signalement", sid) + _journal("SIGNALEMENT_CONFIRME", "signalement", sid)
    assert not any((j.details or {}).get("exercice") for j in lignes)


def test_d9_pas_de_marqueur_quand_un_plan_reel_est_actif(client, demo):
    _plan(client, demo, "C4", exercice=True)
    _plan(client, demo, "C2")
    sid = _signaler(client, demo)
    notes = [n for n in _notifs(client, demo("resp.m1.elkseur"))
             if n["objet_type"] == "signalement" and n["objet_id"] == sid]
    assert notes and not any(n["message"].startswith("[EXERCICE]") for n in notes)


def test_d9_pas_de_marqueur_sans_plan(client, demo):
    sid = _signaler(client, demo)
    notes = [n for n in _notifs(client, demo("resp.m1.elkseur"))
             if n["objet_type"] == "signalement" and n["objet_id"] == sid]
    assert notes and not any(n["message"].startswith("[EXERCICE]") for n in notes)


def test_d10_un_exercice_ne_prend_jamais_de_signalement_reel(client, demo):
    pid = _plan(client, demo, "C4", exercice=True)
    sid = _signaler(client, demo)
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=auth(demo("resp.m1.elkseur")),
                       json={"gravite": 3}).status_code == 200
    mc = client.get(f"/api/plans/{pid}/main-courante", headers=auth(demo(APC))).json()["entrees"]
    assert not any(e["categorie"] in ("signalement", "intervention") for e in mc)


# ---------------------------------------------------------------------- 11. avis de levée


def test_d11_avis_de_levee_aux_modules_liberes_avant(client, demo):
    from tests.levee import remettre_comptes_rendus

    apc = demo(APC)
    pid = _plan(client, demo, "C4")
    assert client.post(f"/api/plans/{pid}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 200
    plan = client.get(f"/api/plans/{pid}", headers=auth(apc)).json()
    liberes = sorted({m["numero"] for m in plan["modules"] if m["libere_le"]}
                     - {m["numero"] for m in plan["modules"] if not m["libere_le"]})
    assert liberes, "le passage en relèvement libère au moins un module du plan C4"
    remettre_comptes_rendus(pid)
    assert client.post(f"/api/plans/{pid}/lever", headers=auth(apc), json={"motif": "Feu éteint."}).status_code == 200
    for numero in liberes:
        for compte in (f"resp.m{numero}.elkseur", f"pcf.m{numero}.elkseur" if numero != 1 else "pcf.elkseur"):
            notes = [n for n in _notifs(client, demo(compte), "PLAN_LEVE") if n["objet_id"] == pid]
            assert notes, compte


# ---------------------------------------------------------------------- 12. décisions du PCF


def test_d12_les_pco_des_modules_concernes_sont_prevenus(client, demo):
    pid = _plan(client, demo, "C4")
    res = client.post(f"/api/plans/{pid}/decisions-pcf", headers=auth(demo("pcf.m2.elkseur")),
                      json={"motif_code": "coordonner_modules", "precision": "", "modules": [2, 3]})
    assert res.status_code == 201, res.text
    for compte in ("resp.m2.elkseur", "resp.m3.elkseur", "pcf.m3.elkseur"):
        assert len(_notifs(client, demo(compte), "DECISION_PCF")) == 1, compte
    # Ni l'auteur, ni un module non concerné, ni le PCO d'une autre commune.
    for compte in ("pcf.m2.elkseur", "resp.m1.elkseur", "resp.m3.bejaia"):
        assert _notifs(client, demo(compte), "DECISION_PCF") == [], compte


# ---------------------------------------------------------------------- 13. KPI


def test_d13_kpi_30_secondes_aussi_pendant_un_exercice(client, demo):
    from datetime import date

    from app.modules.kpi.repository import RAFRAICHISSEMENT_CRISE_SECONDES

    _plan(client, demo, "C4", exercice=True)
    aujourdhui = date.today()
    res = client.get("/api/kpi/tableau-de-bord", headers=auth(demo(APC)), params={
        "debut": (aujourdhui - timedelta(days=6)).isoformat(), "fin": aujourdhui.isoformat()})
    assert res.status_code == 200, res.text
    crise = res.json()["crise"]
    assert crise["exercices_actifs"] == 1 and crise["plans_actifs"] == 0
    assert crise["rafraichissement_secondes"] == RAFRAICHISSEMENT_CRISE_SECONDES == 30


def test_d13_la_periode_des_kpi_glisse_pendant_une_crise():
    kpi = (FRONT / "application" / "kpi.ts").read_text(encoding="utf-8")
    assert "export function periodeGlissee" in kpi
    page = (FRONT / "presentation" / "pro" / "pages" / "KpiPage.tsx").read_text(encoding="utf-8")
    assert "periodeGlissee(" in page and "[enCrise]" in page
    assert "useRafraichissement(enCrise, reload, crise.rafraichissement_secondes * 1000)" in page


# ---------------------------------------------------------------------- 14. suivi : main courante et flux


def test_d14_journaux_du_suivi_dans_la_main_courante_selon_les_droits(client, demo):
    pid = _plan(client, demo, "C4")
    assert client.post("/api/suivi/positions", headers=auth(demo("resp.m1.elkseur")),
                       json={"positions": [{"latitude": 36.684, "longitude": 4.851, "source": "carte"}]}
                       ).status_code == 200
    assert client.get(f"/api/plans/{pid}/suivi/traces.csv", headers=auth(demo(APC))).status_code == 200
    url = f"/api/plans/{pid}/main-courante"
    res = client.get(url, headers=auth(demo(APC)), params={"categorie": "suivi"})
    assert res.status_code == 200, res.text
    mc = res.json()["entrees"]
    assert [e["titre"] for e in mc] == ["Suivi en direct commencé", "Traces du suivi téléchargées"]
    assert "36.684" not in str(mc)
    # PCO de la Protection civile : le début de son propre suivi, pas le téléchargement (route réservée à l'autorité).
    mc_pc = client.get(url, headers=auth(demo("pcf.elkseur")), params={"categorie": "suivi"}).json()["entrees"]
    assert [e["titre"] for e in mc_pc] == ["Suivi en direct commencé"]
    # Un autre module ne voit pas le suivi de la Protection civile.
    _engager = client.post(f"/api/plans/{pid}/modules/2/engager", headers=auth(demo("pcf.m2.elkseur")),
                           json={"motif_code": "besoin_pc"})
    assert _engager.status_code == 200, _engager.text
    assert client.get(url, headers=auth(demo("pcf.m2.elkseur")), params={"categorie": "suivi"}).json()["entrees"] == []
    # Le rapport de levée n'en garde qu'un résumé (pas de ligne de chronologie).
    from app.modules.plans.main_courante import ACTIONS_SUIVI

    assert set(ACTIONS_SUIVI) == {"SUIVI_DEBUT", "SUIVI_TRACES_TELECHARGEES", "SUIVI_TRACES_SUPPRIMEES"}


@pytest.fixture
def flux_court(monkeypatch):
    monkeypatch.setattr(flux, "INTERVALLE_S", 0.02)
    monkeypatch.setattr(flux, "DUREE_MAX_S", 0.4)
    monkeypatch.setattr(flux, "MAINTIEN_S", 0.1)
    yield
    flux._ouverts.clear()


def test_d14_le_flux_annonce_les_positions_du_suivi(client, demo, monkeypatch, flux_court):
    pid = _plan(client, demo, "C4")
    compteur = {"n": 0}

    def dernier(territoires, db=None):
        compteur["n"] += 1
        return 1 if compteur["n"] < 3 else 2

    monkeypatch.setattr(flux, "dernier_suivi", dernier)
    texte = client.get("/api/notifications/flux", headers=auth(demo(APC))).text
    assert "event: suivi" in texte and '"dernier_id": 2' in texte
    # Un citoyen ne reçoit jamais cet événement.
    compteur["n"] = 0
    assert "event: suivi" not in client.get("/api/notifications/flux", headers=auth(demo("citoyen.elkseur"))).text
    # Le vrai calcul : la dernière position d'un plan déclenché de ses territoires.
    monkeypatch.undo()
    _position(pid, _id(client, demo("resp.m1.elkseur")), 1, fonction="pco")
    territoires = flux.territoires_du_suivi(_id(client, demo(APC)))
    assert territoires and flux.dernier_suivi(territoires) > 0
    assert flux.territoires_du_suivi(_id(client, demo("citoyen.elkseur"))) is None


def test_d14_la_carte_du_suivi_utilise_le_flux_avec_sondage_en_secours():
    live = (FRONT / "application" / "live.ts").read_text(encoding="utf-8")
    assert "export function useSuiviEnDirect" in live and "useRafraichissement(actif && !ouvert" in live
    carte = (FRONT / "presentation" / "pro" / "suiviGps.tsx").read_text(encoding="utf-8")
    assert "useSuiviEnDirect(" in carte
    lecteur = (FRONT / "data" / "fluxNotifications.ts").read_text(encoding="utf-8")
    assert 'nom === "suivi"' in lecteur


# ---------------------------------------------------------------------- 15. délégation


def test_d15_delegation_dit_responsable_de_module(client, demo):
    res = client.post("/api/delegations", headers=auth(demo(APC)), json={
        "delegue_id": _id(client, demo("agent.m1.elkseur")), "fin": (datetime.now(UTC) + timedelta(days=2)).isoformat(),
        "motif": "absence",
    })
    if res.status_code == 422 and "responsable de module (PCO)" not in res.text:
        pytest.fail(res.text)
    assert "suppléant" not in res.text
    textes = (FRONT / "application" / "i18n" / "delegations.ts").read_text(encoding="utf-8")
    assert "suppléant" not in textes and "نائب" not in textes
    assert "responsables de module (PCO)" in textes and "مسؤولو المقاييس (PCO)" in textes
