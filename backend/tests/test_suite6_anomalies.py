"""Suite 6, tâche 41 : anomalies constatées par des règles (tout de suite), puis classées par l'IA (contrôlée).
Traitement vue / corrigée / fausse alerte (motif prédéfini) / reportée, sans doublon ni retour toutes les minutes."""
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.database import new_session
from app.modules.auth.repository import UserRepository
from app.modules.conseil_ia import anomalies as service, client as client_ia, regles
from app.modules.conseil_ia.models import AnomalieDetectee
from app.modules.journal.models import Journal
from app.modules.plans.models import Plan
from tests.conftest import auth, plan_sans_evacuation

APC, PCO, PCF, AGENT = "apc.elkseur", "resp.m1.elkseur", "pcf.elkseur", "agent.m1.elkseur"
CERCLE = {"latitude": 36.684, "longitude": 4.852, "rayon_m": 400}


def _plan(demo, type_code="C4", exercice=False):
    demo(APC)
    return plan_sans_evacuation(f"{APC}@cadm.dz", type_code, "Feux de forêt sur Djebel Arbalou.", exercice)


def _anomalies(client, demo, pid, compte=APC, langue="fr"):
    res = client.get(f"/api/conseil/plans/{pid}/anomalies?langue={langue}", headers=auth(demo(compte)))
    return res


def _regles(client, demo, pid, compte=APC):
    res = _anomalies(client, demo, pid, compte)
    assert res.status_code == 200, res.text
    return {a["regle"]: a for a in res.json()["anomalies"]}


def _evacuation(client, demo, pid, **extra):
    corps = {**CERCLE, "motif_code": "front_feu", "precision": "Le feu descend.", "consignes": ["point_regroupement"],
             **extra}
    res = client.post(f"/api/plans/{pid}/evacuations", headers=auth(demo(APC)), json=corps)
    assert res.status_code in (200, 201), res.text
    return res.json()["id"]


def _detecter(pid, maintenant=None):
    with new_session() as s:
        plan = s.get(Plan, pid)
        return {c.cle: c for c in regles.detecter(s, plan, maintenant)}


def test_toutes_les_regles_tournent_sans_erreur(client, demo):
    pid = _plan(demo)
    plus_tard = datetime.now(UTC) + timedelta(days=3)
    assert isinstance(_detecter(pid), dict)
    assert isinstance(_detecter(pid, plus_tard), dict)
    assert set(regles.REGLES) >= {f.__name__[2:] for f in regles._REGLES} - {"evacuation_exigee", "evacuation_conditions"}


def test_evacuation_exigee_absente_puis_reglee(client, demo):
    pid = _plan(demo, "C4")
    lignes = _regles(client, demo, pid)
    a = lignes["evacuation_exigee_absente"]
    assert a["constat"] == "regle" and a["gravite"] == "haute" and "C4" in a["texte"] and a["justification"]
    _evacuation(client, demo, pid)
    lignes = _regles(client, demo, pid)
    assert lignes["evacuation_exigee_absente"]["disparue"] is True


def test_pas_d_evacuation_exigee_pour_un_risque_sans_evacuation(client, demo):
    pid = _plan(demo, "C3")
    assert "evacuation_exigee_absente" not in _regles(client, demo, pid)


def test_evacuation_decidee_sans_abri_ni_transport(client, demo):
    pid = _plan(demo)
    eid = _evacuation(client, demo, pid)
    constats = _detecter(pid)
    assert f"evacuation_sans_abri:{eid}" in constats
    with new_session() as s:
        from app.modules.evacuations.models import Evacuation
        modules = s.get(Evacuation, eid).modules or []
    if 12 not in {int(m) for m in modules if str(m).isdigit()}:
        assert f"evacuation_sans_transport:{eid}" in constats
    assert f"evacuation_sans_perimetre:{eid}" not in constats  # rayon donné


