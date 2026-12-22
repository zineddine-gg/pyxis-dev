"""Suite 6, tâche 43 : file d'attente des conseils (priorités, un calcul à la fois, pas de double calcul, limite par
compte, Arrêter, reprise après un arrêt, conseiller éteint, « situation de 18 h 20 », flux SSE, arabe)."""
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.core.database import new_session
from app.modules.conseil_ia import client as client_ia
from app.modules.conseil_ia import file
from app.modules.conseil_ia.models import ConseilCalcul
from app.modules.journal.models import Journal
from app.modules.plans.models import Plan
from tests.conftest import auth, plan_sans_evacuation

APC, PCF = "apc.elkseur", "pcf.elkseur"


def _plan(demo, exercice=False, type_code="C4"):
    demo(APC)
    return plan_sans_evacuation(f"{APC}@cadm.dz", type_code, "Feux de forêt sur Djebel Arbalou.", exercice)


def _conseil(**k):
    c = {"action": "verifier_bilan", "module": None, "qui": "autorite", "urgence": "dans_l_heure",
         "raison": "Aucun point de situation n'est encore saisi.", "faits": ["F1"], "texte_officiel": None,
         "a_verifier": "Demander au PCO.", "confiance": "moyenne"}
    c.update(k)
    return c


@pytest.fixture
def faux(monkeypatch):
    appels = []

    def installer(reponse=None):
        def appeler(route, charge):
            appels.append(charge.get("cas"))
            if callable(reponse):
                return reponse(charge)
            return reponse or {"conseils": [_conseil()], "manque": []}
        monkeypatch.setattr(client_ia, "appeler", appeler)
        monkeypatch.setattr(client_ia, "actif", lambda: True)
        return appels
    return installer


def _deposer(client, demo, pid, cas="oublis", compte=APC, **k):
    return client.post(f"/api/conseil/plans/{pid}/conseils", headers=auth(demo(compte)), json={"cas": cas, **k})


def _traiter(maximum=10):
    with new_session() as s:
        return file.traiter(s, maximum=maximum)


def _calcul(cid):
    with new_session() as s:
        c = s.get(ConseilCalcul, cid)
        s.expunge(c)
        return c


def test_depot_immediat_faits_et_anomalies_puis_calcul_en_fond(client, demo, faux):
    pid = _plan(demo)
    appels = faux()
    res = _deposer(client, demo, pid)
    assert res.status_code == 202, res.text
    d = res.json()
    # Rien n'est calculé pendant la demande : la page a tout de suite les faits et les anomalies des règles.
    assert appels == [] and d["etat"] == "en_attente" and d["position"] == 1 and d["peut_arreter"] is True
    assert d["etape_libelle"] == "En attente de son tour" and d["situation"].startswith("Situation de ")
    assert " h " in d["situation"] and d["immediat"]["dossier"]["faits"] and "anomalies" in d["immediat"]
    assert _traiter() == 1 and appels == ["oublis"]
    lu = client.get(f"/api/conseil/calculs/{d['id']}", headers=auth(demo(APC))).json()
    assert lu["etat"] == "fini" and lu["conseils"] and lu["position"] is None and lu["situation_changee"] is False
    assert lu["peut_arreter"] is False and lu["etape_libelle"] is None


def test_priorite_evacuation_avant_plan_en_cours_avant_le_reste(client, demo, faux, db):
    pid = _plan(demo)
    appels = faux()
    a = _deposer(client, demo, pid, "oublis").json()["id"]
    b = _deposer(client, demo, pid, "evacuation").json()["id"]
    with new_session() as s:  # un calcul de priorité 3 (plan ORSEC, après levée…) déposé avant les deux
        c = s.get(ConseilCalcul, a)
        autre = ConseilCalcul(plan_id=pid, cas="apres_levee", demande_par_id=c.demande_par_id, priorite=3,
                              etat="en_attente", cree_le=c.cree_le - timedelta(minutes=5))
        s.add(autre)
        s.commit()
        autre_id = autre.id
    assert client.get(f"/api/conseil/calculs/{b}", headers=auth(demo(APC))).json()["position"] == 1
    assert client.get(f"/api/conseil/calculs/{a}", headers=auth(demo(APC))).json()["position"] == 2
    assert _traiter(maximum=1) == 1 and appels == ["evacuation"]
    assert _traiter(maximum=1) == 1 and appels == ["evacuation", "oublis"]
    _traiter(maximum=1)
    assert _calcul(autre_id).etat in ("fini", "erreur")  # vient en dernier (ici refusé : le plan n'est pas levé)


def test_meme_demande_pas_calculee_deux_fois(client, demo, faux):
    pid = _plan(demo)
    appels = faux()
    a = _deposer(client, demo, pid).json()["id"]
    b = _deposer(client, demo, pid).json()["id"]
    assert a == b
    _traiter()
    assert appels == ["oublis"]
    with new_session() as s:
        n = s.scalar(select(func.count()).select_from(Journal).where(Journal.action == "CONSEIL_DEMANDE",
                                                                     Journal.objet_id == pid))
    assert n == 1
    # Une fois fini, une nouvelle demande refait le calcul (la page propose de recalculer).
    assert _deposer(client, demo, pid).json()["id"] != a


