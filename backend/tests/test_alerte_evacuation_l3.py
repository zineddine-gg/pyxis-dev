"""L3 (11/12, Jira EQ02-452) : alerte et évacuation.

1. Mise en alerte d'un territoire par son autorité, sans déclencher le plan (décret 19-59, art. 27 et 34).
2. Ministre prévenu de la mise en alerte d'une wilaya (art. 27 al. 2), sinon document à transmettre par le wali.
3. Citoyens du territoire prévenus à la mise en alerte et à la levée, avec les consignes du type (loi 24-04).
4. Évacuation décidée au déclenchement pour C1, C2, C4, C5, C6, C9 ; plus de proposition par la Protection civile.
5. « Évacuation non faite » signalée par la Protection civile : anomalie traitée par l'autorité.
"""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.modules.auth.models import User
from app.modules.journal.models import Journal
from tests.conftest import auth, evac_decl
from tests.oc10 import amizour

APC, WALI, PC, PCF_PC = "apc.elkseur", "wali", "resp.m1.elkseur", "pcf.elkseur"
CERCLE = {"latitude": 36.684, "longitude": 4.852, "rayon_m": 400}
EVACUATION = {**CERCLE, "motif_code": "montee_eaux", "precision": "", "consignes": ["point_regroupement"]}


def _notifs(client, token, evenement):
    return [n for n in client.get("/api/notifications", headers=auth(token)).json() if n["evenement"] == evenement]


def _alerter(client, token, type_code="C2", motif_code="menace", precision="Crue annoncée de l'oued.", **extra):
    return client.post("/api/alertes-autorite", headers=auth(token),
                       json={"type_code": type_code, "motif_code": motif_code, "precision": precision, **extra})


def _journal(db, action):
    return list(db.scalars(select(Journal).where(Journal.action == action).order_by(Journal.id)))


def _declencher(client, token, type_code="C2", **extra):
    return client.post("/api/plans", headers=auth(token),
                       json={**evac_decl(type_code), "type_code": type_code, "motif": "Crue de l'oued Soummam.", **extra})


# ---------------------------------------------------------------------- 1. mise en alerte par l'autorité


def test_mise_en_alerte_sans_declencher_le_plan_puis_levee(client, demo, db):
    apc = demo(APC)
    options = client.get("/api/alertes-autorite/options", headers=auth(apc)).json()
    assert options["territoire"]["nom"] == "El Kseur"
    assert [t["code"] for t in options["types"]] == [f"C{i}" for i in range(1, 11)]
    assert "menace" in options["motifs"]

    res = _alerter(client, apc)
    assert res.status_code == 201, res.text
    alerte = res.json()
    assert alerte["active"] and alerte["territoire"]["nom"] == "El Kseur" and alerte["type_code"] == "C2"
    assert alerte["ministre_prevenus"] is None and alerte["peut_lever"] is True
    assert alerte["mise_par"].startswith("Président de l'APC")
    # Le plan n'est pas déclenché.
    plans = client.get("/api/plans", headers=auth(apc)).json()
    plans = plans["items"] if isinstance(plans, dict) else plans
    assert not [p for p in plans if p["type_code"] == "C2" and p["actif"]]
    # PCO et PCF des modules prévus pour C2 en urgence prévenus ; pas un module non prévu.
    assert len(_notifs(client, demo(PC), "ALERTE_AUTORITE")) == 1
    assert len(_notifs(client, demo(PCF_PC), "ALERTE_AUTORITE")) == 1
    # Doublon et type inconnu refusés ; « autre » exige une précision.
    assert _alerter(client, apc).status_code == 409
    assert _alerter(client, apc, type_code="C99").status_code == 404
    assert _alerter(client, apc, type_code="C3", motif_code="autre", precision="").status_code == 422
    assert _alerter(client, apc, type_code="C3", motif_code="inconnu").status_code == 422
    # Journal avec le marqueur d'exercice.
    ligne = _journal(db, "ALERTE_AUTORITE")[-1]
    assert ligne.objet_type == "alerte" and ligne.details["exercice"] is False and ligne.details["type"] == "C2"

    # Levée à la main par l'autorité, motif prédéfini.
    res = client.post(f"/api/alertes-autorite/{alerte['id']}/lever", headers=auth(apc),
                      json={"motif_code": "menace_ecartee"})
    assert res.status_code == 200, res.text
    assert res.json()["active"] is False and res.json()["levee_motif_code"] == "menace_ecartee"
    assert client.post(f"/api/alertes-autorite/{alerte['id']}/lever", headers=auth(apc),
                       json={"motif_code": "menace_ecartee"}).status_code == 409
    assert len(_notifs(client, demo(PC), "ALERTE_AUTORITE_LEVEE")) == 1
    assert _journal(db, "ALERTE_AUTORITE_LEVEE")
    # Une nouvelle alerte du même type est de nouveau possible.
    assert _alerter(client, apc).status_code == 201


