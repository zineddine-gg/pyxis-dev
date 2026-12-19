"""Tests IA3 : détection « évacuation non faite » et évacuation manquante signalées au PCF (loi 24-04, art. 3).

Vérifie :
1. La Protection civile (module 1) peut déclarer « évacuation non faite » ; l'anomalie est signalée au PCF avec sa
   raison, sans aucune action automatique (le plan ne change pas, aucune évacuation n'est créée, aucun citoyen alerté).
2. La vérification IA détecte une évacuation manquante sur un risque exigeant l'évacuation (art. 3 loi 24-04 :
   1, 3, 5, 6, 8, 11, 13, 15, 17, 18) et signale au PCF sans doublon ni action automatique.
3. Aucune anomalie automatique sur un risque non concerné (C8) ni quand une évacuation est déjà décidée.
4. Contrôle d'accès RBAC strict (un autre module ou un citoyen ne peut pas déclarer « évacuation non faite »).

Intégration à côté de L3 (anomalies signalées à la main) : routes, table et événement à part ; droits les plus stricts ;
repli local quand le service IA ne répond pas ; textes arabes.
"""

import httpx
import pytest

from sqlalchemy import select

from app.modules.evacuations import anomalies_ia
from app.modules.evacuations.models import AnomalieEvacuation, AnomalieEvacuationIA, Evacuation
from app.modules.journal.models import Journal
from app.modules.plans.models import Plan
from tests.conftest import auth, evac_decl, plan_sans_evacuation

PC, PCF_PC, APC, M2, CITOYEN = "resp.m1.elkseur", "pcf.elkseur", "apc.elkseur", "resp.m2.elkseur", "citoyen.elkseur"


@pytest.fixture(autouse=True)
def service_ia_arrete(monkeypatch):
    """Aucun appel réel : le service IA ne répond pas, le repli local de Sami répond à sa place."""
    appels = []

    class Client:
        def __init__(self, **_):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def post(self, url, json):
            appels.append((url, json))
            raise httpx.ConnectError("service IA arrêté")

    monkeypatch.setattr(anomalies_ia.httpx, "Client", Client)
    return appels