def test_limite_par_compte_429_en_francais_et_en_arabe(client, demo, faux):
    pid = _plan(demo)
    faux()
    for cas in ("oublis", "evacuation", "premiere_heure"):
        assert _deposer(client, demo, pid, cas).status_code == 202
    res = _deposer(client, demo, pid, "point_situation")
    assert res.status_code == 429
    assert res.json()["detail"].startswith("Vous avez déjà 3 demandes") and "3" in res.json()["detail_ar"]
    with new_session() as s:
        assert s.scalar(select(func.count()).select_from(ConseilCalcul).where(
            ConseilCalcul.plan_id == pid)) == 3  # rien d'enregistré pour la demande refusée


def test_arreter_en_attente_et_seul_le_demandeur(client, demo, faux):
    pid = _plan(demo)
    appels = faux()
    cid = _deposer(client, demo, pid).json()["id"]
    assert client.post(f"/api/conseil/calculs/{cid}/arreter", headers=auth(demo(PCF))).status_code == 404
    d = client.post(f"/api/conseil/calculs/{cid}/arreter", headers=auth(demo(APC))).json()
    assert d["etat"] == "arrete" and d["etat_libelle"] == "Arrêté" and d["peut_arreter"] is False
    assert _traiter() == 0 and appels == []
    with new_session() as s:
        assert s.scalar(select(func.count()).select_from(Journal).where(Journal.action == "CONSEIL_ARRETE")) >= 1
    # Arrêter deux fois ne change rien.
    assert client.post(f"/api/conseil/calculs/{cid}/arreter", headers=auth(demo(APC))).json()["etat"] == "arrete"


def test_arreter_pendant_le_calcul_la_reponse_est_jetee(client, demo, faux):
    pid = _plan(demo)
    jeton = demo(APC)
    vu = {}

    def pendant(charge):  # le demandeur appuie sur Arrêter pendant que le modèle réfléchit
        vu["etat"] = client.post(f"/api/conseil/calculs/{cid}/arreter", headers=auth(jeton)).json()["etat"]
        return {"conseils": [_conseil()], "manque": []}
    faux(pendant)
    cid = _deposer(client, demo, pid).json()["id"]
    _traiter()
    assert vu == {"etat": "arrete"}
    c = _calcul(cid)
    assert c.etat == "arrete" and not (c.resultat or {}).get("conseils"), (c.etat, c.erreur)


def test_un_seul_calcul_a_la_fois_et_prise_conditionnelle(client, demo, faux):
    pid = _plan(demo)
    faux()
    a = _deposer(client, demo, pid, "oublis").json()["id"]
    b = _deposer(client, demo, pid, "evacuation").json()["id"]
    with new_session() as s1, new_session() as s2:
        pris = file.prendre(s1)
        assert pris.id == b and pris.etat == "en_cours" and pris.processus == file.PROCESSUS and pris.tentatives == 1
        assert file.prendre(s2) is None  # un calcul est déjà en cours (autre processus) : on attend
    assert _calcul(a).etat == "en_attente"


def test_reprise_apres_arret_du_processus_puis_abandon(client, demo, faux, monkeypatch):
    pid = _plan(demo)
    appels = faux()
    cid = _deposer(client, demo, pid).json()["id"]
    with new_session() as s:
        file.prendre(s)  # le processus s'arrête ici, au milieu du calcul
    with new_session() as s:
        assert file.reprendre_bloques(s) == 0  # encore vivant
        loin = datetime.now(UTC) + timedelta(hours=1)
        assert file.reprendre_bloques(s, loin) == 1
    assert _calcul(cid).etat == "en_attente"
    assert _traiter() == 1 and appels == ["oublis"] and _calcul(cid).etat == "fini"
    # Bloqué une seconde fois : abandonné avec un message simple.
    cid2 = _deposer(client, demo, pid, "evacuation").json()["id"]
    with new_session() as s:
        file.prendre(s)
        file.reprendre_bloques(s, datetime.now(UTC) + timedelta(hours=1))
        file.prendre(s)
        file.reprendre_bloques(s, datetime.now(UTC) + timedelta(hours=2))
    d = client.get(f"/api/conseil/calculs/{cid2}", headers=auth(demo(APC))).json()
    assert d["etat"] == "erreur" and d["erreur"] == "abandonne" and "relancer" in d["erreur_message"]


def test_erreur_imprevue_ne_bloque_pas_la_file(client, demo, faux, monkeypatch):
    pid = _plan(demo)
    appels = faux()
    a = _deposer(client, demo, pid, "evacuation").json()["id"]
    b = _deposer(client, demo, pid, "oublis").json()["id"]
    from app.modules.conseil_ia import conseiller

    vrai = conseiller.executer

    def executer(db, calcul_id, etape=None):
        if calcul_id == a:
            raise RuntimeError("panne")
        return vrai(db, calcul_id, etape)
    monkeypatch.setattr(conseiller, "executer", executer)
    assert _traiter() == 2
    assert _calcul(a).etat == "erreur" and _calcul(a).erreur == "erreur_serveur"
    assert _calcul(b).etat == "fini" and appels == ["oublis"]


