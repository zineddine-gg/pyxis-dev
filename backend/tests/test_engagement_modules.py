"""L1 (11/12) : modules mobilisés « en attente » puis « engagés » par leur PCF ; le module supplémentaire (D42) est retiré.

Plan de feux de forêt (C4) à El Kseur : modules prévus en urgence 1, 2, 3, 4, 7, 8, 10, 12, 13. La Protection civile
(module 1) est engagée dès le déclenchement ; les autres se préparent jusqu'à ce que leur PCF dise « go » (ou qu'ils
acceptent un renfort validé). Un module en attente n'envoie pas d'agents sur le terrain (contrôle serveur)."""

from sqlalchemy import select

from app.core import database
from app.modules.journal.models import Journal
from app.modules.organismes.models import Module
from tests.conftest import auth, territoire_id, evac_decl
from tests.levee import remettre_comptes_rendus
from tests.renfort_validation import envoyer_renfort, renforts_a_decider, valider_renforts

FEU = [1, 2, 3, 4, 7, 8, 10, 12, 13]
BERCHICHE = "Cité des Martyrs (Berchiche)"


def _plan(client, demo, type_code="C4", exercice=False) -> dict:
    res = client.post("/api/plans", headers=auth(demo("apc.elkseur")),
                      json={**evac_decl(type_code), "type_code": type_code, "motif": "Feux de forêt sur Djebel Arbalou.", "exercice": exercice})
    assert res.status_code == 201, res.text
    return res.json()


def _module(plan: dict, numero: int) -> dict:
    return next(m for m in plan["modules"] if m["numero"] == numero)


def _lire(client, token, pid) -> dict:
    res = client.get(f"/api/plans/{pid}", headers=auth(token))
    assert res.status_code == 200, res.text
    return res.json()


def _engager(client, token, pid, numero, code="besoin_pc", precision=""):
    return client.post(f"/api/plans/{pid}/modules/{numero}/engager", headers=auth(token),
                       json={"motif_code": code, "precision": precision})


def _attente(client, token, pid, numero, code="plus_de_besoin", precision=""):
    return client.post(f"/api/plans/{pid}/modules/{numero}/attente", headers=auth(token),
                       json={"motif_code": code, "precision": precision})


def _notifs(client, token, evenement) -> list[dict]:
    return [n for n in client.get("/api/notifications", headers=auth(token)).json() if n["evenement"] == evenement]


def _journal(action) -> list[Journal]:
    with database.new_session() as db:
        return list(db.scalars(select(Journal).where(Journal.action == action).order_by(Journal.id)))


def _id(client, token) -> int:
    return client.get("/api/auth/me", headers=auth(token)).json()["id"]


# ------------------------------------------------------------------ déclenchement


def test_au_declenchement_la_protection_civile_est_engagee_les_autres_en_attente(client, demo):
    plan = _plan(client, demo)
    assert [m["numero"] for m in plan["modules"]] == FEU
    assert _module(plan, 1)["etat"] == "engage" and _module(plan, 1)["engage_le"]
    assert _module(plan, 1)["etat_motif_code"] == "premier_sur_le_terrain"
    assert all(_module(plan, n)["etat"] == "attente" and _module(plan, n)["engage_le"] is None for n in FEU[1:])
    # Messages : la Protection civile part, les autres se préparent ; leurs agents sont appelés quand même.
    assert "engagé sur le terrain" in _notifs(client, demo("resp.m1.elkseur"), "PLAN_DECLENCHE")[0]["message"]
    attente = _notifs(client, demo("resp.m2.elkseur"), "PLAN_DECLENCHE")[0]["message"]
    assert "en attente" in attente and "Engager mon module" in attente
    assert _notifs(client, demo("agent.m2.elkseur"), "APPEL")
    # Le PCF du module voit qu'il peut l'engager ; l'autorité, non.
    assert _module(_lire(client, demo("pcf.m2.elkseur"), plan["id"]), 2)["pilotable"] is True
    assert not any(m["pilotable"] for m in _lire(client, demo("apc.elkseur"), plan["id"])["modules"])
    assert not _module(_lire(client, demo("pcf.elkseur"), plan["id"]), 1)["pilotable"]  # la PC reste engagée
    # Plus de module supplémentaire (D42 retiré).
    res = client.post(f"/api/plans/{plan['id']}/modules", headers=auth(demo("apc.elkseur")),
                      json={"module_numero": 5, "motif_code": "ampleur"})
    assert res.status_code in (404, 405)