def test_droits_de_mise_en_alerte(client, demo):
    alerte = _alerter(client, demo(APC)).json()
    # Ni un module, ni un citoyen, ni le SG ne mettent le territoire en alerte.
    for compte in (PC, "resp.m2.elkseur", "citoyen.elkseur"):
        assert _alerter(client, demo(compte)).status_code == 403, compte
    assert client.get("/api/alertes-autorite/options", headers=auth(demo(PC))).status_code == 403
    # Le wali ne lève pas l'alerte du P/APC (chacun son territoire) ; un module non plus.
    for compte in (WALI, PC):
        res = client.post(f"/api/alertes-autorite/{alerte['id']}/lever", headers=auth(demo(compte)),
                          json={"motif_code": "menace_ecartee"})
        assert res.status_code == 403, compte
    # Une autre commune ne lit pas l'alerte d'El Kseur.
    assert client.get(f"/api/alertes-autorite/{alerte['id']}", headers=auth(demo("apc.bejaia"))).status_code == 404
    # Le wali la lit (sa wilaya contient El Kseur).
    assert any(a["id"] == alerte["id"] for a in client.get("/api/alertes-autorite", headers=auth(demo(WALI))).json())


def test_le_representant_met_en_alerte_au_nom_de_l_autorite(client, admin_token, jour, db):
    s = amizour(client, admin_token)
    from datetime import UTC, datetime

    fin = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    res = client.post("/api/delegations", headers=s.h("apc"),
                      json={"delegue_id": s.id("sg"), "fin": fin, "motif": "deplacement"})
    assert res.status_code == 201, res.text
    res = client.post("/api/alertes-autorite", headers=s.h("sg"),
                      json={"type_code": "C2", "motif_code": "menace", "precision": ""})
    assert res.status_code == 201, res.text
    assert res.json()["territoire"]["nom"] == "Amizour"
    assert _journal(db, "ALERTE_AUTORITE")[-1].details["au_nom_de"] == "P/APC d'Amizour"
    # L'autorité représentée apprend ce que son représentant a fait en son nom ; elle lève elle-même l'alerte.
    res = client.post(f"/api/alertes-autorite/{res.json()['id']}/lever", headers=s.h("apc"),
                      json={"motif_code": "retour_normale"})
    assert res.status_code == 200, res.text


def test_declencher_le_plan_clot_l_alerte(client, demo, db):
    apc = demo(APC)
    alerte = _alerter(client, apc).json()
    # Une alerte d'un autre type reste en cours.
    autre = _alerter(client, apc, type_code="C3").json()
    plan = _declencher(client, apc)
    assert plan.status_code == 201, plan.text
    close = client.get(f"/api/alertes-autorite/{alerte['id']}", headers=auth(apc)).json()
    assert close["active"] is False and close["levee_motif_code"] == "plan_declenche"
    assert close["plan_id"] == plan.json()["id"]
    assert client.get(f"/api/alertes-autorite/{autre['id']}", headers=auth(apc)).json()["active"] is True
    # Plus d'alerte possible pour un type dont le plan est déclenché.
    assert _alerter(client, apc).status_code == 409
    assert _journal(db, "PLAN_DECLENCHE")[-1].details["alertes_autorite_closes"] == [alerte["id"]]


# ---------------------------------------------------------------------- 2. ministre


