"""L3 : corrections après la relecture adverse du 12/12 (alerte et évacuation).

1. Alerte d'exercice : rien au public (pas de notification aux citoyens, ni à la mise en alerte ni à la levée).
2. Un exercice (alerte ou plan) ne bloque pas une alerte réelle ; pas d'alerte d'exercice par-dessus un plan ou une
   alerte du même type.
3. Anomalies « évacuation non faite » réservées à l'autorité et à la Protection civile (comme la main courante).
4. Plan de wilaya : les alertes du même type mises par les P/APC de ses communes sont closes.
5. Zone d'évacuation obligatoire côté serveur au déclenchement des plans C1, C2, C4, C5, C6, C9 (route du plan et
   acceptation d'une demande).
"""

from sqlalchemy import select

from app.modules.plans.models import AlerteAutorite, DemandeDeclenchement, Plan
from tests.conftest import EVAC_DECL, auth

APC, WALI, PC = "apc.elkseur", "wali", "resp.m1.elkseur"
CITOYEN = "citoyen.elkseur"


def _notifs(client, token, evenement):
    return [n for n in client.get("/api/notifications", headers=auth(token)).json() if n["evenement"] == evenement]


def _alerter(client, token, type_code="C2", exercice=False):
    return client.post("/api/alertes-autorite", headers=auth(token),
                       json={"type_code": type_code, "motif_code": "menace", "precision": "Crue annoncée.",
                             "exercice": exercice})


def _lever(client, token, alerte_id):
    return client.post(f"/api/alertes-autorite/{alerte_id}/lever", headers=auth(token),
                       json={"motif_code": "menace_ecartee"})


def _declencher(client, token, type_code="C2", **extra):
    return client.post("/api/plans", headers=auth(token),
                       json={"type_code": type_code, "motif": "Crue de l'oued Soummam.", **extra})


# ---------------------------------------------------------------------- 1. exercice : rien au public


def test_alerte_d_exercice_aucune_notification_aux_citoyens(client, demo):
    citoyen, apc = demo(CITOYEN), demo(APC)
    alerte = _alerter(client, apc, exercice=True)
    assert alerte.status_code == 201, alerte.text
    assert _notifs(client, citoyen, "ALERTE_AUTORITE") == []
    assert client.get("/api/situation", headers=auth(citoyen)).json()["alertes_autorite"] == []
    # Les modules prévus sont prévenus (préparation de l'exercice), avec le marqueur [EXERCICE].
    notes = _notifs(client, demo(PC), "ALERTE_AUTORITE")
    assert len(notes) == 1 and "[EXERCICE]" in notes[0]["message"]
    assert _lever(client, apc, alerte.json()["id"]).status_code == 200
    assert _notifs(client, citoyen, "ALERTE_AUTORITE_LEVEE") == []
    # Une alerte de wilaya d'exercice ne prévient pas non plus les citoyens de ses communes.
    assert _alerter(client, demo(WALI), type_code="C4", exercice=True).status_code == 201
    assert _notifs(client, citoyen, "ALERTE_AUTORITE") == []


# ---------------------------------------------------------------------- 2. exercice et réel séparés


def test_alerte_d_exercice_ne_bloque_pas_l_alerte_reelle(client, demo, db):
    apc = demo(APC)
    exercice = _alerter(client, apc, exercice=True)
    assert exercice.status_code == 201, exercice.text
    # Pas deux exercices du même type en même temps.
    assert _alerter(client, apc, exercice=True).status_code == 409
    # Une vraie menace : l'alerte réelle passe, et les citoyens sont prévenus.
    reelle = _alerter(client, apc)
    assert reelle.status_code == 201, reelle.text
    assert len(_notifs(client, demo(CITOYEN), "ALERTE_AUTORITE")) == 1
    actives = db.scalars(select(AlerteAutorite).where(AlerteAutorite.levee_le.is_(None))).all()
    assert sorted(a.exercice for a in actives) == [False, True]
    # Doublon réel refusé.
    assert _alerter(client, apc).status_code == 409