# ------------------------------------------------------------------ le PCF engage, puis remet en attente


def test_le_pcf_engage_son_module_avec_un_motif_predefini(client, demo):
    pid = _plan(client, demo)["id"]
    pcf = demo("pcf.m2.elkseur")
    assert _engager(client, pcf, pid, 2, code="inconnu").status_code == 422
    assert _engager(client, pcf, pid, 2, precision="x" * 501).status_code == 422
    res = _engager(client, pcf, pid, 2, precision="  Fermer la RN26 au col.  ")
    assert res.status_code == 200, res.text
    m2 = _module(res.json(), 2)
    assert m2["etat"] == "engage" and m2["engage_le"] and m2["etat_motif_code"] == "besoin_pc"
    assert m2["etat_motif"] == "Besoin exprimé par la Protection civile : Fermer la RN26 au col."
    # Prévenus : l'autorité, le PCO du module, le PCO de la Protection civile.
    for compte in ("apc.elkseur", "resp.m2.elkseur", "resp.m1.elkseur"):
        notes = _notifs(client, demo(compte), "MODULE_ENGAGE")
        assert len(notes) == 1 and "module 2" in notes[0]["message"], compte
    assert _notifs(client, pcf, "MODULE_ENGAGE") == []
    (ligne,) = _journal("MODULE_ENGAGE")
    assert ligne.details["module"] == 2 and ligne.details["motif_code"] == "besoin_pc"
    assert ligne.details["fonction"] == "PCF du module 2 — El Kseur"
    assert _engager(client, pcf, pid, 2).status_code == 409  # déjà engagé
    # Remis en attente (aucun agent sur le terrain) ; « autre » exige une précision.
    assert _attente(client, pcf, pid, 2, code="autre").status_code == 400
    res = _attente(client, pcf, pid, 2)
    assert res.status_code == 200, res.text
    m2 = _module(res.json(), 2)
    assert m2["etat"] == "attente" and m2["engage_le"] and m2["etat_motif_code"] == "plus_de_besoin"
    assert len(_notifs(client, demo("apc.elkseur"), "MODULE_EN_ATTENTE")) == 1
    assert _attente(client, pcf, pid, 2).status_code == 409  # déjà en attente
    # Main courante : motif de la liste, jamais la précision dictée.
    lignes = client.get(f"/api/plans/{pid}/main-courante", headers=auth(demo("apc.elkseur")),
                        params={"limit": 200}).json()["entrees"]
    titres = [e["titre"] for e in lignes]
    assert "Module engagé sur le terrain" in titres and "Module remis en attente" in titres
    assert "RN26" not in str(lignes)


