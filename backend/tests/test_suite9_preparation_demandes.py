"""Suite 9, tâche 66 : préparation des modules mobilisés et demandes précises de la Protection civile à un module.

- Préparation : agents disponibles (noms pour le PCF du module seulement), véhicules et moyens prêts de l'inventaire ;
  le PCF déclare « prêt » ou « pas prêt » avec un motif prédéfini ; lue par la PC, le PCF du module et l'autorité.
- Demandes : liste fermée par module (référentiel de la tâche 64) ; circuit PCO → PCF de la PC, puis PCF de la PC →
  PCF du module ; le module répond « faite » ou « impossible » avec motif ; tout est tracé (journal, main courante).
- Pas de tâche autonome : un module ne se crée pas d'action lui-même (403), une action hors liste est refusée (422).
"""

from sqlalchemy import select

from app.core import database
from app.modules.journal.models import Journal
from tests.conftest import EVAC_DECL, auth
from tests.levee import remettre_comptes_rendus

APC = "apc.elkseur"
PCF_PC, PCO_PC = "pcf.elkseur", "resp.m1.elkseur"
PCF_M8, PCO_M8, PCF_M2, PCF_M3 = "pcf.m8.elkseur", "resp.m8.elkseur", "pcf.m2.elkseur", "pcf.m3.elkseur"
ACTION_M8 = "U-M08-01"


def _plan(client, demo, exercice: bool = False) -> int:
    res = client.post("/api/plans", headers=auth(demo(APC)),
                      json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Feux de forêt sur Djebel Arbalou.",
                            "exercice": exercice})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _journal(action: str) -> list[Journal]:
    with database.new_session() as db:
        return list(db.scalars(select(Journal).where(Journal.action == action).order_by(Journal.id)))


def _notifs(client, token, evenement: str) -> list[dict]:
    return [n for n in client.get("/api/notifications", headers=auth(token)).json() if n["evenement"] == evenement]


def _demander(client, token, pid, **corps):
    corps = {"module": 8, "action_code": ACTION_M8, "precision": "", **corps}
    return client.post(f"/api/plans/{pid}/demandes-pc", headers=auth(token), json=corps)


def _agents_du_module(client, token, pid, numero) -> list[int]:
    prep = client.get(f"/api/plans/{pid}/preparation", headers=auth(token)).json()
    (m,) = [m for m in prep["modules"] if m["module"]["numero"] == numero]
    return [a["id"] for a in m["agents"] if a["disponible"] and not a["occupe"]]


# ---------------------------------------------------------------------------------------------------------- préparation


def test_preparation_lue_selon_les_droits_noms_pour_le_pcf_du_module(client, demo):
    pid = _plan(client, demo)
    url = f"/api/plans/{pid}/preparation"
    # Autorité et Protection civile : tous les modules actifs, sans les noms des agents.
    for qui in (APC, PCF_PC, PCO_PC):
        prep = client.get(url, headers=auth(demo(qui)))
        assert prep.status_code == 200, (qui, prep.text)
        prep = prep.json()
        assert {m["module"]["numero"] for m in prep["modules"]} == {1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13}
        # Les noms : seulement pour le PCF du module (le PCF de la PC voit ceux du module 1, le sien).
        noms = {m["module"]["numero"] for m in prep["modules"] if m["agents"] is not None}
        assert noms == ({1} if qui == PCF_PC else set()), qui
        assert all(m["declaration"] is None for m in prep["modules"])
    assert client.get(url, headers=auth(demo(APC))).json()["peut_declarer"] is False
    # PCF d'un module : seulement son module, avec les noms ; il peut déclarer.
    prep = client.get(url, headers=auth(demo(PCF_M8))).json()
    (m8,) = prep["modules"]
    assert m8["module"]["numero"] == 8 and prep["peut_declarer"] is True
    assert isinstance(m8["agents"], list) and m8["agents_total"] == len(m8["agents"])
    assert m8["agents_disponibles"] == len([a for a in m8["agents"] if a["disponible"]])
    assert m8["vehicules_prets"] >= 0 and m8["moyens_prets"] >= 0
    # Hors des modules mobilisés : 403 ; autre territoire : 404 ; citoyen et agent : 403.
    assert client.get(url, headers=auth(demo("pcf.m5.elkseur"))).status_code == 403
    assert client.get(url, headers=auth(demo("pcf.m2.bejaia"))).status_code == 404
    assert client.get(url, headers=auth(demo("citoyen.elkseur"))).status_code == 403
    assert client.get(url, headers=auth(demo("agent.m8.elkseur"))).status_code == 403
    # Le plan dit qui lit la préparation et les demandes (onglets de l'écran).
    assert client.get(f"/api/plans/{pid}", headers=auth(demo(PCF_M8))).json()["peut_lire_preparation"] is True
    assert client.get(f"/api/plans/{pid}", headers=auth(demo(APC))).json()["peut_lire_demandes_pc"] is True