def test_alerte_de_wilaya_ministre_prevenu(client, demo):
    res = _alerter(client, demo(WALI))
    assert res.status_code == 201, res.text
    alerte = res.json()
    assert alerte["territoire"]["niveau"] == "wilaya" and alerte["ministre_prevenus"] == 1
    assert alerte["a_transmettre"] is False
    notes = _notifs(client, demo("ministre"), "MISE_EN_ALERTE")
    assert len(notes) == 1 and notes[0]["objet_type"] == "alerte" and "sans déclenchement du plan" in notes[0]["message"]
    assert _notifs(client, demo(WALI), "ALERTE_A_TRANSMETTRE") == []
    # Levée : le ministre est prévenu aussi.
    client.post(f"/api/alertes-autorite/{alerte['id']}/lever", headers=auth(demo(WALI)), json={"motif_code": "menace_ecartee"})
    assert len(_notifs(client, demo("ministre"), "ALERTE_LEVEE")) == 1


def test_alerte_de_wilaya_sans_compte_du_ministre_document_a_transmettre(client, demo, db):
    wali = demo(WALI)
    for compte in db.scalars(select(User).where(User.role_code == "ministre")):
        compte.actif = False
    db.commit()
    alerte = _alerter(client, wali).json()
    assert alerte["ministre_prevenus"] == 0 and alerte["a_transmettre"] is True
    notes = _notifs(client, wali, "ALERTE_A_TRANSMETTRE")
    assert len(notes) == 1 and "transmettez-le par vos canaux" in notes[0]["message"]
    pdf = client.get(f"/api/alertes-autorite/{alerte['id']}/pdf", headers=auth(wali))
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF") and alerte["reference"] in pdf.headers["content-disposition"]


def test_alerte_communale_le_ministre_n_est_pas_prevenu(client, demo):
    _alerter(client, demo(APC))
    assert _notifs(client, demo("ministre"), "MISE_EN_ALERTE") == []


# ---------------------------------------------------------------------- 3. citoyens


def test_citoyens_prevenus_avec_les_consignes_du_type(client, demo, db):
    from app.modules.organismes.models import TypeCatastrophe

    consignes = db.get(TypeCatastrophe, "C2").consignes
    citoyen = demo("citoyen.elkseur")
    alerte = _alerter(client, demo(APC)).json()
    notes = _notifs(client, citoyen, "ALERTE_AUTORITE")
    assert len(notes) == 1 and "El Kseur est en alerte" in notes[0]["message"]
    if consignes:
        assert consignes.strip()[:30] in notes[0]["message"]
    situation = client.get("/api/situation", headers=auth(citoyen)).json()
    assert [a["reference"] for a in situation["alertes_autorite"]] == [alerte["reference"]]
    assert situation["alertes_autorite"][0]["consignes"] == (consignes or "")
    publique = client.get("/api/situation/publique").json()
    assert alerte["reference"] in [a["reference"] for a in publique["alertes_autorite"]]
    # Un citoyen d'une autre commune n'est pas prévenu.
    assert _notifs(client, demo("citoyen.a"), "ALERTE_AUTORITE") == []
    # Levée : les citoyens sont prévenus.
    client.post(f"/api/alertes-autorite/{alerte['id']}/lever", headers=auth(demo(APC)), json={"motif_code": "menace_ecartee"})
    assert len(_notifs(client, citoyen, "ALERTE_AUTORITE_LEVEE")) == 1
    assert client.get("/api/situation", headers=auth(citoyen)).json()["alertes_autorite"] == []


def test_alerte_de_wilaya_previent_les_citoyens_de_ses_communes(client, demo):
    _alerter(client, demo(WALI))
    assert len(_notifs(client, demo("citoyen.elkseur"), "ALERTE_AUTORITE")) == 1


