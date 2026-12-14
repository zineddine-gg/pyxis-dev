"""Suite 3 : le wali prend en charge les plans communaux rattachés à son plan de wilaya.

Quand le wali déclenche le plan de wilaya d'un type, les plans communaux actifs du même type lui sont rattachés
(`plan_englobant_id`). Le wali (ou son représentant) décide alors sur ces plans : évacuation, anomalies d'évacuation,
gravité, phase, réquisitions, et il lit tout. Le président de l'APC garde ses droits sur son plan et il est prévenu de
chaque décision du wali (DECISION_AUTORITE_ENGLOBANTE). Chaque décision est journalisée avec le plan au titre duquel
elle est prise. La levée du plan communal reste au président de l'APC (décision de l'utilisateur du 14/12). Un plan communal d'un
autre type n'est pas rattaché : le wali le lit sans décider."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.core import database
from app.modules.journal.models import Journal
from tests.conftest import auth, evac_decl
from tests.test_requisitions_moyens import _enregistrer

APC, WALI, PC, PCF_PC, SG_W = "apc.elkseur", "wali", "resp.m1.elkseur", "pcf.elkseur", "sg.wilaya"
EVACUATION = {"latitude": 36.684, "longitude": 4.852, "rayon_m": 400, "motif_code": "montee_eaux", "precision": "",
              "consignes": ["point_regroupement"]}
GRAVITE = {"gravite": "critique", "motif_code": "victimes", "precision": "Douze blessés."}


def _declencher(client, token, type_code, motif="Crue de l'oued Soummam."):
    res = client.post("/api/plans", headers=auth(token),
                      json={**evac_decl(type_code), "type_code": type_code, "motif": motif})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _notifs(client, token, evenement):
    return [n for n in client.get("/api/notifications", headers=auth(token)).json() if n["evenement"] == evenement]


def _derniere(pid, action) -> Journal:
    with database.new_session() as s:
        return s.scalars(select(Journal).where(
            Journal.objet_type == "plan", Journal.objet_id == pid, Journal.action == action,
        ).order_by(Journal.id.desc())).first()


def _id(client, token) -> int:
    return client.get("/api/auth/me", headers=auth(token)).json()["id"]


def _verifier_decision(client, demo, cid, wid, action, acteur_id, au_nom_de_id=None):
    """Ligne de journal de la décision : auteur, plan de wilaya au titre duquel elle est prise, « au nom de »."""
    ligne = _derniere(cid, action)
    assert ligne is not None, action
    assert ligne.acteur_id == acteur_id
    assert ligne.details.get("autorite_englobante") is True and ligne.details.get("plan_englobant") == wid
    assert ligne.details.get("au_nom_de_id") == au_nom_de_id


def _crise_rattachee(client, demo):
    """Plan communal C2 (inondation) d'El Kseur, puis plan de wilaya C2 de Béjaïa : le plan communal est rattaché."""
    cid = _declencher(client, demo(APC), "C2")
    wid = _declencher(client, demo(WALI), "C2", motif="Crue généralisée dans la vallée de la Soummam.")
    plan = client.get(f"/api/plans/{cid}", headers=auth(demo(WALI))).json()
    assert plan["plan_englobant"]["id"] == wid
    return cid, wid