def test_declaration_pas_pret_exige_un_motif_notifiee_et_tracee(client, demo):
    pid = _plan(client, demo, exercice=True)
    url = f"/api/plans/{pid}/preparation"
    pcf8 = auth(demo(PCF_M8))
    # Motif obligatoire pour « pas prêt », motif inconnu refusé, « autre » exige une précision.
    assert client.post(url, headers=pcf8, json={"etat": "pas_pret"}).status_code in (400, 422)
    assert client.post(url, headers=pcf8, json={"etat": "pas_pret", "motif_code": "inconnu"}).status_code == 422
    assert client.post(url, headers=pcf8, json={"etat": "pas_pret", "motif_code": "autre"}).status_code == 400
    assert client.post(url, headers=pcf8, json={"etat": "peut_etre"}).status_code == 422
    # Seul le PCF d'un module déclare : ni l'autorité, ni le PCO, ni la PC pour un autre module.
    for qui in (APC, PCO_M8):
        assert client.post(url, headers=auth(demo(qui)), json={"etat": "pret"}).status_code == 403
    assert _journal("PREPARATION_DECLAREE") == []
    res = client.post(url, headers=pcf8, json={"etat": "pas_pret", "motif_code": "acces_coupe",
                                               "precision": "Route du col fermée par les flammes."})
    assert res.status_code == 201, res.text
    (m8,) = res.json()["modules"]
    d = m8["declaration"]
    assert d["etat"] == "pas_pret" and d["motif_code"] == "acces_coupe" and d["exercice"] is True
    assert d["precision"] == "Route du col fermée par les flammes." and d["fonction"]
    # L'autorité et la PC voient la déclaration.
    prep = client.get(url, headers=auth(demo(PCF_PC))).json()
    assert [m["declaration"]["etat"] for m in prep["modules"] if m["module"]["numero"] == 8] == ["pas_pret"]
    # La PC est prévenue qu'un module n'est pas prêt ; le module lui-même non.
    assert len(_notifs(client, demo(PCF_PC), "MODULE_PAS_PRET")) == 1
    assert _notifs(client, demo(PCF_M8), "MODULE_PAS_PRET") == []
    # Journal sans la précision dictée ; main courante de la PC.
    (ligne,) = _journal("PREPARATION_DECLAREE")
    assert ligne.details["module"] == 8 and ligne.details["etat"] == "pas_pret"
    assert "flammes" not in str(ligne.details)
    mc = client.get(f"/api/plans/{pid}/main-courante", headers=auth(demo(PCF_PC))).json()["entrees"]
    lignes = [e["libelle"] for e in mc if "pas prêt" in e["libelle"]]
    assert len(lignes) == 1 and "flammes" not in lignes[0]
    # Une nouvelle déclaration remplace l'ancienne à l'écran (l'historique reste au journal).
    assert client.post(url, headers=pcf8, json={"etat": "pret"}).status_code == 201
    prep = client.get(url, headers=pcf8).json()
    assert prep["modules"][0]["declaration"]["etat"] == "pret"
    assert len(_journal("PREPARATION_DECLAREE")) == 2
    # Le PCF d'un autre module ne lit pas les lignes de préparation du module 8.
    mc2 = client.get(f"/api/plans/{pid}/main-courante", headers=auth(demo(PCF_M2))).json()["entrees"]
    assert not [e for e in mc2 if "module 8" in e["libelle"] and "prêt" in e["libelle"]]


# ------------------------------------------------------------------------------------------------------------- demandes


