"""Suite, tâche 13 : suivi en direct des PCO, des PCF et des agents pendant un plan déclenché (choix de
l'application, loi 25-11).

Plan de feux de forêt (C4) à El Kseur : la Protection civile (module 1) est engagée dès le déclenchement, les autres
modules mobilisés sont en attente (L1).
"""

import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from app import tasks
from app.core import database
from app.modules.journal.models import Journal
from app.modules.plans.models import Plan
from app.modules.suivi_gps.models import PositionSuivi
from app.modules.suivi_gps.service import SuiviService
from tests.conftest import auth, evac_decl
from tests.levee import remettre_comptes_rendus

ICI = {"latitude": 36.684, "longitude": 4.851, "source": "carte"}
PRES = {"latitude": 36.686, "longitude": 4.853, "source": "carte"}
LOIN = {"latitude": 36.72, "longitude": 4.9, "source": "carte"}
GPS = {"latitude": 36.685, "longitude": 4.852, "source": "gps", "precision_m": 12}


def _plan(client, demo, type_code="C4", exercice=False):
    res = client.post("/api/plans", headers=auth(demo("apc.elkseur")),
                      json={**evac_decl(type_code), "type_code": type_code, "motif": "Feux de forêt sur Djebel Arbalou.",
                            "exercice": exercice})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _envoyer(client, token, *positions):
    return client.post("/api/suivi/positions", headers=auth(token), json={"positions": list(positions)})


def _lire(client, token, pid):
    return client.get(f"/api/plans/{pid}/suivi", headers=auth(token))


def _noms(lecture):
    return {(p["fonction"], p["module_numero"]) for p in lecture["positions"]}


def _confirmer(client, demo, agent, pid):
    appels = [a for a in client.get("/api/agents/moi/appels", headers=auth(demo(agent))).json()
              if a["plan"]["id"] == pid]
    assert appels, agent
    res = client.post(f"/api/participations/{appels[0]['id']}/confirmer", headers=auth(demo(agent)))
    assert res.status_code == 200, res.text


def _engager(client, demo, pid, numero):
    res = client.post(f"/api/plans/{pid}/modules/{numero}/engager", headers=auth(demo(f"pcf.m{numero}.elkseur")),
                      json={"motif_code": "besoin_pc"})
    assert res.status_code == 200, res.text


def _journal(pid, action):
    with database.new_session() as s:
        return list(s.scalars(select(Journal).where(
            Journal.objet_type == "plan", Journal.objet_id == pid, Journal.action == action).order_by(Journal.id)))