def test_alerte_d_exercice_pas_diffusee_au_public(client, demo):
    alerte = _alerter(client, demo(APC), exercice=True).json()
    assert alerte["exercice"] is True
    assert alerte["reference"] not in [a["reference"] for a in client.get("/api/situation/publique").json()["alertes_autorite"]]
    # Relecture du 12/12 : aucune notification aux citoyens, ni à la mise en alerte ni à la levée.
    citoyen = demo("citoyen.elkseur")
    assert _notifs(client, citoyen, "ALERTE_AUTORITE") == []
    client.post(f"/api/alertes-autorite/{alerte['id']}/lever", headers=auth(demo(APC)), json={"motif_code": "menace_ecartee"})
    assert _notifs(client, citoyen, "ALERTE_AUTORITE_LEVEE") == []


# ---------------------------------------------------------------------- 4. évacuation au déclenchement


@pytest.mark.parametrize("type_code", ["C1", "C2"])
def test_evacuation_decidee_au_declenchement(client, demo, db, type_code):
    apc = demo(APC)
    options = client.get("/api/plans/evacuation-au-declenchement/options", headers=auth(apc),
                         params={"type_code": type_code}).json()
    assert options["au_declenchement"] is True and options["territoire"]["nom"] == "El Kseur"
    assert options["types_au_declenchement"] == ["C1", "C2", "C4", "C5", "C6", "C9"]
    assert 1 in [m["numero"] for m in options["modules"] if m["par_defaut"]]
    res = _declencher(client, apc, type_code=type_code, evacuation=EVACUATION)
    assert res.status_code == 201, res.text
    pid = res.json()["id"]
    evacuations = client.get(f"/api/plans/{pid}/evacuations", headers=auth(apc)).json()
    assert len(evacuations) == 1
    e = evacuations[0]
    assert e["etat"] == "decidee" and e["au_declenchement"] is True and e["rayon_m"] == 400
    assert e["decidee_par"]["fonction"].startswith("Président de l'APC") and e["proposee_par"] is None
    # Transmise aux modules comme une décision directe.
    assert len(_notifs(client, demo("resp.m2.elkseur"), "EVACUATION_DECIDEE")) == 1
    ligne = _journal(db, "EVACUATION_DECIDEE")[-1]
    assert ligne.details["au_declenchement"] is True and ligne.objet_id == pid
    # Le déclenchement est journalisé d'abord, l'évacuation juste après (relecture du 12/12 : ordre de la chronologie).
    declenche = _journal(db, "PLAN_DECLENCHE")[-1]
    assert declenche.details["evacuation"] is True and declenche.id < ligne.id and ligne.details["evacuation"] == e["id"]


def test_pas_d_evacuation_d_office_pour_c3(client, demo):
    apc = demo(APC)
    options = client.get("/api/plans/evacuation-au-declenchement/options", headers=auth(apc),
                         params={"type_code": "C3"}).json()
    assert options["au_declenchement"] is False
    # Refusée au déclenchement, et rien n'est créé (ni plan, ni évacuation).
    assert _declencher(client, apc, type_code="C3", evacuation=EVACUATION).status_code == 422
    res = _declencher(client, apc, type_code="C3")
    assert res.status_code == 201, res.text
    assert client.get(f"/api/plans/{res.json()['id']}/evacuations", headers=auth(apc)).json() == []
    # L'autorité peut toujours décider une évacuation à la main pendant le plan.
    res = client.post(f"/api/plans/{res.json()['id']}/evacuations", headers=auth(apc), json=EVACUATION)
    assert res.status_code == 201 and res.json()["au_declenchement"] is False


def test_evacuation_au_declenchement_invalide_annule_le_declenchement(client, demo):
    apc = demo(APC)
    res = _declencher(client, apc, evacuation={**EVACUATION, "rayon_m": None})
    assert res.status_code == 422
    assert _declencher(client, apc).status_code == 201  # aucun plan C2 n'avait été créé


def test_options_au_declenchement_reservees_a_l_autorite(client, demo):
    res = client.get("/api/plans/evacuation-au-declenchement/options", headers=auth(demo(PC)),
                     params={"type_code": "C2"})
    assert res.status_code == 403