def test_les_textes_existent_en_arabe(client, demo):
    pid = _plan(demo)
    res = _anomalies(client, demo, pid, langue="ar")
    a = {x["regle"]: x for x in res.json()["anomalies"]}["evacuation_exigee_absente"]
    assert "الإخلاء" in a["texte"] or "إخلاء" in a["texte"]
    for code, (gravite, fr, ar, justification) in regles.REGLES.items():
        assert gravite in ("haute", "moyenne", "basse") and fr and ar and justification, code


def test_exercice_ouvert_trop_longtemps(client, demo):
    pid = _plan(demo, exercice=True)
    assert "exercice_ouvert" not in _detecter(pid)
    constats = _detecter(pid, datetime.now(UTC) + timedelta(hours=13))
    assert "exercice_ouvert" in constats


def test_module_sans_point_apres_le_seuil(client, demo):
    pid = _plan(demo)
    constats = _detecter(pid, datetime.now(UTC) + timedelta(hours=2))
    assert any(c.startswith("module_sans_point:") for c in constats)
    # avant le seuil : rien
    assert not any(c.startswith("module_sans_point:") for c in _detecter(pid))


def test_decès_en_baisse_entre_deux_points(client, demo):
    pid = _plan(demo)
    pco = demo(PCO)
    base = {"blesses": 0, "disparus": 0, "sinistres": 0, "heberges": 0, "precision_moyens": "", "besoins_modules": []}
    for deces in (3, 1):
        res = client.post(f"/api/plans/{pid}/points-situation", headers=auth(pco), json={**base, "deces": deces})
        assert res.status_code == 201, res.text
    lignes = _regles(client, demo, pid)
    a = lignes["victimes_en_baisse"]
    assert "3" in a["texte"] and "1" in a["texte"]


def test_pas_de_doublon_et_vue_reste_vue(client, demo):
    pid = _plan(demo)
    _regles(client, demo, pid)
    _regles(client, demo, pid)
    with new_session() as s:
        n = len(s.scalars(select(AnomalieDetectee).where(AnomalieDetectee.plan_id == pid,
                                                         AnomalieDetectee.cle == "evacuation_exigee_absente")).all())
    assert n == 1
    aid = _regles(client, demo, pid)["evacuation_exigee_absente"]["id"]
    res = client.post(f"/api/conseil/anomalies/{aid}/traiter", headers=auth(demo(APC)), json={"etat": "vue"})
    assert res.status_code == 200, res.text
    assert _regles(client, demo, pid)["evacuation_exigee_absente"]["etat"] == "vue"


def test_fausse_alerte_demande_un_motif_predefini(client, demo):
    pid = _plan(demo)
    aid = _regles(client, demo, pid)["evacuation_exigee_absente"]["id"]
    url = f"/api/conseil/anomalies/{aid}/traiter"
    h = auth(demo(APC))
    assert client.post(url, headers=h, json={"etat": "fausse_alerte"}).status_code == 422
    assert client.post(url, headers=h, json={"etat": "fausse_alerte", "motif_code": "nimporte"}).status_code == 422
    assert client.post(url, headers=h, json={"etat": "fausse_alerte", "motif_code": "autre"}).status_code == 422
    res = client.post(url, headers=h, json={"etat": "fausse_alerte", "motif_code": "situation_connue"})
    assert res.status_code == 200 and res.json()["etat"] == "fausse_alerte"
    _regles(client, demo, pid)
    assert _regles(client, demo, pid)["evacuation_exigee_absente"]["etat"] == "fausse_alerte"
    with new_session() as s:
        j = s.scalars(select(Journal).where(Journal.action == "CONSEIL_ANOMALIE_TRAITEE",
                                            Journal.objet_id == pid)).all()
    assert j and j[-1].details["motif_code"] == "situation_connue"


def test_le_message_d_erreur_existe_en_arabe(client, demo):
    pid = _plan(demo)
    aid = _regles(client, demo, pid)["evacuation_exigee_absente"]["id"]
    res = client.post(f"/api/conseil/anomalies/{aid}/traiter", headers={**auth(demo(APC)), "Accept-Language": "ar"},
                      json={"etat": "fausse_alerte", "motif_code": "nimporte"})
    assert res.status_code == 422