def _lever(client, demo, pid):
    apc = demo("apc.elkseur")
    assert client.post(f"/api/plans/{pid}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 200
    remettre_comptes_rendus(pid)
    res = client.post(f"/api/plans/{pid}/lever", headers=auth(apc), json={"motif": "Feu éteint."})
    assert res.status_code == 200, res.text


# ---------------------------------------------------------------------- en service seulement

def test_suivi_seulement_en_service_jamais_pour_un_citoyen(client, demo):
    pco = demo("resp.m1.elkseur")
    # Sans plan déclenché : rien n'est suivi.
    assert _envoyer(client, pco, ICI).status_code == 409
    assert client.get("/api/suivi/etat", headers=auth(pco)).json()["en_service"] is False
    # Citoyen, autorité : jamais suivis.
    assert _envoyer(client, demo("citoyen.elkseur"), ICI).status_code == 403
    assert client.get("/api/suivi/etat", headers=auth(demo("citoyen.elkseur"))).json()["suivi_possible"] is False
    assert _envoyer(client, demo("apc.elkseur"), ICI).status_code == 403

    pid = _plan(client, demo)
    etat = client.get("/api/suivi/etat", headers=auth(pco)).json()
    assert etat["en_service"] is True and [p["id"] for p in etat["plans"]] == [pid]
    res = _envoyer(client, pco, ICI)
    assert res.status_code == 200, res.text
    assert res.json()["enregistrees"] == 1 and res.json()["plans"] == [pid]
    assert client.get("/api/suivi/etat", headers=auth(pco)).json()["derniere_position_le"] is not None
    # Le PCO d'un module en attente n'est pas en service ; le PCF de ce module l'est (il tient le poste fixe).
    assert _envoyer(client, demo("resp.m2.elkseur"), ICI).status_code == 409
    assert _envoyer(client, demo("pcf.m2.elkseur"), ICI).status_code == 200
    _engager(client, demo, pid, 2)
    assert _envoyer(client, demo("resp.m2.elkseur"), ICI).status_code == 200
    # Agent : seulement après avoir confirmé sa participation au plan.
    agent = demo("agent.m1.elkseur")
    assert _envoyer(client, agent, ICI).status_code == 409
    _confirmer(client, demo, "agent.m1.elkseur", pid)
    assert _envoyer(client, agent, ICI).status_code == 200
    # Module non mobilisé, autre commune : hors service.
    assert _envoyer(client, demo("resp.m5.elkseur"), ICI).status_code == 409
    assert _envoyer(client, demo("resp.m1.bejaia"), ICI).status_code == 409
    # Début du suivi journalisé une fois par compte et par plan.
    assert _envoyer(client, pco, PRES).status_code == 200
    debuts = _journal(pid, "SUIVI_DEBUT")
    assert len([j for j in debuts if j.details.get("fonction") == "pco" and j.details.get("module") == 1]) == 1
    # Après la levée : plus rien n'est suivi.
    _lever(client, demo, pid)
    assert _envoyer(client, pco, LOIN).status_code == 409


def test_gps_seulement_avec_l_accord_revocable(client, demo):
    _plan(client, demo)
    pco = demo("resp.m1.elkseur")
    res = _envoyer(client, pco, GPS)
    assert res.status_code == 409 and "accord" in res.json()["detail"]
    assert client.put("/api/postes-commandement/accord-position", headers=auth(pco), json={"accord": True}).status_code == 200
    assert _envoyer(client, pco, GPS).json()["enregistrees"] == 1
    # Accord retiré : le GPS est refusé, le point choisi sur la carte reste possible.
    assert client.put("/api/postes-commandement/accord-position", headers=auth(pco), json={"accord": False}).status_code == 200
    later = {**GPS, "releve_le": (datetime.now(UTC) + timedelta(seconds=30)).isoformat()}
    assert _envoyer(client, pco, later).status_code == 409
    assert _envoyer(client, pco, {**ICI, "releve_le": later["releve_le"]}).json()["enregistrees"] == 1
    # Contrôles de la position : hors d'Algérie, trop loin de la commune.
    assert _envoyer(client, pco, {"latitude": 48.85, "longitude": 2.35, "source": "carte"}).status_code == 422
    assert _envoyer(client, pco, {"latitude": 35.5, "longitude": 6.0, "source": "carte"}).status_code == 422


def test_file_d_attente_hors_ligne(client, demo):
    pid = _plan(client, demo)
    pco = demo("resp.m1.elkseur")
    maintenant = datetime.now(UTC)
    # Plan déclenché il y a une heure : l'appareil était hors ligne depuis quelques minutes.
    with database.new_session() as s:
        s.get(Plan, pid).declenche_le = maintenant - timedelta(hours=1)
        s.commit()
    file = [
        {**PRES, "releve_le": (maintenant - timedelta(minutes=4)).isoformat()},
        {**ICI, "releve_le": (maintenant - timedelta(minutes=5)).isoformat()},
        # À 3 s de la précédente : doublon ignoré.
        {**ICI, "releve_le": (maintenant - timedelta(minutes=4, seconds=57)).isoformat()},
        # Dans le futur : refusée, sans bloquer les autres.
        {**ICI, "releve_le": (maintenant + timedelta(hours=1)).isoformat()},
    ]
    res = _envoyer(client, pco, *file)
    assert res.status_code == 200, res.text
    assert res.json() == {"enregistrees": 2, "ignorees": 1, "refusees": 1, "plans": [pid]}
    # La même file renvoyée (réseau coupé pendant la réponse) : rien n'est enregistré deux fois.
    assert _envoyer(client, pco, *file[:2]).json()["enregistrees"] == 0
    with database.new_session() as s:
        rows = list(s.scalars(select(PositionSuivi).where(PositionSuivi.plan_id == pid).order_by(PositionSuivi.releve_le)))
    assert [(r.latitude, r.exercice) for r in rows] == [(ICI["latitude"], False), (PRES["latitude"], False)]
    # Une position datée d'avant le déclenchement est refusée.
    vieille = {**ICI, "releve_le": (maintenant - timedelta(hours=3)).isoformat()}
    assert _envoyer(client, pco, vieille).status_code == 422
    assert client.post("/api/suivi/positions", headers=auth(pco), json={"positions": []}).status_code == 422


# ---------------------------------------------------------------------- visibilité

def test_visibilite_controlee_par_le_serveur(client, demo):
    pid = _plan(client, demo)
    _confirmer(client, demo, "agent.m1.elkseur", pid)
    for qui in ("resp.m1.elkseur", "pcf.elkseur", "agent.m1.elkseur", "pcf.m2.elkseur"):
        assert _envoyer(client, demo(qui), ICI).status_code == 200, qui
    # L'autorité voit les PCO et les PCF, jamais les agents.
    autorite = _lire(client, demo("apc.elkseur"), pid).json()
    assert autorite["portee"] == "autorite"
    assert _noms(autorite) == {("pco", 1), ("pcf", 1), ("pcf", 2)}
    assert _noms(_lire(client, demo("wali"), pid).json()) == {("pco", 1), ("pcf", 1), ("pcf", 2)}
    # Le PCF voit les agents de son module (et lui-même) ; le PCF d'un autre module ne les voit pas.
    assert _noms(_lire(client, demo("pcf.elkseur"), pid).json()) == {("agent", 1), ("pcf", 1)}
    assert _noms(_lire(client, demo("pcf.m2.elkseur"), pid).json()) == {("pcf", 2)}
    # Le PCO voit les agents qu'il dirige (et lui-même), pas le PCF.
    pco = _lire(client, demo("resp.m1.elkseur"), pid).json()
    assert pco["portee"] == "pco" and _noms(pco) == {("agent", 1), ("pco", 1)}
    assert [p["moi"] for p in pco["positions"] if p["fonction"] == "pco"] == [True]
    # Agent, citoyen, module non mobilisé : refusés ; hors du territoire : 404.
    for qui in ("agent.m1.elkseur", "citoyen.elkseur", "resp.m5.elkseur"):
        assert _lire(client, demo(qui), pid).status_code in (403, 404), qui
    assert _lire(client, demo("apc.bejaia"), pid).status_code == 404
    assert _lire(client, demo("resp.m1.bejaia"), pid).status_code == 404


def test_exercice_jamais_mele_a_un_plan_reel(client, demo):
    reel = _plan(client, demo, "C4")
    exercice = _plan(client, demo, "C2", exercice=True)
    pco = demo("resp.m1.elkseur")
    res = _envoyer(client, pco, ICI)
    assert sorted(res.json()["plans"]) == sorted([reel, exercice])
    with database.new_session() as s:
        rows = {(r.plan_id, r.exercice) for r in s.scalars(select(PositionSuivi))}
    assert rows == {(reel, False), (exercice, True)}
    lecture = _lire(client, demo("apc.elkseur"), exercice).json()
    assert lecture["exercice"] is True and len(lecture["positions"]) == 1
    # Une position marquée d'exercice glissée sur le plan réel n'apparaît jamais sur sa carte.
    with database.new_session() as s:
        ligne = s.scalars(select(PositionSuivi).where(PositionSuivi.plan_id == exercice)).first()
        s.add(PositionSuivi(plan_id=reel, compte_id=ligne.compte_id, fonction="pcf", module_id=ligne.module_id,
                            latitude=36.7, longitude=4.86, source="carte", releve_le=datetime.now(UTC),
                            exercice=True))
        s.commit()
    assert _noms(_lire(client, demo("apc.elkseur"), reel).json()) == {("pco", 1)}


# ---------------------------------------------------------------------- agents les plus proches (renfort)

def test_le_pcf_voit_les_agents_les_plus_proches(client, demo):
    params = {"latitude": 36.72, "longitude": 4.9}
    url = "/api/suivi/agents-proches"
    pcf = demo("pcf.elkseur")
    # Sans plan : la liste est là, sans distance.
    avant = client.get(url, headers=auth(pcf), params=params).json()["agents"]
    assert avant and all(a["distance_km"] is None for a in avant)
    pid = _plan(client, demo)
    _confirmer(client, demo, "agent.m1.elkseur", pid)
    assert _envoyer(client, demo("agent.m1.elkseur"), LOIN).status_code == 200
    res = client.get(url, headers=auth(pcf), params=params)
    assert res.status_code == 200, res.text
    agents = res.json()["agents"]
    assert agents[0]["distance_km"] == 0.0 and agents[0]["position_le"] is not None
    # Les agents sans position viennent après, sans distance.
    assert all(a["distance_km"] is None for a in agents[1:])
    # Le PCF d'un autre module ne voit pas ces agents.
    autres = client.get(url, headers=auth(demo("pcf.m2.elkseur")), params=params).json()["agents"]
    assert all(a["distance_km"] is None for a in autres) and agents[0]["id"] not in {a["id"] for a in autres}
    for qui in ("resp.m1.elkseur", "apc.elkseur", "agent.m1.elkseur", "citoyen.elkseur"):
        assert client.get(url, headers=auth(demo(qui)), params=params).status_code == 403, qui


def test_agents_proches_sans_les_positions_d_un_exercice(client, demo):
    pid = _plan(client, demo, exercice=True)
    _confirmer(client, demo, "agent.m1.elkseur", pid)
    assert _envoyer(client, demo("agent.m1.elkseur"), LOIN).status_code == 200
    agents = client.get("/api/suivi/agents-proches", headers=auth(demo("pcf.elkseur")),
                        params={"latitude": 36.72, "longitude": 4.9}).json()["agents"]
    assert all(a["distance_km"] is None for a in agents)


# ---------------------------------------------------------------------- traces, rapport, suppression

def test_traces_rapport_et_suppression_apres_30_jours(client, demo):
    pid = _plan(client, demo)
    _confirmer(client, demo, "agent.m1.elkseur", pid)
    assert client.put("/api/postes-commandement/accord-position", headers=auth(demo("resp.m1.elkseur")),
                      json={"accord": True}).status_code == 200
    assert _envoyer(client, demo("resp.m1.elkseur"), GPS).status_code == 200
    assert _envoyer(client, demo("agent.m1.elkseur"), ICI).status_code == 200
    apc = demo("apc.elkseur")
    # Téléchargement : autorité seulement.
    for qui in ("pcf.elkseur", "resp.m1.elkseur", "agent.m1.elkseur"):
        assert client.get(f"/api/plans/{pid}/suivi/traces.csv", headers=auth(demo(qui))).status_code == 403, qui
    assert client.get(f"/api/plans/{pid}/suivi/traces.csv", headers=auth(demo("apc.bejaia"))).status_code == 404
    assert client.get(f"/api/plans/{pid}/suivi/traces.kml", headers=auth(apc)).status_code == 422
    _lever(client, demo, pid)
    csv_ = client.get(f"/api/plans/{pid}/suivi/traces.csv", headers=auth(apc))
    assert csv_.status_code == 200 and csv_.headers["content-type"].startswith("text/csv")
    lignes = csv_.content.decode("utf-8-sig").strip().splitlines()
    assert lignes[0].startswith("plan;exercice;fonction") and len(lignes) == 3
    # Excel en français : jamais de point décimal (4.8511 y devient la date « avr.-11 ») ; date et heure séparées.
    entete, premiere = lignes[0].split(";"), lignes[1].split(";")
    cellules = dict(zip(entete, premiere, strict=True))
    assert re.fullmatch(r"-?\d+,\d{6}", cellules["latitude"]) and re.fullmatch(r"-?\d+,\d{6}", cellules["longitude"])
    assert re.fullmatch(r"\d{2}/\d{2}/\d{4}", cellules["date"]) and re.fullmatch(r"\d{2}:\d{2}:\d{2}", cellules["heure"])
    gpx = client.get(f"/api/plans/{pid}/suivi/traces.gpx", headers=auth(apc))
    assert gpx.status_code == 200 and gpx.text.count("<trk>") == 2 and "<trkpt lat=" in gpx.text
    assert [j.details["format"] for j in _journal(pid, "SUIVI_TRACES_TELECHARGEES")] == ["csv", "gpx"]
    # Rapport de levée : un résumé par module, jamais les positions.
    rapport = next(r for r in client.get("/api/rapports", headers=auth(apc)).json() if r["plan_id"] == pid)
    contenu = client.get(f"/api/rapports/{rapport['id']}", headers=auth(apc)).json()["contenu"]
    assert contenu["suivi_gps"] == [{
        "numero": 1, "nom": contenu["suivi_gps"][0]["nom"], "pco": 1, "pcf": 0, "agents": 1, "positions": 2,
        "debut": contenu["suivi_gps"][0]["debut"], "fin": contenu["suivi_gps"][0]["fin"],
    }]
    assert "latitude" not in str(contenu["suivi_gps"]) and str(GPS["latitude"]) not in str(contenu)
    pdf = client.get(f"/api/rapports/{rapport['id']}/pdf", headers=auth(apc))
    assert pdf.status_code == 200
    # Suppression : rien avant 30 jours, tout après, une seule fois, journalisée.
    with database.new_session() as s:
        leve_le = s.get(Plan, pid).leve_le
        assert SuiviService(s).supprimer_expirees(leve_le + timedelta(days=29)) == []
        assert SuiviService(s).supprimer_expirees(leve_le + timedelta(days=31)) == [pid]
        assert SuiviService(s).supprimer_expirees(leve_le + timedelta(days=32)) == []
        assert s.scalars(select(PositionSuivi).where(PositionSuivi.plan_id == pid)).first() is None
    assert _journal(pid, "SUIVI_TRACES_SUPPRIMEES")[0].details["positions"] == 2
    assert client.get(f"/api/plans/{pid}/suivi/traces.gpx", headers=auth(apc)).status_code == 409
    lecture = _lire(client, apc, pid).json()
    assert lecture["positions"] == [] and lecture["peut_telecharger"] is False
    assert lecture["traces_supprimees_le"] is not None
    # Le résumé du rapport reste (il ne contient aucun point).
    assert client.get(f"/api/rapports/{rapport['id']}", headers=auth(apc)).json()["contenu"]["suivi_gps"][0]["positions"] == 2


def test_tache_periodique_de_suppression(client, demo):
    assert callable(tasks.supprimer_traces_suivi)
    assert tasks.supprimer_traces_suivi() == 0


# ---------------------------------------------------------------------- écrans (lecture des sources du front)

FRONT = Path(__file__).resolve().parents[2] / "frontend" / "src"


@pytest.mark.skipif(not FRONT.exists(), reason="front absent")
def test_ecrans_du_suivi_en_francais_et_en_arabe():
    """Chaque texte du suivi existe en français et en arabe ; le bandeau est dans la mise en page pro, la carte dans la
    situation et la console du plan (même après la levée), les agents proches dans le choix des agents d'un renfort ;
    le navigateur envoie toutes les 30 à 60 s ou après 50 m et garde une file hors ligne."""
    dico = (FRONT / "application" / "i18n" / "suiviGps.ts").read_text(encoding="utf-8")
    fr, ar = dico.split("export const GPS_AR")
    cles_fr = set(re.findall(r'"(gps\.[\w.]+)":', fr))
    cles_ar = set(re.findall(r'"(gps\.[\w.]+)":', ar))
    assert cles_fr and cles_fr == cles_ar
    for v in re.findall(r'":\s*"([^"]+)"', ar):
        assert re.search(r"[؀-ۿ]", v) or re.fullmatch(r"[A-Z ]+", v), v
    utilisees = set()
    for fichier in ("presentation/pro/suiviGps.tsx", "presentation/pro/suiviGpsCarte.ts", "presentation/pro/demandesPcf.tsx"):
        utilisees |= set(re.findall(r't\("(gps\.[\w.]+)"', (FRONT / fichier).read_text(encoding="utf-8")))
    utilisees |= {f"gps.f.{f}" for f in ("pco", "pcf", "agent")} | {f"gps.portee.{p}" for p in ("autorite", "pcf", "pco")}
    utilisees |= {"gps.done.accord", "gps.done.retrait"}
    assert utilisees <= cles_fr, utilisees - cles_fr
    assert "...GPS_FR" in (FRONT / "application" / "i18n" / "index.ts").read_text(encoding="utf-8")
    assert "<BandeauSuivi" in (FRONT / "presentation" / "pro" / "ProLayout.tsx").read_text(encoding="utf-8")
    assert (FRONT / "presentation" / "pro" / "pages" / "PlanConsolePage.tsx").read_text(encoding="utf-8").count("<SuiviEnDirect") == 2
    assert "<SuiviEnDirect" in (FRONT / "presentation" / "pro" / "pages" / "SituationPage.tsx").read_text(encoding="utf-8")
    assert "agentsProches" in (FRONT / "presentation" / "pro" / "demandesPcf.tsx").read_text(encoding="utf-8")
    hook = (FRONT / "application" / "suiviGps.ts").read_text(encoding="utf-8")
    intervalle = int("".join(re.search(r"INTERVALLE_ENVOI_MS = ([\d_]+)", hook).group(1).split("_")))
    assert 30_000 <= intervalle <= 60_000
    assert "DISTANCE_ENVOI_M = 50" in hook and "storage.set(cleFile" in hook