def test_seul_le_pcf_du_module_sur_le_territoire_du_plan_decide(client, demo):
    pid = _plan(client, demo)["id"]
    # Le PCO du module, le PCF d'un autre module, le PCF de la wilaya (la commune a le sien), le PCF d'une autre
    # commune, le président de l'APC, le wali : refusés.
    for compte in ("resp.m2.elkseur", "pcf.m3.elkseur", "directeur.m2", "pcf.m2.bejaia", "apc.elkseur", "wali"):
        assert _engager(client, demo(compte), pid, 2).status_code == 403, compte
    # Module non prévu pour le type : jamais mobilisé, donc jamais engagé.
    assert _engager(client, demo("pcf.m5.elkseur"), pid, 5).status_code == 409
    assert _engager(client, demo("pcf.m2.elkseur"), pid, 99).status_code == 404
    # La Protection civile reste engagée.
    assert _attente(client, demo("pcf.elkseur"), pid, 1).status_code == 409
    # Plan levé : plus de changement.
    remettre_comptes_rendus(pid)
    apc = demo("apc.elkseur")
    assert client.post(f"/api/plans/{pid}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 200
    remettre_comptes_rendus(pid)
    assert client.post(f"/api/plans/{pid}/lever", headers=auth(apc), json={"motif": "Feu éteint."}).status_code == 200
    assert _engager(client, demo("pcf.m4.elkseur"), pid, 4).status_code == 409


def test_sans_pcf_dans_la_commune_le_pcf_de_la_wilaya_decide(client, demo):
    from app.modules.auth.models import User

    with database.new_session() as db:
        db.scalar(select(User).where(User.email == "pcf.m3.elkseur@cadm.dz")).actif = False
        db.commit()
    pid = _plan(client, demo)["id"]
    assert _module(_lire(client, demo("directeur.m3"), pid), 3)["pilotable"] is True
    assert _engager(client, demo("directeur.m3"), pid, 3, code="necessite_evidente").status_code == 200


# ------------------------------------------------------------------ contrôle avant d'envoyer des agents


def _zone_surveillee(client, demo) -> int:
    zones = client.get("/api/zones-risque", headers=auth(demo("wali"))).json()
    zid = next(z["id"] for z in zones if z["libelle"] == BERCHICHE and z["territoire"] == "El Kseur")
    actuel = client.get(f"/api/zones-risque/{zid}/surveillance", headers=auth(demo("resp.m1.elkseur"))).json()["etat"]
    res = client.post(f"/api/zones-risque/{zid}/surveillance", headers=auth(demo("resp.m1.elkseur")),
                      json={"etat": "surveillee", "motif_code": "vigilance_meteo", "precision": "", "etat_actuel": actuel})
    assert res.status_code == 200, res.text
    return zid


def test_un_module_en_attente_n_envoie_pas_d_agents_sur_une_zone(client, demo):
    zid = _zone_surveillee(client, demo)
    pid = _plan(client, demo)["id"]
    agent = _id(client, demo("agent.m2.elkseur"))

    def envoyer():
        return client.post(f"/api/zones-risque/{zid}/missions", headers=auth(demo("resp.m2.elkseur")),
                           json={"code": "surveiller", "agents": [agent], "consigne": "Passez près de l'oued."})

    res = envoyer()
    assert res.status_code == 409 and "en attente" in res.json()["detail"]
    # La Protection civile, engagée, envoie ses agents.
    res = client.post(f"/api/zones-risque/{zid}/missions", headers=auth(demo("resp.m1.elkseur")),
                      json={"code": "surveiller", "agents": [_id(client, demo("agent2.m1.elkseur"))], "consigne": "Passez près de l'oued."})
    assert res.status_code in (200, 201), res.text
    assert _engager(client, demo("pcf.m2.elkseur"), pid, 2).status_code == 200
    res = envoyer()
    assert res.status_code in (200, 201), res.text
    # Agent sur le terrain : le PCF ne remet pas son module en attente.
    res = _attente(client, demo("pcf.m2.elkseur"), pid, 2)
    assert res.status_code == 409 and "terrain" in res.json()["detail"]


def test_un_exercice_ne_bloque_pas_une_vraie_mission(client, demo):
    zid = _zone_surveillee(client, demo)
    _plan(client, demo, exercice=True)
    res = client.post(f"/api/zones-risque/{zid}/missions", headers=auth(demo("resp.m2.elkseur")),
                      json={"code": "surveiller", "agents": [_id(client, demo("agent.m2.elkseur"))], "consigne": "Passez près de l'oued."})
    assert res.status_code in (200, 201), res.text


def _type_zone(client, demo, zid) -> str:
    zones = client.get("/api/zones-risque", headers=auth(demo("wali"))).json()
    return next(z["type_code"] for z in zones if z["id"] == zid)


def test_engage_sur_un_autre_plan_ne_suffit_pas(client, demo):
    """Relecture L1 : deux plans de types différents. Le module 2, engagé sur le plan d'un autre type que la zone, reste
    en attente sur le plan du type de la zone : il n'y envoie pas d'agents tant que son PCF ne l'y a pas engagé."""
    zid = _zone_surveillee(client, demo)
    type_zone = _type_zone(client, demo, zid)
    du_type = _plan(client, demo, type_zone)
    autre = _plan(client, demo, "C4" if type_zone != "C4" else "C2")
    assert _module(du_type, 2)["etat"] == "attente" and _module(autre, 2)["etat"] == "attente"
    pcf = demo("pcf.m2.elkseur")
    assert _engager(client, pcf, autre["id"], 2).status_code == 200
    agent = _id(client, demo("agent.m2.elkseur"))

    def envoyer():
        return client.post(f"/api/zones-risque/{zid}/missions", headers=auth(demo("resp.m2.elkseur")),
                           json={"code": "surveiller", "agents": [agent], "consigne": "Passez près de l'oued."})

    res = envoyer()
    assert res.status_code == 409 and "en attente" in res.json()["detail"], res.text
    assert _engager(client, pcf, du_type["id"], 2).status_code == 200
    res = envoyer()
    assert res.status_code in (200, 201), res.text


def test_un_module_2_en_attente_ne_ferme_pas_l_acces(client, demo):
    """Relecture L1 : fermer l'accès met le module 2 sur le terrain. En attente, il ne déclare pas la zone interdite
    (ni en prenant la demande de la Protection civile, ni de lui-même) tant que son PCF ne l'a pas engagé."""
    zid = _zone_surveillee(client, demo)
    plan = _plan(client, demo, _type_zone(client, demo, zid))
    pc, m2 = demo("resp.m1.elkseur"), demo("resp.m2.elkseur")
    # Le module 2 ne ferme pas l'accès de lui-même.
    res = client.post(f"/api/zones-risque/{zid}/surveillance", headers=auth(m2), json={
        "etat": "interdite", "motif_code": "autre", "precision": "Berges effondrées.", "etat_actuel": "surveillee",
        "mesures": ["barrages_acces"]})
    assert res.status_code == 409 and "en attente" in res.json()["detail"], res.text
    # La Protection civile demande l'interdiction : la charge est créée, mais le module 2 en attente ne la prend pas.
    res = client.post(f"/api/zones-risque/{zid}/demande-interdiction", headers=auth(pc), json={
        "motif_code": "autre", "precision": "Berges effondrées.", "etat_actuel": "surveillee"})
    assert res.status_code in (200, 201), res.text
    (charge,) = client.get("/api/zones-risque/interdictions", headers=auth(m2)).json()
    prise = {"mesures": ["barrages_acces", "patrouilles"], "precision": "Deux barrages."}
    url = f"/api/zones-risque/interdictions/{charge['id']}/prise"
    res = client.post(url, headers=auth(m2), json=prise)
    assert res.status_code == 409 and "en attente" in res.json()["detail"], res.text
    etat = client.get(f"/api/zones-risque/{zid}/surveillance", headers=auth(pc)).json()["etat"]
    assert etat == "surveillee"  # la zone n'a pas été annoncée fermée
    # Son PCF l'engage : il ferme l'accès.
    assert _engager(client, demo("pcf.m2.elkseur"), plan["id"], 2).status_code == 200
    res = client.post(url, headers=auth(m2), json=prise)
    assert res.status_code == 200, res.text
    assert client.get(f"/api/zones-risque/{zid}/surveillance", headers=auth(pc)).json()["etat"] == "interdite"


def test_accepter_un_renfort_valide_engage_le_module(client, demo):
    pid = _plan(client, demo)["id"]
    citoyen = demo("citoyen.elkseur")
    sid = client.post("/api/signalements", headers=auth(citoyen), data={
        "categorie": "incendie_foret", "description": "Le feu avance vers la route nationale.",
        "commune_id": str(territoire_id(client, citoyen, "El Kseur")), "latitude": "36.68", "longitude": "4.85",
    }).json()["id"]
    pc = auth(demo("resp.m1.elkseur"))
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=pc, json={"gravite": 3}).status_code == 200
    iid = client.post("/api/interventions", headers=pc,
                      json={"signalement_id": sid, "agents": [_id(client, demo("agent.m1.elkseur"))]}).json()["id"]
    with database.new_session() as db:
        m3 = db.scalar(select(Module.id).where(Module.numero == 3))
    res = client.post(f"/api/interventions/{iid}/renforts", headers=pc,
                      json={"renforts": [{"module_id": m3, "missions": [{"texte": "Envoyez une ambulance."}]}]})
    assert res.status_code == 200, res.text
    assert _module(_lire(client, demo("apc.elkseur"), pid), 3)["etat"] == "attente"
    valider_renforts(client, demo("pcf.elkseur"), iid)
    # L4 : le PCF du module 3 accepte en envoyant ses agents.
    rid = renforts_a_decider(client, demo("pcf.m3.elkseur"))[0]["id"]
    res = envoyer_renfort(client, demo("pcf.m3.elkseur"), rid, [_id(client, demo("agent.m3.elkseur"))])
    assert res.status_code == 200, res.text
    m3_plan = _module(_lire(client, demo("apc.elkseur"), pid), 3)
    assert m3_plan["etat"] == "engage" and m3_plan["etat_motif_code"] == "renfort_accepte"
    (ligne,) = _journal("MODULE_ENGAGE")
    assert ligne.details["module"] == 3 and ligne.details["renfort"] == rid
    assert len(_notifs(client, demo("apc.elkseur"), "MODULE_ENGAGE")) == 1
    # Agents sur le terrain : pas de remise en attente.
    assert _attente(client, demo("pcf.m3.elkseur"), pid, 3).status_code == 409