def test_le_wali_decide_sur_le_plan_communal_rattache(client, demo):
    cid, wid = _crise_rattachee(client, demo)
    wali, apc, pc = auth(demo(WALI)), auth(demo(APC)), auth(demo(PC))
    id_wali = _id(client, demo(WALI))

    # Le wali décide, le président de l'APC aussi ; seul ce dernier lève son plan.
    vu_wali = client.get(f"/api/plans/{cid}", headers=wali).json()
    assert (vu_wali["peut_gerer"], vu_wali["peut_lever"], vu_wali["par_autorite_englobante"]) == (True, False, True)
    vu_apc = client.get(f"/api/plans/{cid}", headers=apc).json()
    assert (vu_apc["peut_gerer"], vu_apc["peut_lever"], vu_apc["par_autorite_englobante"]) == (True, True, False)

    # Gravité.
    res = client.post(f"/api/plans/{cid}/gravite", headers=wali, json=GRAVITE)
    assert res.status_code == 200, res.text
    assert res.json()["gravite"] == "critique"
    _verifier_decision(client, demo, cid, wid, "PLAN_GRAVITE", id_wali)
    notes = [n for n in _notifs(client, demo(APC), "DECISION_AUTORITE_ENGLOBANTE") if n["objet_id"] == cid]
    assert len(notes) == 1 and "gravité critique" in notes[0]["message"] and "plan rattaché" in notes[0]["message"]

    # Évacuation décidée pendant le plan, puis anomalie signalée par la Protection civile et traitée par le wali.
    assert client.get(f"/api/plans/{cid}/evacuations/options", headers=wali).status_code == 200
    res = client.post(f"/api/plans/{cid}/evacuations", headers=wali, json=EVACUATION)
    assert res.status_code == 201, res.text
    evacuation = res.json()
    _verifier_decision(client, demo, cid, wid, "EVACUATION_DECIDEE", id_wali)
    assert any(n["objet_id"] == evacuation["id"] for n in _notifs(client, demo(APC), "DECISION_AUTORITE_ENGLOBANTE"))
    res = client.post(f"/api/evacuations/{evacuation['id']}/anomalies", headers=pc,
                      json={"nature": "non_faite", "motif_code": "moyens_insuffisants", "precision": "Pas de bus."})
    assert res.status_code == 201, res.text
    anomalie = res.json()
    ouvertes = client.get(f"/api/plans/{cid}/anomalies-evacuation", headers=wali, params={"ouvertes": True}).json()
    assert [a["id"] for a in ouvertes] == [anomalie["id"]] and ouvertes[0]["peut_traiter"] is True
    res = client.post(f"/api/evacuations/anomalies/{anomalie['id']}/traiter", headers=wali,
                      json={"motif_code": "moyens_envoyes"})
    assert res.status_code == 200, res.text
    _verifier_decision(client, demo, cid, wid, "EVACUATION_ANOMALIE_TRAITEE", id_wali)
    res = client.post(f"/api/evacuations/{evacuation['id']}/lever", headers=wali, json={"motif_code": "danger_ecarte"})
    assert res.status_code == 200, res.text
    _verifier_decision(client, demo, cid, wid, "EVACUATION_LEVEE", id_wali)

    # Réquisitions : enregistrer et restituer.
    registre = client.get(f"/api/plans/{cid}/requisitions", headers=wali).json()
    assert registre["peut_gerer"] is True
    res = _enregistrer(client, demo(WALI), cid)
    assert res.status_code == 201, res.text
    _verifier_decision(client, demo, cid, wid, "REQUISITION_ENREGISTREE", id_wali)
    res = client.post(f"/api/requisitions/{res.json()['id']}/restituer", headers=wali, json={"etat_retour": "bon_etat"})
    assert res.status_code == 200, res.text
    _verifier_decision(client, demo, cid, wid, "REQUISITION_RESTITUEE", id_wali)

    # Phase : le wali passe le plan communal en relèvement.
    res = client.post(f"/api/plans/{cid}/phase", headers=wali, json={"phase": "rehabilitation"})
    assert res.status_code == 200, res.text
    assert res.json()["phase"] == "rehabilitation"
    _verifier_decision(client, demo, cid, wid, "PLAN_PHASE", id_wali)

    # Le président de l'APC a appris chaque décision ; le wali, qui agit lui-même, ne reçoit rien de tel.
    assert len([n for n in _notifs(client, demo(APC), "DECISION_AUTORITE_ENGLOBANTE")]) == 7
    assert _notifs(client, demo(WALI), "DECISION_AUTORITE_ENGLOBANTE") == []

    # Lecture de tout : main courante, bilan, évacuations, registre.
    for url in (f"/api/plans/{cid}/main-courante", f"/api/plans/{cid}/bilan", f"/api/plans/{cid}/evacuations",
                f"/api/plans/{cid}/requisitions"):
        assert client.get(url, headers=wali).status_code == 200, url

    # La levée reste au président de l'APC.
    res = client.post(f"/api/plans/{cid}/lever", headers=wali, json={"motif": "Décrue constatée."})
    assert res.status_code == 403

    # Le président de l'APC garde ses droits ; ses propres décisions ne portent pas la marque du wali.
    res = client.post(f"/api/plans/{cid}/gravite", headers=apc,
                      json={"gravite": "normale", "motif_code": "stabilisation", "precision": ""})
    assert res.status_code == 200, res.text
    ligne = _derniere(cid, "PLAN_GRAVITE")
    assert ligne.acteur_id == _id(client, demo(APC)) and "autorite_englobante" not in ligne.details
    assert len(_notifs(client, demo(APC), "DECISION_AUTORITE_ENGLOBANTE")) == 7