def test_proposition_par_la_protection_civile_retiree(client, demo):
    pid = _declencher(client, demo(APC), type_code="C4").json()["id"]
    res = client.post(f"/api/plans/{pid}/evacuations", headers=auth(demo(PC)), json=EVACUATION)
    assert res.status_code == 403 and "ne la propose plus" in res.json()["detail"]
    assert client.get(f"/api/plans/{pid}/evacuations/options", headers=auth(demo(PC))).status_code == 403
    # L'autorité décide toujours, la Protection civile lit.
    assert client.get(f"/api/plans/{pid}/evacuations/options", headers=auth(demo(APC))).json()["role"] == "decider"
    assert client.post(f"/api/plans/{pid}/evacuations", headers=auth(demo(APC)), json=EVACUATION).status_code == 201
    # Celle décidée au déclenchement (C4, relecture du 12/12) et celle décidée ensuite.
    assert len(client.get(f"/api/plans/{pid}/evacuations", headers=auth(demo(PC))).json()) == 2


# ---------------------------------------------------------------------- 5. évacuation non faite


def _evacuation_en_cours(client, demo):
    res = _declencher(client, demo(APC), evacuation=EVACUATION)
    assert res.status_code == 201, res.text
    pid = res.json()["id"]
    return pid, client.get(f"/api/plans/{pid}/evacuations", headers=auth(demo(APC))).json()[0]


def test_evacuation_non_faite_signalee_puis_traitee(client, demo, db):
    pid, e = _evacuation_en_cours(client, demo)
    assert client.get(f"/api/evacuations/{e['id']}", headers=auth(demo(PC))).json()["peut_signaler"] is True
    assert client.get(f"/api/evacuations/{e['id']}", headers=auth(demo(APC))).json()["peut_signaler"] is False
    res = client.post(f"/api/evacuations/{e['id']}/anomalies", headers=auth(demo(PCF_PC)),
                      json={"nature": "pas_commencee", "motif_code": "moyens_insuffisants",
                            "precision": "Pas de bus au point de regroupement.", "latitude": 36.684, "longitude": 4.85})
    assert res.status_code == 201, res.text
    anomalie = res.json()
    assert anomalie["ouverte"] and anomalie["nature"] == "pas_commencee" and anomalie["latitude"] == 36.684
    # Autorités prévenues (notification sonore côté écran : événement EVACUATION_NON_FAITE).
    notes = _notifs(client, demo(APC), "EVACUATION_NON_FAITE")
    assert len(notes) == 1 and "pas commencée" in notes[0]["message"]
    # Badge de la console : anomalies ouvertes du plan.
    ouvertes = client.get(f"/api/plans/{pid}/anomalies-evacuation", headers=auth(demo(APC)),
                          params={"ouvertes": True}).json()
    assert [a["id"] for a in ouvertes] == [anomalie["id"]] and ouvertes[0]["peut_traiter"] is True
    detail = client.get(f"/api/evacuations/{e['id']}", headers=auth(demo(APC))).json()
    assert detail["anomalies_ouvertes"] == 1
    # Journal et main courante.
    assert _journal(db, "EVACUATION_NON_FAITE")[-1].objet_id == pid
    from app.modules.auth.repository import UserRepository
    from app.modules.plans.main_courante import MainCouranteService

    apc_user = UserRepository(db).get_by_email("apc.elkseur@cadm.dz")
    _, _, lignes = MainCouranteService(db).lire(pid, apc_user, categorie="evacuation")
    assert any("Évacuation pas commencée signalée par la Protection civile" in ligne.libelle for ligne in lignes)
    assert not any("bus" in ligne.libelle for ligne in lignes)

    # La Protection civile ne traite pas ; l'autorité le fait, avec un motif prédéfini.
    url = f"/api/evacuations/anomalies/{anomalie['id']}/traiter"
    assert client.post(url, headers=auth(demo(PC)), json={"motif_code": "moyens_envoyes"}).status_code == 403
    assert client.post(url, headers=auth(demo(APC)), json={"motif_code": "inconnu"}).status_code == 422
    res = client.post(url, headers=auth(demo(APC)), json={"motif_code": "moyens_envoyes"})
    assert res.status_code == 200, res.text
    assert res.json()["ouverte"] is False and res.json()["traitement_motif_code"] == "moyens_envoyes"
    assert client.post(url, headers=auth(demo(APC)), json={"motif_code": "moyens_envoyes"}).status_code == 409
    assert len(_notifs(client, demo(PCF_PC), "ANOMALIE_EVACUATION_TRAITEE")) == 1
    assert _journal(db, "EVACUATION_ANOMALIE_TRAITEE")
    assert client.get(f"/api/plans/{pid}/anomalies-evacuation", headers=auth(demo(APC)),
                      params={"ouvertes": True}).json() == []