def test_liste_fermee_et_pas_de_tache_autonome(client, demo):
    pid = _plan(client, demo)
    url = f"/api/plans/{pid}/demandes-pc"
    # La PC lit la liste fermée par module mobilisé ; le module 1 (la PC elle-même) n'y est pas.
    vue = client.get(url, headers=auth(demo(PCF_PC))).json()
    assert vue["peut_demander"] is True and vue["demandes"] == []
    numeros = [m["module"]["numero"] for m in vue["modules"]]
    assert 1 not in numeros and 8 in numeros and 5 not in numeros
    (m8,) = [m for m in vue["modules"] if m["module"]["numero"] == 8]
    assert ACTION_M8 in [a["code"] for a in m8["actions"]] and all(a["fr"] and a["ar"] for a in m8["actions"])
    # Hors liste : une action d'un autre module, une action interne du module, un code inventé → 422.
    for code in ("U-M02-01", "U-M08-E1", "XYZ"):
        res = _demander(client, demo(PCF_PC), pid, action_code=code)
        assert res.status_code == 422, (code, res.text)
    # Module non mobilisé (5) → 422 ; module 1 → 422 (validation) ; demande d'un module à lui-même → 403.
    assert _demander(client, demo(PCF_PC), pid, module=5, action_code="U-M05-01").status_code == 422
    assert _demander(client, demo(PCF_PC), pid, module=1).status_code == 422
    for qui in (PCF_M8, PCO_M8, PCF_M2, APC):
        assert _demander(client, demo(qui), pid).status_code == 403, qui
    assert _demander(client, demo("pcf.m2.bejaia"), pid).status_code == 404
    # Les modules et l'autorité ne voient pas la liste des actions (ils ne demandent rien).
    assert client.get(url, headers=auth(demo(PCF_M8))).json()["modules"] == []
    assert client.get(url, headers=auth(demo(APC))).json()["peut_demander"] is False
    assert client.get(url, headers=auth(demo("pcf.m5.elkseur"))).status_code == 403
    assert client.get(url, headers=auth(demo("citoyen.elkseur"))).status_code == 403
    assert _journal("DEMANDE_PC_CREEE") == []