def test_pas_d_alerte_d_exercice_par_dessus_une_alerte_reelle(client, demo):
    apc = demo(APC)
    assert _alerter(client, apc).status_code == 201
    assert _alerter(client, apc, exercice=True).status_code == 409
    options = client.get("/api/alertes-autorite/options", headers=auth(apc)).json()
    c2 = next(t for t in options["types"] if t["code"] == "C2")
    assert c2["en_alerte"] is True and c2["bloque_exercice"] is True


def test_plan_d_exercice_ne_bloque_pas_l_alerte_reelle(client, demo):
    apc = demo(APC)
    plan = _declencher(client, apc, exercice=True, evacuation=EVAC_DECL)
    assert plan.status_code == 201, plan.text
    options = client.get("/api/alertes-autorite/options", headers=auth(apc)).json()
    c2 = next(t for t in options["types"] if t["code"] == "C2")
    assert c2["plan_actif"] is False and c2["bloque_exercice"] is True
    # Pas d'alerte d'exercice par-dessus le plan d'exercice ; l'alerte réelle passe.
    assert _alerter(client, apc, exercice=True).status_code == 409
    assert _alerter(client, apc).status_code == 201


def test_plan_reel_bloque_les_deux_alertes(client, demo):
    apc = demo(APC)
    assert _declencher(client, apc, evacuation=EVAC_DECL).status_code == 201
    assert _alerter(client, apc).status_code == 409
    assert _alerter(client, apc, exercice=True).status_code == 409


# ---------------------------------------------------------------------- 3. anomalies réservées


def test_anomalies_reservees_a_l_autorite_et_a_la_protection_civile(client, demo):
    apc = demo(APC)
    pid = _declencher(client, apc, evacuation=EVAC_DECL).json()["id"]
    e = client.get(f"/api/plans/{pid}/evacuations", headers=auth(apc)).json()[0]
    res = client.post(f"/api/evacuations/{e['id']}/anomalies", headers=auth(demo(PC)),
                      json={"nature": "non_faite", "motif_code": "refus_habitants", "precision": "Famille X refuse rue Y."})
    assert res.status_code == 201, res.text
    # L'autorité et la Protection civile la lisent.
    for compte in (APC, PC):
        assert len(client.get(f"/api/plans/{pid}/anomalies-evacuation", headers=auth(demo(compte))).json()) == 1, compte
        detail = client.get(f"/api/evacuations/{e['id']}", headers=auth(demo(compte))).json()
        assert detail["anomalies_ouvertes"] == 1 and len(detail["anomalies"]) == 1, compte
    # Le module 2, prévenu de l'évacuation, lit l'évacuation mais pas l'anomalie (ni sa précision dictée).
    m2 = demo("resp.m2.elkseur")
    assert client.get(f"/api/plans/{pid}/anomalies-evacuation", headers=auth(m2)).json() == []
    detail = client.get(f"/api/evacuations/{e['id']}", headers=auth(m2))
    assert detail.status_code == 200
    assert detail.json()["anomalies"] == [] and detail.json()["anomalies_ouvertes"] == 0
    assert "Famille X" not in detail.text


# ---------------------------------------------------------------------- 4. plan de wilaya