def test_signalement_reserve_a_la_protection_civile(client, demo):
    _, e = _evacuation_en_cours(client, demo)
    corps = {"nature": "non_faite", "motif_code": "refus_habitants"}
    for compte in ("resp.m2.elkseur", APC, "citoyen.elkseur"):
        res = client.post(f"/api/evacuations/{e['id']}/anomalies", headers=auth(demo(compte)), json=corps)
        assert res.status_code in (403, 404), compte
    # « Autre » sans précision, position incomplète : refusés.
    url = f"/api/evacuations/{e['id']}/anomalies"
    assert client.post(url, headers=auth(demo(PC)), json={**corps, "motif_code": "autre"}).status_code == 422
    assert client.post(url, headers=auth(demo(PC)), json={**corps, "latitude": 36.6}).status_code == 422
    # Évacuation levée : plus de signalement.
    client.post(f"/api/evacuations/{e['id']}/lever", headers=auth(demo(APC)), json={"motif_code": "danger_ecarte"})
    assert client.post(url, headers=auth(demo(PC)), json=corps).status_code == 409


def test_anomalie_reprise_au_rapport_de_levee(client, demo, db):
    from app.modules.plans.models import Plan
    from app.modules.rapports.service import RapportService

    pid, e = _evacuation_en_cours(client, demo)
    client.post(f"/api/evacuations/{e['id']}/anomalies", headers=auth(demo(PC)),
                json={"nature": "non_faite", "motif_code": "acces_impossible"})
    contenu = RapportService(db)._contenu(db.get(Plan, pid))
    anomalies = contenu["anomalies_evacuation"]
    assert len(anomalies) == 1 and anomalies[0]["motif"] == "Accès à la zone impossible"
    assert anomalies[0]["traitee_le"] is None
    from app.modules.rapports.pdf import rapport_pdf

    assert rapport_pdf(contenu).startswith(b"%PDF")


# ---------------------------------------------------------------------- corrections du 11/12 (relecture des textes)


def test_motifs_de_mise_en_alerte_selon_les_art_27_et_34(client, demo):
    """Correction 1 : motifs de l'art. 27 pour la wilaya, de l'art. 34 pour la commune ; PPI et sites sensibles absents."""
    wilaya = client.get("/api/alertes-autorite/options", headers=auth(demo(WALI))).json()["motifs"]
    commune = client.get("/api/alertes-autorite/options", headers=auth(demo(APC))).json()["motifs"]
    assert list(wilaya) == ["menace", "plan_commune_declenche", "plan_wilaya_limitrophe", "bulletin_veille", "autre"]
    assert list(commune) == ["menace", "plan_commune_limitrophe", "bulletin_veille", "autre"]
    # Un motif de l'autre niveau est refusé ; « autre » exige toujours une précision.
    assert _alerter(client, demo(APC), motif_code="plan_wilaya_limitrophe").status_code == 422
    assert _alerter(client, demo(WALI), motif_code="plan_commune_limitrophe").status_code == 422
    assert _alerter(client, demo(WALI), motif_code="autre", precision="").status_code == 422
    assert _alerter(client, demo(WALI), motif_code="bulletin_veille").status_code == 201
    res = _alerter(client, demo(APC), motif_code="plan_commune_limitrophe", precision="Plan d'Amizour déclenché.")
    assert res.status_code == 201 and res.json()["motif_code"] == "plan_commune_limitrophe"