# ------------------------------------------------------------------ relèvement, écrans et rapport


def test_au_relevement_les_nouveaux_modules_sont_en_attente(client, demo):
    """Accident industriel (C8) : le module 9 n'arrive qu'au relèvement ; ceux qui restent gardent leur état."""
    pid = _plan(client, demo, type_code="C8")["id"]
    apc = demo("apc.elkseur")
    assert _engager(client, demo("pcf.m4.elkseur"), pid, 4).status_code == 200
    plan = client.post(f"/api/plans/{pid}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).json()
    actifs = {m["numero"]: m for m in plan["modules"] if m["libere_le"] is None}
    assert sorted(actifs) == [4, 6, 9, 12, 13]
    assert actifs[4]["etat"] == "engage" and actifs[6]["etat"] == "attente" and actifs[9]["etat"] == "attente"
    assert any("en attente" in n["message"] for n in _notifs(client, demo("resp.m9.elkseur"), "CHANGEMENT_PHASE"))
    assert _engager(client, demo("pcf.m9.elkseur"), pid, 9, code="necessite_evidente").status_code == 200


def test_tableau_effectifs_et_rapport_montrent_l_etat(client, demo):
    pid = _plan(client, demo)["id"]
    apc = demo("apc.elkseur")
    assert _engager(client, demo("pcf.m2.elkseur"), pid, 2).status_code == 200
    tableau = client.get(f"/api/plans/{pid}/tableau-situation", headers=auth(apc)).json()
    etats = {m["numero"]: m["etat"] for m in tableau["modules"]}
    assert etats[1] == "engage" and etats[2] == "engage" and etats[3] == "attente"
    effectifs = client.get(f"/api/plans/{pid}/effectifs", headers=auth(apc)).json()
    assert {m["numero"]: m["etat"] for m in effectifs["modules"]}[3] == "attente"
    remettre_comptes_rendus(pid)
    assert client.post(f"/api/plans/{pid}/phase", headers=auth(apc), json={"phase": "rehabilitation"}).status_code == 200
    remettre_comptes_rendus(pid)
    assert client.post(f"/api/plans/{pid}/lever", headers=auth(apc), json={"motif": "Feu éteint."}).status_code == 200
    resume = next(r for r in client.get("/api/rapports", headers=auth(demo("wali"))).json() if r["plan_id"] == pid)
    contenu = client.get(f"/api/rapports/{resume['id']}", headers=auth(demo("wali"))).json()["contenu"]
    etats = {m["numero"]: m["etat"] for m in contenu["modules"]}
    assert etats[1] == "engage" and etats[2] == "engage" and etats[3] == "attente"
    assert next(m for m in contenu["modules"] if m["numero"] == 2)["engage_le"]
