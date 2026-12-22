"""Plan d'intervention inondation de la DPC de Béjaïa : référentiel, information publique, suivi des démarches
(fiche 03-01) par les PCF et les PCO des modules engagés, droits et journal."""

from sqlalchemy import select

from app.modules.journal.models import Journal
from tests.conftest import EVAC_DECL, auth
from tests.levee import remettre_comptes_rendus

URL = "/api/inondation"


def test_the_dpc_plan_is_served_to_accounts_and_shelters_to_the_public(client, demo):
    js = client.get(f"{URL}/referentiel", headers=auth(demo("agent.m1.elkseur"))).json()
    assert [m["numero"] for m in js["modules"]] == [1, 2, 3, 5, 6, 7, 8, 9, 12]  # modules décrits par le plan de la DPC
    assert [p["code"] for p in js["phases"]] == ["alerte_1", "alerte_2", "pcf", "pco"]
    assert sum(len(p["actions"]) for p in js["phases"]) == 16
    assert js["declencheurs"][1] == "Lâchers des barrages"
    assert any(s["commune"] == "El Kseur" and "Stade communal" in s["sites"] for s in js["sites"])
    assert js["bilan_feux"]["annees"][0] == {"annee": 2024, "periode": "juin à octobre 2024", "feux": 466,
                                             "hectares": 504.077, "importants": 58}
    assert sum(m["feux"] for m in js["bilan_feux"]["mois_2024"]) == 466
    assert client.get(f"{URL}/referentiel").status_code == 401
    public = client.get(f"{URL}/public").json()
    assert any(u["nom"] == "UPC El Kseur" and u["nature"] == "protection_civile" for u in public["secours"])
    assert any(u["nom"] == "EPSP El Kseur" and u["nature"] == "sante" for u in public["secours"])
    assert ("El Kseur", "RN26 — sens unique") in {(v["commune"], v["voie"]) for v in public["voies"]}
    # Tout est dans la wilaya de Béjaïa : zones de la DPC, actions de sensibilisation 2024.
    assert len(public["zones"]) >= 80 and {z["type_code"] for z in public["zones"]} == {"C2", "C4"}
    assert any(z["commune"] == "El Kseur" and z["rayon_m"] for z in public["zones"])
    assert public["sensibilisation"][0] == {"date": "2024-05-06", "commune": "Beni Djellil", "lieu": "Beni Djellil centre",
                                            "partenaires": ""}
    communes = {c["nom"] for c in client.get("/api/territoires", params={"type": "commune"}).json()}
    lieux = {s["commune"] for s in public["sites"]} | {s["commune"] for s in public["secours"]} \
        | {z["commune"] for z in public["zones"]} | {s["commune"] for s in public["sensibilisation"]}
    assert lieux <= communes, lieux - communes


def test_pcf_and_pco_tick_the_steps_of_their_module_during_a_flood_plan(client, demo, db):
    apc, pcf, pco = demo("apc.elkseur"), demo("pcf.elkseur"), demo("resp.m1.elkseur")
    assert client.get(f"{URL}/plans", headers=auth(pcf)).json() == []
    plan = client.post("/api/plans", headers=auth(apc), json={"evacuation": EVAC_DECL, "type_code": "C2", "motif": "Crue de la Soummam."}).json()
    assert [p["id"] for p in client.get(f"{URL}/plans", headers=auth(pcf)).json()] == [plan["id"]]

    def cocher(token, module=1, code="a1_alerte", fait=True, plan_id=plan["id"]):
        return client.post(f"{URL}/plans/{plan_id}/actions", headers=auth(token), json={"module": module, "code": code, "fait": fait})

    suivi = client.get(f"{URL}/plans/{plan['id']}", headers=auth(pcf)).json()
    mien = suivi["modules"][0]
    assert mien["numero"] == 1 and mien["est_mon_module"] and mien["mobilise"] and mien["total"] == 16 and mien["faites"] == 0
    phases = {p["code"]: p for p in mien["phases"]}
    assert phases["alerte_1"]["peut_cocher"] and phases["pcf"]["peut_cocher"] and not phases["pco"]["peut_cocher"]
    autre = next(m for m in suivi["modules"] if m["numero"] == 8)
    assert not any(p["peut_cocher"] for p in autre["phases"])  # pas mon module
    # Le PCF coche l'alerte n° 1 ; le PCO coche au PCO ; chacun reste dans son rôle.
    res = cocher(pcf)
    assert res.status_code == 200, res.text
    action = next(a for a in res.json()["modules"][0]["phases"][0]["actions"] if a["code"] == "a1_alerte")
    # Le PCF de démonstration porte le vrai titre de l'autorité du module 1.
    assert action["fait"] and action["fait_par"].startswith("Directeur de la Protection civile") and action["fait_le"]
    assert cocher(pcf, code="pco_cos").status_code == 403
    assert cocher(pco, code="a1_consigne").status_code == 403
    assert cocher(pco, code="pco_cos").status_code == 200
    assert cocher(pcf).status_code == 200  # déjà faite : sans effet
    assert client.get(f"{URL}/plans/{plan['id']}", headers=auth(pco)).json()["modules"][0]["faites"] == 2
    # Autre module, module non engagé par la fiche 02, agent, maire, PCF d'une autre commune, code inconnu.
    assert cocher(demo("pcf.m6.elkseur")).status_code == 403
    assert cocher(demo("pcf.m10.elkseur"), module=10).status_code == 422
    assert cocher(demo("agent.m1.elkseur")).status_code == 403
    assert cocher(apc).status_code == 403
    assert cocher(demo("pcf.bejaia")).status_code == 404
    assert cocher(pcf, code="inconnue").status_code == 422
    # Décocher, journal.
    res = cocher(pcf, fait=False)
    assert not next(a for a in res.json()["modules"][0]["phases"][0]["actions"] if a["code"] == "a1_alerte")["fait"]
    actions = [j.action for j in db.scalars(select(Journal).where(Journal.action.like("INONDATION_%")))]
    assert actions.count("INONDATION_ACTION_FAITE") == 2 and actions.count("INONDATION_ACTION_ANNULEE") == 1
    # Un plan « feux de forêts » n'a pas de démarches inondation ; un plan levé ne se modifie plus.
    feu = client.post("/api/plans", headers=auth(demo("apc.bejaia")), json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Feu sur Gouraya."}).json()
    assert client.get(f"{URL}/plans/{feu['id']}", headers=auth(demo("pcf.bejaia"))).status_code == 422
    assert client.post(f"/api/plans/{plan['id']}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 200
    remettre_comptes_rendus(plan["id"])
    assert client.post(f"/api/plans/{plan['id']}/lever", headers=auth(apc), json={"motif": "Décrue constatée."}).status_code == 200
    assert cocher(pco, code="pco_base").status_code == 422
    assert client.get(f"{URL}/plans/{plan['id']}", headers=auth(pcf)).json()["actif"] is False
    assert client.get(f"{URL}/plans", headers=auth(pcf)).json() == []
