"""Test du 15/12 : un plan communal déjà déclenché ne se redemande pas ; le PCF demande l'escalade à la wilaya au
président de l'APC, qui saisit le wali."""

from tests.conftest import auth, evac_decl
from tests.test_gravite_plusieurs_plans import _intervention_el_kseur, _notifs

MOTIF = {"motif": "Le feu touche plusieurs communes, nos moyens sont dépassés."}


def _declencher(client, token, type_code="C2", exercice=False):
    res = client.post("/api/plans", headers=auth(token), json={
        "type_code": type_code, "motif": "Situation grave sur le territoire.", "exercice": exercice, **evac_decl(type_code)})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _detail(client, token, iid):
    res = client.get(f"/api/interventions/{iid}", headers=auth(token))
    assert res.status_code == 200, res.text
    return res.json()




def test_escalade_par_le_president_de_l_apc(client, demo):
    _, iid = _intervention_el_kseur(client, demo)
    pcf, apc, wali = demo("pcf.elkseur"), demo("apc.elkseur"), demo("wali")
    # Pas de plan : on demande le plan communal, pas l'escalade.
    assert _detail(client, pcf, iid)["plan_couvrant"] is None
    assert client.post(f"/api/interventions/{iid}/escalade", headers=auth(pcf), json=MOTIF).status_code == 409
    # Plan communal déclenché : l'inverse.
    pid = _declencher(client, apc)
    couvrant = _detail(client, pcf, iid)["plan_couvrant"]
    assert (couvrant["id"], couvrant["niveau"], couvrant["territoire"]["nom"]) == (pid, "commune", "El Kseur")
    assert client.post(f"/api/interventions/{iid}/demande-plan", headers=auth(pcf), json=MOTIF).status_code == 409
    # Seul le PCF du territoire ; motif obligatoire.
    for qui in ("resp.m1.elkseur", "apc.elkseur", "pcf.m2.elkseur", "pcf.bejaia"):
        assert client.post(f"/api/interventions/{iid}/escalade", headers=auth(demo(qui)), json=MOTIF).status_code in (403, 404), qui
    assert client.post(f"/api/interventions/{iid}/escalade", headers=auth(pcf), json={"motif": " "}).status_code in (400, 422)
    res = client.post(f"/api/interventions/{iid}/escalade", headers=auth(pcf), json=MOTIF)
    assert res.status_code == 200, res.text
    assert res.json()["escalade_le"] and res.json()["etat"] == "hors_controle"
    # Le président de l'APC est prévenu (en arabe aussi), le wali pas encore.
    recu = _notifs(client, apc, "PROPOSITION_ESCALADE")
    assert len(recu) == 1 and recu[0]["objet_type"] == "plan" and recu[0]["objet_id"] == pid
    assert recu[0]["message_ar"] and "escalade" not in recu[0]["message_ar"]
    assert _notifs(client, wali, "PROPOSITION_ESCALADE") == [] and _notifs(client, wali, "DEMANDE_DECLENCHEMENT") == []
    # Pas deux fois de suite.
    assert client.post(f"/api/interventions/{iid}/escalade", headers=auth(pcf), json=MOTIF).status_code == 409
    libelles = [e["libelle"] for e in client.get(f"/api/plans/{pid}/main-courante", headers=auth(apc)).json()["entrees"]]
    assert any("escalade au plan de wilaya" in x for x in libelles), libelles
    # Le président de l'APC saisit le wali ; une fois le plan de wilaya déclenché, plus d'escalade à demander.
    assert client.post("/api/demandes", headers=auth(apc), json={**MOTIF, "type_code": "C2"}).status_code == 201
    _declencher(client, wali)
    assert _detail(client, pcf, iid)["plan_couvrant"]["niveau"] == "wilaya"
    assert client.post(f"/api/interventions/{iid}/escalade", headers=auth(pcf), json=MOTIF).status_code == 409


def test_un_exercice_ou_un_autre_type_ne_remplace_pas_le_plan(client, demo):
    _, iid = _intervention_el_kseur(client, demo)
    pcf, apc = demo("pcf.elkseur"), demo("apc.elkseur")
    _declencher(client, apc, "C2", exercice=True)
    _declencher(client, apc, "C4")
    assert _detail(client, pcf, iid)["plan_couvrant"] is None
    assert client.post(f"/api/interventions/{iid}/escalade", headers=auth(pcf), json=MOTIF).status_code == 409
    assert client.post(f"/api/interventions/{iid}/demande-plan", headers=auth(pcf), json=MOTIF).status_code == 200


def test_hors_de_controle_dit_au_pcf_quoi_faire(client, demo):
    _, iid = _intervention_el_kseur(client, demo)
    _declencher(client, demo("apc.elkseur"))
    res = client.post(f"/api/interventions/{iid}/hors-controle", headers=auth(demo("resp.m1.elkseur")), json=MOTIF)
    assert res.status_code == 200, res.text
    message = _notifs(client, demo("pcf.elkseur"), "HORS_CONTROLE")[0]
    assert "demandez l'escalade au plan de wilaya" in message["message"] and message["message_ar"]