def test_circuit_pco_pcf_puis_module_faite_trace(client, demo):
    pid = _plan(client, demo)
    url = f"/api/plans/{pid}/demandes-pc"
    # Le PCO de la PC demande : la demande attend la validation de son PCF.
    res = _demander(client, demo(PCO_PC), pid, precision="Fermer la RN au pont de l'oued.")
    assert res.status_code == 201, res.text
    d = res.json()
    did = d["id"]
    assert d["etat"] == "a_valider" and d["reference"].startswith("DPC-") and d["module"]["numero"] == 8
    assert d["action_fr"] and d["action_ar"] and d["peut_annuler"] is True
    # Le module 8 ne voit rien tant que la PC n'a pas transmis ; il ne peut ni engager ni transmettre.
    assert client.get(url, headers=auth(demo(PCF_M8))).json()["demandes"] == []
    assert client.post(f"/api/demandes-pc/{did}/engager", headers=auth(demo(PCF_M8)),
                       json={"agents": []}).status_code == 404
    assert client.post(f"/api/demandes-pc/{did}/transmettre", headers=auth(demo(PCO_PC))).status_code == 403
    # Le PCF de la PC transmet : le PCF du module 8 est notifié.
    res = client.post(f"/api/demandes-pc/{did}/transmettre", headers=auth(demo(PCF_PC)))
    assert res.status_code == 200 and res.json()["etat"] == "transmise"
    assert client.post(f"/api/demandes-pc/{did}/transmettre", headers=auth(demo(PCF_PC))).status_code == 409
    assert len(_notifs(client, demo(PCF_M8), "DEMANDE_ACTION_PC")) == 1
    assert _notifs(client, demo(PCF_M2), "DEMANDE_ACTION_PC") == []
    # Une deuxième demande de la même action, tant que la première est ouverte : 409.
    assert _demander(client, demo(PCF_PC), pid).status_code == 409
    # Le module 8 lit sa demande ; le module 2 ne la voit pas et ne peut pas y toucher (404).
    vue8 = client.get(url, headers=auth(demo(PCF_M8))).json()["demandes"]
    assert [x["id"] for x in vue8] == [did] and vue8[0]["peut_engager"] is True
    assert client.get(url, headers=auth(demo(PCF_M2))).json()["demandes"] == []
    assert client.post(f"/api/demandes-pc/{did}/engager", headers=auth(demo(PCF_M2)),
                       json={"agents": [1]}).status_code == 404
    # « Faite » sans agents engagés : refusé. Le PCO du module ne rend pas compte (seul le PCF).
    cr = {"resultat": "faite"}
    assert client.post(f"/api/demandes-pc/{did}/compte-rendu", headers=auth(demo(PCF_M8)), json=cr).status_code in (409, 422)
    assert client.post(f"/api/demandes-pc/{did}/engager", headers=auth(demo(PCF_M8)), json={"agents": []}).status_code == 422
    agents = _agents_du_module(client, demo(PCF_M8), pid, 8)
    assert agents, "le module 8 de démonstration a des agents"
    assert client.post(f"/api/demandes-pc/{did}/engager", headers=auth(demo(PCO_M8)),
                       json={"agents": agents[:1]}).status_code == 403
    res = client.post(f"/api/demandes-pc/{did}/engager", headers=auth(demo(PCF_M8)), json={"agents": agents[:1]})
    assert res.status_code == 200, res.text
    assert res.json()["etat"] == "en_cours" and res.json()["nb_agents"] == 1
    res = client.post(f"/api/demandes-pc/{did}/compte-rendu", headers=auth(demo(PCF_M8)), json=cr)
    assert res.status_code == 200 and res.json()["etat"] == "faite" and res.json()["termine_le"]
    # La PC (PCO demandeur et PCF) est prévenue de l'engagement et du résultat.
    assert len(_notifs(client, demo(PCO_PC), "DEMANDE_ACTION_PC_REPONSE")) == 2
    assert len(_notifs(client, demo(PCF_PC), "DEMANDE_ACTION_PC_REPONSE")) == 2
    # Terminée : plus d'annulation ni de nouveau compte rendu ; une nouvelle demande de la même action est possible.
    assert client.post(f"/api/demandes-pc/{did}/annuler", headers=auth(demo(PCF_PC)),
                       json={"motif_code": "plus_necessaire"}).status_code == 409
    assert _demander(client, demo(PCF_PC), pid).status_code == 201
    # Traçabilité : chaque étape au journal, sans la précision dictée.
    for action in ("DEMANDE_PC_CREEE", "DEMANDE_PC_TRANSMISE", "DEMANDE_PC_ENGAGEE", "DEMANDE_PC_FAITE"):
        lignes = _journal(action)
        assert lignes and all("oued" not in str(x.details) for x in lignes), action
    assert _journal("DEMANDE_PC_CREEE")[0].details["action_code"] == ACTION_M8
    # Main courante : catégorie « demande_pc » ; la PC voit tout, le module 8 ses lignes, le module 2 rien.
    mc = client.get(f"/api/plans/{pid}/main-courante", headers=auth(demo(APC)),
                    params={"categorie": "demande_pc"}).json()["entrees"]
    assert len(mc) == 5 and all("oued" not in e["libelle"] for e in mc)
    mc8 = client.get(f"/api/plans/{pid}/main-courante", headers=auth(demo(PCF_M8)),
                     params={"categorie": "demande_pc"}).json()["entrees"]
    assert len(mc8) == 5
    mc2 = client.get(f"/api/plans/{pid}/main-courante", headers=auth(demo(PCF_M2)),
                     params={"categorie": "demande_pc"}).json()["entrees"]
    assert mc2 == []