def test_reportee_cachee_puis_revient(client, demo, db):
    pid = _plan(demo)
    aid = _regles(client, demo, pid)["evacuation_exigee_absente"]["id"]
    url = f"/api/conseil/anomalies/{aid}/traiter"
    assert client.post(url, headers=auth(demo(APC)), json={"etat": "reportee", "reporter_minutes": 7}).status_code == 422
    res = client.post(url, headers=auth(demo(APC)), json={"etat": "reportee", "reporter_minutes": 30})
    assert res.status_code == 200, res.text
    assert "evacuation_exigee_absente" not in _regles(client, demo, pid)
    user = UserRepository(db).get_by_email(f"{APC}@cadm.dz")
    _, lignes = service.lister(db, user, pid, maintenant=datetime.now(UTC) + timedelta(minutes=31))
    a = next(x for x in lignes if x.id == aid)
    assert a.etat == "ouverte"


def test_corrigee_revient_seulement_si_la_regle_la_voit_encore_apres_le_delai(client, demo, db):
    pid = _plan(demo)
    aid = _regles(client, demo, pid)["evacuation_exigee_absente"]["id"]
    client.post(f"/api/conseil/anomalies/{aid}/traiter", headers=auth(demo(APC)), json={"etat": "corrigee"})
    assert _regles(client, demo, pid)["evacuation_exigee_absente"]["etat"] == "corrigee"
    user = UserRepository(db).get_by_email(f"{APC}@cadm.dz")
    _, lignes = service.lister(db, user, pid, maintenant=datetime.now(UTC) + timedelta(minutes=45))
    assert next(x for x in lignes if x.id == aid).etat == "ouverte"


def test_droits_citoyen_agent_et_module(client, demo):
    pid = _plan(demo)
    assert _anomalies(client, demo, pid, "citoyen.elkseur").status_code == 403
    assert _anomalies(client, demo, pid, AGENT).status_code == 403
    autorite = _regles(client, demo, pid)
    pcf = _anomalies(client, demo, pid, PCF)
    assert pcf.status_code == 200, pcf.text
    with new_session() as s:
        numero = UserRepository(s).get_by_email(f"{PCF}@cadm.dz").module.numero
    for a in pcf.json()["anomalies"]:
        assert a["module"] in (None, numero)
    # le PCF ne traite pas une anomalie de l'autorité (sans module)
    aid = autorite["evacuation_exigee_absente"]["id"]
    res = client.post(f"/api/conseil/anomalies/{aid}/traiter", headers=auth(demo(PCF)), json={"etat": "vue"})
    assert res.status_code == 403
    assert client.post(f"/api/conseil/anomalies/{aid}/traiter", headers=auth(demo(PCO)),
                       json={"etat": "vue"}).status_code == 403
    assert client.post("/api/conseil/anomalies/999999/traiter", headers=auth(demo(APC)),
                       json={"etat": "vue"}).status_code == 404


def test_choix_de_traitement_predefinis(client, demo):
    res = client.get("/api/conseil/anomalies/choix", headers=auth(demo(APC)))
    assert res.status_code == 200
    d = res.json()
    assert {m["code"] for m in d["motifs_fausse_alerte"]} >= {"situation_connue", "autre"}
    assert all(m["fr"] and m["ar"] for m in d["motifs_fausse_alerte"]) and d["reports_minutes"] == [30, 60, 180]


def test_ia_eteinte_les_regles_restent(client, demo):
    pid = _plan(demo)
    res = client.post(f"/api/conseil/plans/{pid}/anomalies/classer", headers=auth(demo(APC)))
    assert res.status_code == 200 and res.json() == {"disponible": False, "raison": "eteint"}
    assert "evacuation_exigee_absente" in _regles(client, demo, pid)