def test_conseiller_eteint_message_simple_tout_de_suite(client, demo):
    pid = _plan(demo)
    d = _deposer(client, demo, pid).json()
    assert d["etat"] == "erreur" and d["erreur"] == "eteint" and d["immediat"]["dossier"]["faits"]
    assert d["erreur_message"].startswith("Le conseiller est éteint")
    ar = client.get(f"/api/conseil/calculs/{d['id']}?langue=ar", headers=auth(demo(APC))).json()
    assert ar["erreur_message"].startswith("المستشار متوقف") and ar["etat_libelle"] == "لا توجد نصيحة"
    from app.tasks import traiter_conseils

    assert traiter_conseils() == 0  # la tâche de fond ne fait rien tant que le conseiller est éteint


def test_situation_changee_propose_de_recalculer(client, demo, faux):
    pid = _plan(demo)
    faux()
    cid = _deposer(client, demo, pid).json()["id"]
    _traiter()
    assert client.get(f"/api/conseil/calculs/{cid}", headers=auth(demo(APC))).json()["situation_changee"] is False
    with new_session() as s:
        s.get(ConseilCalcul, cid).empreinte = "situation-plus-ancienne"
        s.commit()
    assert client.get(f"/api/conseil/calculs/{cid}", headers=auth(demo(APC))).json()["situation_changee"] is True


def test_exercice_et_arabe_dans_la_file(client, demo, faux):
    pid = _plan(demo, exercice=True)
    faux()
    # Lot 1 : pas de conseil pendant l'exercice ; seule la relecture, une fois l'exercice levé, passe par la file.
    assert _deposer(client, demo, pid, langue="ar").status_code == 409
    with new_session() as s:
        s.get(Plan, pid).etat = "leve"
        s.commit()
    d = client.post(f"/api/conseil/plans/{pid}/apres-exercice", headers=auth(demo(APC)), json={"langue": "ar"}).json()
    assert d["mention"] == "تمرين" and d["etat_libelle"] == "في الانتظار" and d["situation"].startswith("الوضعية")
    assert d["etape_libelle"] == "في انتظار الدور"
    fr = client.get(f"/api/conseil/calculs/{d['id']}?langue=fr", headers=auth(demo(APC))).json()
    assert fr["mention"] == "EXERCICE"


def test_flux_sse_etat_puis_fin_et_droits(client, demo, faux):
    pid = _plan(demo)
    faux()
    cid = _deposer(client, demo, pid).json()["id"]
    _traiter()
    with client.stream("GET", f"/api/conseil/calculs/{cid}/flux", headers=auth(demo(APC))) as res:
        assert res.status_code == 200 and res.headers["content-type"].startswith("text/event-stream")
        corps = "".join(res.iter_text())
    assert "event: etat" in corps and '"etat": "fini"' in corps and "event: fin" in corps
    assert client.get(f"/api/conseil/calculs/{cid}/flux").status_code == 401
    assert client.get(f"/api/conseil/calculs/{cid}/flux", headers=auth(demo(PCF))).status_code == 404


def test_flux_arrete_annonce_la_fin(client, demo, faux):
    pid = _plan(demo)
    faux()
    cid = _deposer(client, demo, pid).json()["id"]
    client.post(f"/api/conseil/calculs/{cid}/arreter", headers=auth(demo(APC)))
    with client.stream("GET", f"/api/conseil/calculs/{cid}/flux", headers=auth(demo(APC))) as res:
        corps = "".join(res.iter_text())
    assert '"etat": "arrete"' in corps and "termine" in corps


def test_installation_boucle_worker_et_exemples():
    """La file tourne dans la boucle de l'API ou dans le worker Celery, et ses réglages sont documentés."""
    from pathlib import Path

    racine = Path(__file__).resolve().parents[2]
    for exemple in (racine / ".env.example", racine / "backend" / ".env.example"):
        texte = exemple.read_text(encoding="utf-8")
        for nom in ("CONSEIL_IA_ACTIVE", "CONSEIL_IA_LIMITE_PAR_COMPTE", "CONSEIL_IA_REPRISES"):
            assert nom in texte, (exemple, nom)
    worker = (racine / "backend" / "app" / "worker.py").read_text(encoding="utf-8")
    assert '"cadm.traiter_conseils"' in worker and "VERROU_CONSEILS" in worker
    main = (racine / "backend" / "app" / "main.py").read_text(encoding="utf-8")
    assert "boucle_conseils()" in main


def test_citoyen_refuse_partout_dans_le_conseiller(client, demo):
    jeton = demo("citoyen.elkseur")
    for url in ("/api/conseil/choix", "/api/conseil/anomalies/choix", "/api/conseil/calculs/1",
                "/api/conseil/calculs/1/flux"):
        res = client.get(url, headers=auth(jeton))
        assert res.status_code == 403, url
        assert res.json()["detail_ar"] == "المستشار مخصص لحسابات الإدارة."
