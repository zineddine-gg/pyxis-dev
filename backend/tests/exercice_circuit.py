"""Lot 1 (18/12) : aide des tests. Un exercice lancé par son pilote n'a pas de plan ; le plan d'exercice vient du vrai
circuit (signalement d'exercice → Protection civile → intervention → hors de contrôle → PCF → autorité)."""

from tests.conftest import auth, evac_decl, territoire_id

CATEGORIES = {"C2": "inondation", "C4": "incendie_foret"}


def plan_par_le_circuit(
    client, demo, exercice_id: int, type_code: str = "C4", commune: str = "El Kseur", sg: str = "sg.elkseur",
    pco: str = "resp.m1.elkseur", pcf: str = "pcf.elkseur", apc: str = "apc.elkseur", agent: str = "agent.m1.elkseur",
) -> tuple[int, int, int]:
    """Renvoie (plan d'exercice, signalement d'exercice, intervention)."""
    commune_id = territoire_id(client, demo(sg), commune)
    res = client.post(f"/api/exercices/{exercice_id}/signalements", headers=auth(demo(sg)), json={
        "categorie": CATEGORIES[type_code], "description": "Situation simulée pour l'exercice programmé.",
        "commune_id": commune_id, "latitude": 36.68, "longitude": 4.85,
    })
    assert res.status_code == 201, res.text
    sid = res.json()["id"]
    pc = auth(demo(pco))
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=pc, json={"gravite": 3}).status_code == 200
    agent_id = client.get("/api/auth/me", headers=auth(demo(agent))).json()["id"]
    res = client.post("/api/interventions", headers=pc, json={"signalement_id": sid, "agents": [agent_id]})
    assert res.status_code == 201, res.text
    iid = res.json()["id"]
    res = client.post(f"/api/interventions/{iid}/hors-controle", headers=pc,
                      json={"motif": "La situation simulée dépasse nos moyens (exercice)."})
    assert res.status_code == 200, res.text
    demande = res.json().get("demande")
    if demande is None:
        res = client.post(f"/api/interventions/{iid}/demande-plan", headers=auth(demo(pcf)),
                          json={"motif": "Le PCO est dépassé : plan communal demandé (exercice)."})
        assert res.status_code == 200, res.text
        demande = res.json()["demande"]
    res = client.post(f"/api/demandes/{demande['id']}/traiter", headers=auth(demo(apc)),
                      json={"accepter": True, **evac_decl(type_code)})
    assert res.status_code == 200, res.text
    return res.json()["plan"]["id"], sid, iid