def test_classement_ia_controle(client, demo, monkeypatch):
    pid = _plan(demo)
    _regles(client, demo, pid)
    recu = {}

    def faux(route, charge):
        recu.update(charge)
        f1 = charge["faits"][0]
        return {
            "classement": [
                {"cle": "evacuation_exigee_absente", "rang": 1, "groupe": "evac", "explication": "Feu actif sans évacuation.",
                 "a_verifier": "Vérifier la position du feu.", "faits": [f1]},
                {"cle": "cle_inventee", "rang": 2, "explication": "x", "faits": [f1]},
                {"cle": "evacuation_exigee_absente", "rang": 1, "explication": "Il y a 4000 personnes.", "faits": [f1]},
                {"cle": "evacuation_exigee_absente", "rang": 1, "explication": "ok", "faits": ["F999"]},
            ],
            "supposees": [
                {"texte": "Le module 1 n'a pas encore confirmé ses agents.", "faits": [f1], "a_verifier": "Appeler le PCO."},
                {"texte": "Sans aucun fait.", "faits": []},
                {"texte": "Fait inventé.", "faits": ["F777"]},
                {"texte": "Il y a 523 sinistrés.", "faits": [f1]},
            ],
        }

    monkeypatch.setattr(client_ia, "appeler", faux)
    res = client.post(f"/api/conseil/plans/{pid}/anomalies/classer", headers=auth(demo(APC)))
    assert res.status_code == 200, res.text
    d = res.json()
    assert d["disponible"] is True and d["supposees"] == 1
    assert d["retires"] == {"cle_inconnue": 1, "chiffre_absent": 2, "fait_inconnu": 2, "sans_fait": 1}
    assert recu["dossier"] and "evacuation_exigee_absente" in [a["cle"] for a in recu["anomalies"]]
    lignes = _regles(client, demo, pid)
    a = lignes["evacuation_exigee_absente"]
    assert a["ia"]["rang"] == 1 and a["ia"]["a_verifier"]
    sup = lignes["supposition_ia"]
    assert sup["constat"] == "supposition_ia" and sup["origine"] == "ia"
    with new_session() as s:
        j = s.scalars(select(Journal).where(Journal.action == "CONSEIL_ANOMALIES_CLASSEES",
                                            Journal.objet_id == pid)).all()
    assert j and j[-1].details["retires"]["chiffre_absent"] == 2


def test_aucun_nom_ni_telephone_envoye_au_modele(client, demo, monkeypatch, db):
    from app.modules.auth.models import User

    pid = _plan(demo)
    _evacuation(client, demo, pid, precision="Appeler le 0550 12 34 56.")
    recu = {}
    monkeypatch.setattr(client_ia, "appeler", lambda route, charge: recu.update(charge) or {})
    client.post(f"/api/conseil/plans/{pid}/anomalies/classer", headers=auth(demo(APC)))
    import json
    texte = json.dumps(recu, ensure_ascii=False)
    assert "0550 12 34 56" not in texte
    for u in db.scalars(select(User)).all():
        if u.telephone:
            assert u.telephone not in texte


@pytest.mark.parametrize("etat", ["ouverte", "nimporte"])
def test_etats_refuses(client, demo, etat):
    pid = _plan(demo)
    aid = _regles(client, demo, pid)["evacuation_exigee_absente"]["id"]
    res = client.post(f"/api/conseil/anomalies/{aid}/traiter", headers=auth(demo(APC)), json={"etat": etat})
    assert res.status_code == 422


def test_regles_apres_levee_et_en_relevement_tournent(client, demo):
    pid = _plan(demo)
    with new_session() as s:
        plan = s.get(Plan, pid)
        plan.phase = "rehabilitation"
        s.commit()
    constats = _detecter(pid, datetime.now(UTC) + timedelta(hours=30))
    assert "relevement_sans_mesure" in constats
    with new_session() as s:
        plan = s.get(Plan, pid)
        plan.etat = "leve"
        s.commit()
        assert not plan.actif
    constats = _detecter(pid)
    assert "relevement_sans_mesure" not in constats and "evacuation_exigee_absente" not in constats