def test_accepter_une_demande_demande_la_zone_d_evacuation(client, demo):
    """Correction 2 : en acceptant une demande pour un type « à évacuer », l'autorité décide aussi l'évacuation."""
    demande = client.post("/api/demandes", headers=auth(demo(APC)), json={"motif": "Crue au-delà de la commune.",
                                                                           "type_code": "C2"}).json()
    wali = demo(WALI)
    options = client.get("/api/plans/evacuation-au-declenchement/options", headers=auth(wali),
                         params={"type_code": "C2"}).json()
    el_kseur = next(c["id"] for c in options["communes"] if c["nom"] == "El Kseur")
    res = client.post(f"/api/demandes/{demande['id']}/traiter", headers=auth(wali),
                      json={"accepter": True, "evacuation": {**EVACUATION, "commune_id": el_kseur}})
    assert res.status_code == 200, res.text
    plan = res.json()["plan"]
    evacuations = client.get(f"/api/plans/{plan['id']}/evacuations", headers=auth(wali)).json()
    assert len(evacuations) == 1 and evacuations[0]["au_declenchement"] is True and evacuations[0]["etat"] == "decidee"


def test_accepter_une_demande_c3_refuse_l_evacuation_au_declenchement(client, demo):
    demande = client.post("/api/demandes", headers=auth(demo(APC)), json={"motif": "Épidémie étendue.",
                                                                           "type_code": "C3"}).json()
    url = f"/api/demandes/{demande['id']}/traiter"
    assert client.post(url, headers=auth(demo(WALI)), json={"accepter": True, "evacuation": EVACUATION}).status_code == 422
    # Rien n'a été accepté : la demande reste en attente et s'accepte sans évacuation.
    res = client.post(url, headers=auth(demo(WALI)), json={"accepter": True})
    assert res.status_code == 200 and res.json()["plan"] is not None


@pytest.mark.parametrize("type_code", ["C7", "C8", "C10"])
def test_evacuation_a_la_main_toujours_possible_sans_evacuation_d_office(client, demo, type_code):
    """Correction 3 : C3, C7, C8, C10 (C3 : voir test_pas_d_evacuation_d_office_pour_c3) : rien n'est demandé au
    déclenchement, mais l'autorité décide une évacuation à la main ensuite."""
    apc = demo(APC)
    res = _declencher(client, apc, type_code=type_code)
    assert res.status_code == 201, res.text
    pid = res.json()["id"]
    assert client.get(f"/api/plans/{pid}/evacuations/options", headers=auth(apc)).json()["role"] == "decider"
    res = client.post(f"/api/plans/{pid}/evacuations", headers=auth(apc), json=EVACUATION)
    assert res.status_code == 201, res.text
    assert res.json()["etat"] == "decidee" and res.json()["au_declenchement"] is False


def test_alerte_d_une_commune_le_wali_est_informe(client, demo, db):
    """Correction 4 (choix de l'application) : le wali est informé de la mise en alerte d'une commune et de sa levée."""
    alerte = _alerter(client, demo(APC)).json()
    notes = _notifs(client, demo(WALI), "MISE_EN_ALERTE")
    assert len(notes) == 1 and notes[0]["objet_type"] == "alerte" and "El Kseur" in notes[0]["message"]
    assert _journal(db, "ALERTE_AUTORITE")[-1].details["autorites_liees_prevenues"] >= 1
    client.post(f"/api/alertes-autorite/{alerte['id']}/lever", headers=auth(demo(APC)), json={"motif_code": "menace_ecartee"})
    assert len(_notifs(client, demo(WALI), "ALERTE_LEVEE")) == 1
    # Les autres P/APC de la wilaya ne sont pas prévenus d'une alerte communale.
    assert _notifs(client, demo("apc.bejaia"), "MISE_EN_ALERTE") == []


def test_alerte_d_une_wilaya_les_p_apc_sont_prevenus(client, demo):
    """Correction 5 (choix de l'application) : les P/APC des communes de la wilaya sont prévenus, à la levée aussi."""
    alerte = _alerter(client, demo(WALI)).json()
    for apc in (APC, "apc.bejaia"):
        notes = _notifs(client, demo(apc), "MISE_EN_ALERTE")
        assert len(notes) == 1 and "votre commune est concernée" in notes[0]["message"]
    client.post(f"/api/alertes-autorite/{alerte['id']}/lever", headers=auth(demo(WALI)), json={"motif_code": "retour_normale"})
    assert len(_notifs(client, demo(APC), "ALERTE_LEVEE")) == 1