def test_plan_de_wilaya_clot_les_alertes_des_communes(client, demo, db):
    apc = demo(APC)
    # L'exercice d'abord (une alerte d'exercice n'est pas permise par-dessus une alerte réelle), puis la vraie menace.
    exercice = _alerter(client, apc, exercice=True).json()
    commune = _alerter(client, apc).json()
    autre_type = _alerter(client, apc, type_code="C3").json()
    plan = _declencher(client, demo(WALI), evacuation=EVAC_DECL)
    assert plan.status_code == 201, plan.text
    close = client.get(f"/api/alertes-autorite/{commune['id']}", headers=auth(apc)).json()
    assert close["active"] is False and close["levee_motif_code"] == "plan_declenche"
    assert close["plan_id"] == plan.json()["id"]
    # Le plan réel ne clôt ni l'alerte d'exercice ni celle d'un autre type.
    assert client.get(f"/api/alertes-autorite/{exercice['id']}", headers=auth(apc)).json()["active"] is True
    assert client.get(f"/api/alertes-autorite/{autre_type['id']}", headers=auth(apc)).json()["active"] is True
    # Le P/APC apprend que son alerte est close par le plan de wilaya ; le citoyen n'a plus le bandeau de l'alerte.
    notes = [n for n in _notifs(client, apc, "ALERTE_LEVEE") if n["objet_type"] == "alerte" and n["objet_id"] == commune["id"]]
    assert len(notes) == 1 and "est close" in notes[0]["message"]
    restantes = client.get("/api/situation", headers=auth(demo(CITOYEN))).json()["alertes_autorite"]
    assert commune["reference"] not in [a["reference"] for a in restantes]


# ---------------------------------------------------------------------- 5. évacuation obligatoire au déclenchement


def test_declenchement_sans_zone_d_evacuation_refuse_pour_les_types_a_evacuer(client, demo, db):
    apc = demo(APC)
    for type_code in ("C1", "C2", "C4", "C5", "C6", "C9"):
        res = _declencher(client, apc, type_code=type_code)
        assert res.status_code == 422, (type_code, res.text)
        assert "évacuation est décidée au déclenchement" in res.json()["detail"]
    assert db.scalars(select(Plan)).all() == []
    # En exercice aussi (le déclenchement par l'autorité simule le vrai).
    assert _declencher(client, apc, exercice=True).status_code == 422
    # Les autres types se déclenchent sans zone (et la refusent).
    assert _declencher(client, apc, type_code="C3").status_code == 201
    assert _declencher(client, apc, type_code="C2", evacuation=EVAC_DECL).status_code == 201


def test_accepter_une_demande_sans_zone_d_evacuation_refuse(client, demo, db):
    demande = client.post("/api/demandes", headers=auth(demo(APC)),
                          json={"motif": "Crue au-delà de la commune.", "type_code": "C2"}).json()
    url = f"/api/demandes/{demande['id']}/traiter"
    res = client.post(url, headers=auth(demo(WALI)), json={"accepter": True})
    assert res.status_code == 422, res.text
    db.expire_all()
    assert db.get(DemandeDeclenchement, demande["id"]).etat == "en_attente"
    assert db.scalars(select(Plan)).all() == []
    # Refuser reste possible sans zone ; accepter avec la zone déclenche le plan.
    res = client.post(url, headers=auth(demo(WALI)), json={"accepter": True, "evacuation": EVAC_DECL})
    assert res.status_code == 200 and res.json()["plan"] is not None


# ---------------------------------------------------------------------- 6. rapport : codes pour l'écran


def test_rapport_de_levee_donne_les_codes_des_anomalies(client, demo, db):
    from app.modules.rapports.service import RapportService

    apc = demo(APC)
    pid = _declencher(client, apc, evacuation=EVAC_DECL).json()["id"]
    e = client.get(f"/api/plans/{pid}/evacuations", headers=auth(apc)).json()[0]
    anomalie = client.post(f"/api/evacuations/{e['id']}/anomalies", headers=auth(demo(PC)),
                           json={"nature": "pas_commencee", "motif_code": "acces_impossible"}).json()
    client.post(f"/api/evacuations/anomalies/{anomalie['id']}/traiter", headers=auth(apc),
                json={"motif_code": "forces_ordre"})
    ligne = RapportService(db)._contenu(db.get(Plan, pid))["anomalies_evacuation"][0]
    assert (ligne["nature_code"], ligne["motif_code"], ligne["traitement_code"]) == (
        "pas_commencee", "acces_impossible", "forces_ordre")
    assert ligne["motif"] == "Accès à la zone impossible"