def _creer_plan(client, demo, type_code="C4", exercice=False) -> int:
    """Plan sans évacuation : pour les types qui l'exigent au déclenchement (L3), comme un exercice programmé."""
    demo(APC)
    if evac_decl(type_code):
        return plan_sans_evacuation("apc.elkseur@cadm.dz", type_code, f"Crise test {type_code}.", exercice)
    res = client.post(
        "/api/plans",
        headers=auth(demo(APC)),
        json={"type_code": type_code, "motif": f"Crise test {type_code}.", "exercice": exercice},
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _notifs(client, token, evenement: str) -> list[dict]:
    return [n for n in client.get("/api/notifications", headers=auth(token)).json() if n["evenement"] == evenement]


def test_declaration_evacuation_non_faite_signalee_au_pcf_sans_action_auto(client, demo, db):
    pid = _creer_plan(client, demo, type_code="C4")

    res = client.post(
        f"/api/plans/{pid}/anomalies-evacuation-ia/non-faite",
        headers=auth(demo(PC)),
        json={"motif_code": "acces_bloque", "precision": "Pont submergé sur l'oued."},
    )
    assert res.status_code == 201, res.text
    ano = res.json()
    assert ano["type_anomalie"] == "evacuation_non_faite"
    assert ano["statut"] == "signalee"
    assert ano["action_automatique"] is False
    assert 6 in ano["risques_loi_24_04"]
    assert "Pont submergé" in ano["raison"]

    # Le PCF du module 1 et l'autorité (directeur du PCF) reçoivent la notification ANOMALIE_EVACUATION.
    notifs_pcf = _notifs(client, demo(PCF_PC), "ANOMALIE_EVACUATION_IA")
    notifs_apc = _notifs(client, demo(APC), "ANOMALIE_EVACUATION_IA")
    assert len(notifs_pcf) == 1 and "aucune action automatique" in notifs_pcf[0]["message"].lower()
    assert len(notifs_apc) == 1

    # Vérification stricte : AUCUNE action automatique déclenchée.
    assert db.get(Plan, pid).etat == "declenche"
    assert list(db.scalars(select(Evacuation).where(Evacuation.plan_id == pid))) == []
    assert _notifs(client, demo(CITOYEN), "ANOMALIE_EVACUATION_IA") == []

    # Journalisation immuable.
    actions = list(db.scalars(select(Journal.action).where(Journal.objet_type == "plan", Journal.objet_id == pid)))
    assert "ANOMALIE_EVACUATION_IA_SIGNALEE" in actions

    # Le PCF prend connaissance (acquittement).
    acq = client.post(f"/api/anomalies-evacuation-ia/{ano['id']}/acquitter", headers=auth(demo(PCF_PC)))
    assert acq.status_code == 200, acq.text
    assert acq.json()["statut"] == "acquittee"
    assert acq.json()["acquittee_par"] is not None


def test_verification_ia_evacuation_manquante_sur_risque_loi_24_04(client, demo, db):
    pid = _creer_plan(client, demo, type_code="C2")

    res = client.post(f"/api/plans/{pid}/anomalies-evacuation-ia/verifier", headers=auth(demo(PCF_PC)), json={})
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["anomalie_detectee"] is True
    assert data["deja_signalee"] is False
    assert data["action_automatique"] is False
    assert 3 in data["risques_loi_24_04"]
    assert data["anomalie"]["type_anomalie"] == "evacuation_manquante"
    assert "24-04" in data["raison"]

    # Second appel : idempotent, ne crée pas de doublon.
    res2 = client.post(f"/api/plans/{pid}/anomalies-evacuation-ia/verifier", headers=auth(demo(PCF_PC)), json={})
    assert res2.status_code == 200
    assert res2.json()["deja_signalee"] is True

    # Aucune évacuation créée automatiquement.
    assert list(db.scalars(select(Evacuation).where(Evacuation.plan_id == pid))) == []


def test_verification_ia_sans_anomalie_sur_risque_non_concerne_c8(client, demo):
    pid = _creer_plan(client, demo, type_code="C8")

    res = client.post(f"/api/plans/{pid}/anomalies-evacuation-ia/verifier", headers=auth(demo(PCF_PC)), json={})
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["anomalie_detectee"] is False
    assert data["anomalie"] is None
    assert data["action_automatique"] is False


def test_rbac_declaration_non_faite_reservee_protection_civile(client, demo):
    pid = _creer_plan(client, demo, type_code="C2")

    r_m2 = client.post(
        f"/api/plans/{pid}/anomalies-evacuation-ia/non-faite",
        headers=auth(demo(M2)),
        json={"motif_code": "acces_bloque", "precision": ""},
    )
    assert r_m2.status_code == 403

    r_cit = client.post(
        f"/api/plans/{pid}/anomalies-evacuation-ia/non-faite",
        headers=auth(demo(CITOYEN)),
        json={"motif_code": "acces_bloque", "precision": ""},
    )
    assert r_cit.status_code == 403


# ------------------------------------------------------------------ intégration dans cette version


def _verifier(client, token, pid):
    return client.post(f"/api/plans/{pid}/anomalies-evacuation-ia/verifier", headers=auth(token), json={})


def test_c3_declenche_a_l_ecran_puis_evacuation_decidee(client, demo, service_ia_arrete):
    """C3 (risques climatiques) : pas de zone exigée au déclenchement (L3), donc évacuation manquante ; une fois
    l'évacuation décidée par l'autorité, le contrôle ne trouve plus rien."""
    pid = _creer_plan(client, demo, "C3")
    res = _verifier(client, demo(PC), pid).json()
    assert res["anomalie_detectee"] is True and res["anomalie"]["gravite"] == "haute"
    assert service_ia_arrete[0][0].endswith("/anomalies/evacuation") and service_ia_arrete[0][1]["type_code"] == "C3"
    assert len(_notifs(client, demo(APC), "ANOMALIE_EVACUATION_IA")) == 1
    evac = client.post(f"/api/plans/{pid}/evacuations", headers=auth(demo(APC)), json=evac_decl("C2")["evacuation"])
    assert evac.status_code == 201, evac.text
    apres = _verifier(client, demo(APC), pid).json()
    assert apres["anomalie_detectee"] is False and "1 évacuation(s)" in apres["raison"]


def test_reponse_du_service_ia_reprise_sans_jamais_agir(client, demo, db, monkeypatch):
    pid = _creer_plan(client, demo, "C3")

    class Client:
        def __init__(self, **_):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def post(self, url, json):
            return httpx.Response(200, json={
                "anomalie_detectee": True, "type_anomalie": "evacuation_manquante", "gravite": "moyenne",
                "raison": "Raison du service IA.", "recommandation_humaine": "À vérifier.", "risques_loi_24_04": [5],
                "action_automatique": True, "sources": ["S"]})

    monkeypatch.setattr(anomalies_ia.httpx, "Client", Client)
    res = _verifier(client, demo(PCF_PC), pid).json()
    assert res["raison"] == "Raison du service IA." and res["anomalie"]["gravite"] == "moyenne"
    assert res["action_automatique"] is False and res["anomalie"]["action_automatique"] is False
    assert list(db.scalars(select(Evacuation).where(Evacuation.plan_id == pid))) == []


def test_droits_les_plus_stricts(client, demo):
    """Autorité et Protection civile du plan seulement ; 404 pour un plan d'un autre territoire."""
    pid = _creer_plan(client, demo, "C3")
    ano = _verifier(client, demo(PCF_PC), pid).json()["anomalie"]
    url, acquitter = f"/api/plans/{pid}/anomalies-evacuation-ia", f"/api/anomalies-evacuation-ia/{ano['id']}/acquitter"
    for compte in (PC, PCF_PC, APC, "wali"):
        assert len(client.get(url, headers=auth(demo(compte))).json()) == 1, compte
        assert len(client.get("/api/anomalies-evacuation-ia", headers=auth(demo(compte))).json()) == 1, compte
    # Autre module du plan : aucune anomalie, ni contrôle, ni prise de connaissance.
    assert client.get(url, headers=auth(demo(M2))).json() == []
    assert client.get("/api/anomalies-evacuation-ia", headers=auth(demo(M2))).json() == []
    assert _verifier(client, demo(M2), pid).status_code == 403
    assert client.post(acquitter, headers=auth(demo(M2))).status_code == 403
    # Le PCO signale, le PCF prend connaissance ; le wali lit sans agir sur un plan communal non rattaché.
    assert client.post(acquitter, headers=auth(demo(PC))).status_code == 403
    assert client.post(acquitter, headers=auth(demo("wali"))).status_code == 403
    assert _verifier(client, demo("wali"), pid).status_code == 403
    # Citoyen : refusé. Autre commune : le plan n'existe pas pour elle.
    for chemin in (url, "/api/anomalies-evacuation-ia"):
        assert client.get(chemin, headers=auth(demo(CITOYEN))).status_code == 403
    for compte in ("apc.a", "resp.m1.a"):
        ailleurs = auth(demo(compte))
        assert client.get(url, headers=ailleurs).status_code == 404
        assert client.post(f"{url}/verifier", headers=ailleurs, json={}).status_code == 404
        assert client.post(f"{url}/non-faite", headers=ailleurs, json={"motif_code": "acces_bloque"}).status_code == 404
        assert client.post(acquitter, headers=ailleurs).status_code == 404
        assert client.get("/api/anomalies-evacuation-ia", headers=ailleurs).json() == []
    assert client.post(acquitter, headers=auth(demo(APC))).json()["statut"] == "acquittee"


def test_separee_des_anomalies_signalees_a_la_main(client, demo, db):
    """L3 et IA3 dans deux tables : un signalement de l'une n'apparaît jamais dans l'autre."""
    pid = _creer_plan(client, demo, "C3")
    _verifier(client, demo(PC), pid)
    assert client.get(f"/api/plans/{pid}/anomalies-evacuation", headers=auth(demo(APC))).json() == []
    eid = client.post(f"/api/plans/{pid}/evacuations", headers=auth(demo(APC)),
                      json=evac_decl("C2")["evacuation"]).json()["id"]
    res = client.post(f"/api/evacuations/{eid}/anomalies", headers=auth(demo(PC)),
                      json={"nature": "non_faite", "motif_code": "refus_habitants", "precision": ""})
    assert res.status_code == 201, res.text
    assert len(client.get(f"/api/plans/{pid}/anomalies-evacuation-ia", headers=auth(demo(APC))).json()) == 1
    assert len(list(db.scalars(select(AnomalieEvacuation)))) == len(list(db.scalars(select(AnomalieEvacuationIA)))) == 1


def test_exercice_et_textes_arabes(client, demo):
    # Lot 1 (18/12, décision du chef de projet) : pendant un exercice, l'IA d'aide est muette : le contrôle de l'IA
    # n'est pas appelé sur un plan d'exercice (409), rien n'est signalé, la liste reste vide.
    pid = _creer_plan(client, demo, "C2", exercice=True)
    res = _verifier(client, demo(PCF_PC), pid)
    assert res.status_code == 409 and res.json()["detail_ar"]
    assert _notifs(client, demo(APC), "ANOMALIE_EVACUATION_IA") == []
    assert client.get(f"/api/plans/{pid}/anomalies-evacuation-ia", headers=auth(demo(APC))).json() == []
    reel = _creer_plan(client, demo, "C2")
    res = _verifier(client, demo(PCF_PC), reel).json()
    assert res["raison_ar"].startswith("رُصد إخلاء ناقص")
    assert "رقم 3 (الفيضانات)" in res["raison_ar"] and "الاستعجال" in res["raison_ar"]
    assert res["recommandation_humaine_ar"] and res["mention_gouvernance_ar"]
    [note] = _notifs(client, demo(APC), "ANOMALIE_EVACUATION_IA")
    assert "[EXERCICE]" not in note["message"]
    assert note["message_ar"].startswith("[تنبيه الذكاء الاصطناعي] رُصد إخلاء ناقص")
    for type_code, precision in (("C4", ""), ("C5", "Pont coupé."), ("C8", "Accès fermé."), ("C7", "")):
        plan = _creer_plan(client, demo, type_code)
        ano = client.post(f"/api/plans/{plan}/anomalies-evacuation-ia/non-faite", headers=auth(demo(PC)),
                          json={"motif_code": "acces_bloque", "precision": precision}).json()
        assert "المنطقة مقطوع" in ano["raison_ar"] and precision in ano["raison_ar"]
        assert "Risques" not in ano["raison_ar"].replace("Accès", ""), ano["raison_ar"]
    sans = _verifier(client, demo(PCF_PC), plan).json()
    assert sans["anomalie_detectee"] is False and sans["raison_ar"].startswith("لم يُرصد")


def test_motif_autre_et_declaration_reservee_a_la_protection_civile(client, demo):
    pid = _creer_plan(client, demo, "C3")
    url = f"/api/plans/{pid}/anomalies-evacuation-ia/non-faite"
    assert client.post(url, headers=auth(demo(PC)), json={"motif_code": "autre", "precision": " "}).status_code == 422
    assert client.post(url, headers=auth(demo(PC)), json={"motif_code": "inconnu"}).status_code == 422
    assert client.post(url, headers=auth(demo(APC)), json={"motif_code": "acces_bloque"}).status_code == 403