def test_plan_communal_d_un_autre_type_reste_a_son_autorite(client, demo):
    """Le plan de wilaya « inondation » n'englobe pas le plan communal « feu de forêt » : le wali le lit, sans
    décider (403 partout), et ne peut pas non plus décider sur un plan d'une autre wilaya."""
    feu = _declencher(client, demo(APC), "C4", motif="Feux de forêt sur Djebel Arbalou.")
    cid, wid = _crise_rattachee(client, demo)
    wali = auth(demo(WALI))
    plan = client.get(f"/api/plans/{feu}", headers=wali).json()
    assert plan["plan_englobant"] is None
    assert (plan["peut_gerer"], plan["peut_lever"], plan["par_autorite_englobante"]) == (False, False, False)
    assert [p["id"] for p in client.get(f"/api/plans/{wid}", headers=wali).json()["plans_englobes"]] == [cid]

    assert client.post(f"/api/plans/{feu}/gravite", headers=wali, json=GRAVITE).status_code == 403
    assert client.post(f"/api/plans/{feu}/phase", headers=wali, json={"phase": "rehabilitation"}).status_code == 403
    assert client.post(f"/api/plans/{feu}/evacuations", headers=wali,
                       json={**EVACUATION, "motif_code": "front_feu"}).status_code == 403
    assert _enregistrer(client, demo(WALI), feu).status_code == 403
    assert client.get(f"/api/plans/{feu}/requisitions", headers=wali).json()["peut_gerer"] is False
    # Lecture seule.
    for url in (f"/api/plans/{feu}/main-courante", f"/api/plans/{feu}/bilan", f"/api/plans/{feu}/evacuations"):
        assert client.get(url, headers=wali).status_code == 200, url
    # Le président de l'APC n'a reçu aucune décision du wali sur ce plan.
    assert not [n for n in _notifs(client, demo(APC), "DECISION_AUTORITE_ENGLOBANTE") if n["objet_id"] == feu]

    # Un autre président d'APC n'a aucun droit sur le plan rattaché d'El Kseur.
    autre = auth(demo("apc.bejaia"))
    assert client.post(f"/api/plans/{cid}/gravite", headers=autre, json=GRAVITE).status_code in (403, 404)


def test_plan_de_wilaya_leve_rend_la_main_au_president_de_l_apc(client, demo):
    """Une fois le plan de wilaya levé, le wali ne décide plus sur le plan communal (le rattachement ne vaut que tant
    que le plan de wilaya est actif)."""
    cid, wid = _crise_rattachee(client, demo)
    from app.modules.plans.models import Plan

    with database.new_session() as s:
        s.get(Plan, wid).etat = "leve"
        s.commit()
    wali = auth(demo(WALI))
    assert client.get(f"/api/plans/{cid}", headers=wali).json()["peut_gerer"] is False
    assert client.post(f"/api/plans/{cid}/gravite", headers=wali, json=GRAVITE).status_code == 403
    assert client.get(f"/api/plans/{cid}", headers=auth(demo(APC))).json()["peut_gerer"] is True


def test_le_representant_du_wali_decide_au_nom_du_wali(client, demo):
    """Le représentant désigné par le wali (L2) décide aussi sur le plan communal rattaché : le journal porte « au nom
    du wali », le wali l'apprend (ACTE_REPRESENTANT) et le président de l'APC aussi (DECISION_AUTORITE_ENGLOBANTE)."""
    cid, wid = _crise_rattachee(client, demo)
    wali, sg = auth(demo(WALI)), auth(demo(SG_W))
    fin = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    res = client.post("/api/delegations", headers=wali,
                      json={"delegue_id": _id(client, demo(SG_W)), "fin": fin, "motif": "deplacement"})
    assert res.status_code == 201, res.text

    res = client.post(f"/api/plans/{cid}/gravite", headers=sg, json=GRAVITE)
    assert res.status_code == 200, res.text
    _verifier_decision(client, demo, cid, wid, "PLAN_GRAVITE", _id(client, demo(SG_W)), au_nom_de_id=_id(client, demo(WALI)))
    assert any(n["objet_id"] == cid for n in _notifs(client, demo(WALI), "ACTE_REPRESENTANT"))
    assert any(n["objet_id"] == cid for n in _notifs(client, demo(APC), "DECISION_AUTORITE_ENGLOBANTE"))
    assert client.post(f"/api/plans/{cid}/lever", headers=sg, json={"motif": "Décrue constatée."}).status_code == 403


def test_ecran_textes_en_francais_et_en_arabe():
    """La notification au président de l'APC sonne (EVENEMENTS_BIP) et ses textes existent en français et en arabe,
    comme la ligne de la console qui dit au wali qu'il décide au titre du plan de wilaya."""
    from pathlib import Path

    front = Path(__file__).resolve().parents[2] / "frontend" / "src"
    texte = (front / "application" / "i18n" / "delegations.ts").read_text(encoding="utf-8")
    fr, ar = texte.split("export const DEL_AR")
    for cle in ('"alerte.titre.DECISION_AUTORITE_ENGLOBANTE"', '"plan.englobant.decide"'):
        assert cle in fr and cle in ar, cle
    assert "مخطط" in ar.split('"alerte.titre.DECISION_AUTORITE_ENGLOBANTE"')[1].split("\n")[0]
    assert '"DECISION_AUTORITE_ENGLOBANTE"' in (front / "domain" / "orsec.ts").read_text(encoding="utf-8")
    assert 'case "DECISION_AUTORITE_ENGLOBANTE"' in (front / "application" / "notifications.ts").read_text(encoding="utf-8")
