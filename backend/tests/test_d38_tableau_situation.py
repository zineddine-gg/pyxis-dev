"""D38 : tableau de situation du PCF, ouvert à l'autorité et au PCF des modules mobilisés (D44 le rafraîchit)."""

from tests.conftest import EVAC_DECL, auth

MOBILISES_C4 = {1, 2, 3, 4, 7, 8, 10, 12, 13}  # fiche 02 de la DPC pour les feux de forêts


def _plan(client, demo) -> dict:
    res = client.post(
        "/api/plans",
        headers=auth(demo("apc.elkseur")),
        json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Feux de forêt sur Djebel Arbalou."},
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_tableau_situation_par_module_pour_l_autorite(client, demo):
    """L'autorité voit chaque module mobilisé : agents, interventions, renforts et comptes rendus."""
    plan = _plan(client, demo)
    res = client.get(f"/api/plans/{plan['id']}/tableau-situation", headers=auth(demo("apc.elkseur")))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["plan"]["id"] == plan["id"]
    assert body["phase"] == "urgence" and body["etat"] == "declenche"
    modules = {m["numero"]: m for m in body["modules"]}
    assert MOBILISES_C4 <= set(modules)
    sante = modules[3]
    assert sante["mobilise"] is True
    assert sante["appeles"] >= 1 and sante["confirmes"] == 0
    assert sante["agents"] and sante["agents"][0]["etat"] == "appele"
    assert sante["interventions"] == [] and sante["renforts"] == []
    assert sante["dernier_bilan"] is None


def test_tableau_situation_reserve_au_pcf_du_module_mobilise(client, demo):
    """Le PCF d'un module mobilisé lit son module ; un PCF non mobilisé et le PCO sont refusés."""
    plan = _plan(client, demo)
    url = f"/api/plans/{plan['id']}/tableau-situation"

    pcf = client.get(url, headers=auth(demo("pcf.m3.elkseur")))
    assert pcf.status_code == 200, pcf.text
    modules = pcf.json()["modules"]
    assert [m["numero"] for m in modules] == [3]

    assert client.get(url, headers=auth(demo("pcf.m5.elkseur"))).status_code == 403
    assert client.get(url, headers=auth(demo("resp.m3.elkseur"))).status_code == 403


def test_tableau_situation_d_un_plan_d_une_autre_commune_est_introuvable(client, demo):
    plan = _plan(client, demo)
    url = f"/api/plans/{plan['id']}/tableau-situation"
    assert client.get(url, headers=auth(demo("apc.b"))).status_code == 404