def test_impossible_avec_motif_refus_et_annulation(client, demo):
    pid = _plan(client, demo)
    pcf_pc = auth(demo(PCF_PC))
    # Demande directe du PCF de la PC : transmise d'emblée.
    d = _demander(client, demo(PCF_PC), pid, module=3, action_code="U-M03-01").json()
    assert d["etat"] == "transmise"
    did = d["id"]
    pcf3 = auth(demo(PCF_M3))
    url_cr = f"/api/demandes-pc/{did}/compte-rendu"
    # « Impossible » exige un motif ; « autre » exige une précision ; motif inconnu refusé.
    assert client.post(url_cr, headers=pcf3, json={"resultat": "impossible"}).status_code in (400, 422)
    assert client.post(url_cr, headers=pcf3, json={"resultat": "impossible", "motif_code": "autre"}).status_code == 400
    assert client.post(url_cr, headers=pcf3, json={"resultat": "impossible", "motif_code": "x"}).status_code == 422
    res = client.post(url_cr, headers=pcf3, json={"resultat": "impossible", "motif_code": "moyens_indisponibles"})
    assert res.status_code == 200 and res.json()["etat"] == "impossible"
    assert res.json()["motif_code"] == "moyens_indisponibles"
    assert _journal("DEMANDE_PC_IMPOSSIBLE")[0].details["motif_code"] == "moyens_indisponibles"
    # Refus par le PCF de la PC d'une demande de son PCO (non transmise au module).
    d2 = _demander(client, demo(PCO_PC), pid).json()
    url_ref = f"/api/demandes-pc/{d2['id']}/refuser"
    assert client.post(url_ref, headers=auth(demo(PCO_PC)), json={"motif_code": "plus_necessaire"}).status_code == 403
    assert client.post(url_ref, headers=pcf_pc, json={"motif_code": "autre"}).status_code == 400
    res = client.post(url_ref, headers=pcf_pc, json={"motif_code": "deja_demandee"})
    assert res.status_code == 200 and res.json()["etat"] == "refusee"
    assert _notifs(client, demo(PCF_M8), "DEMANDE_ACTION_PC") == []
    assert len(_notifs(client, demo(PCO_PC), "DEMANDE_ACTION_PC_REPONSE")) == 1
    # Annulation par la PC d'une demande transmise : le module est prévenu ; un module n'annule pas.
    d3 = _demander(client, demo(PCF_PC), pid).json()
    url_ann = f"/api/demandes-pc/{d3['id']}/annuler"
    assert client.post(url_ann, headers=auth(demo(PCF_M8)), json={"motif_code": "plus_necessaire"}).status_code == 403
    res = client.post(url_ann, headers=pcf_pc, json={"motif_code": "faite_autrement"})
    assert res.status_code == 200 and res.json()["etat"] == "annulee"
    assert len(_notifs(client, demo(PCF_M8), "DEMANDE_ACTION_PC")) == 1
    (ann,) = _notifs(client, demo(PCF_M8), "DEMANDE_ACTION_PC_REPONSE")
    assert "annule sa demande au module 8" in ann["message"]
    assert {"DEMANDE_PC_REFUSEE", "DEMANDE_PC_ANNULEE"} <= {j.action for j in _journal("DEMANDE_PC_REFUSEE")
                                                            + _journal("DEMANDE_PC_ANNULEE")}
    # Introuvable : 404.
    assert client.post("/api/demandes-pc/999999/transmettre", headers=pcf_pc).status_code == 404


def test_plan_leve_ferme_preparation_et_demandes(client, demo):
    pid = _plan(client, demo, exercice=True)
    d = _demander(client, demo(PCF_PC), pid).json()
    assert d["exercice"] is True and _journal("DEMANDE_PC_CREEE")[0].details["exercice"] is True
    apc = auth(demo(APC))
    assert client.post(f"/api/plans/{pid}/phase", headers=apc, json={"phase": "rehabilitation"}).status_code == 200
    remettre_comptes_rendus(pid)
    res = client.post(f"/api/plans/{pid}/lever", headers=apc, json={"motif": "Feu éteint, exercice terminé."})
    assert res.status_code == 200, res.text
    # Plan levé : plus de déclaration ni de demande ni de suite (409) ; la lecture reste possible.
    assert client.post(f"/api/plans/{pid}/preparation", headers=auth(demo(PCF_M8)),
                       json={"etat": "pret"}).status_code == 409
    assert _demander(client, demo(PCF_PC), pid, action_code="U-M08-02").status_code == 409
    assert client.post(f"/api/demandes-pc/{d['id']}/annuler", headers=auth(demo(PCF_PC)),
                       json={"motif_code": "plus_necessaire"}).status_code == 409
    vue = client.get(f"/api/plans/{pid}/demandes-pc", headers=auth(demo(PCF_PC))).json()
    assert vue["actif"] is False and vue["peut_demander"] is False and len(vue["demandes"]) == 1
    assert client.get(f"/api/plans/{pid}/preparation", headers=apc).json()["actif"] is False
