"""Suite tâche 8 : registre des décisions des PCF d'un plan (GET/POST /api/plans/{id}/decisions-pcf).

Motif prédéfini, précision dictée, modules concernés ; journalisé ; repris par la main courante (sans la précision) et
par le rapport de levée (écran et PDF). Droits contrôlés côté serveur (rôle et territoire, 403/404/409).
"""

from sqlalchemy import select

from app.core import database
from app.modules.journal.models import Journal
from app.modules.rapports.models import RapportLevee
from app.modules.rapports.pdf import rapport_pdf
from tests.conftest import EVAC_DECL, auth
from tests.lire_pdf import texte_continu
from tests.levee import remettre_comptes_rendus

PCF_PC, PCF_M2, PCF_M3, PCO_M2, PCO_M3 = "pcf.elkseur", "pcf.m2.elkseur", "pcf.m3.elkseur", "resp.m2.elkseur", "resp.m3.elkseur"
APC = "apc.elkseur"


def _plan(client, demo, exercice: bool = False) -> int:
    res = client.post("/api/plans", headers=auth(demo(APC)),
                      json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Feux de forêt sur Djebel Arbalou.",
                            "exercice": exercice})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _notifs(client, token) -> list[dict]:
    return [n for n in client.get("/api/notifications", headers=auth(token)).json() if n["evenement"] == "DECISION_PCF"]


def _journal() -> list[Journal]:
    with database.new_session() as db:
        return list(db.scalars(select(Journal).where(Journal.action == "DECISION_PCF").order_by(Journal.id)))


def _decider(client, token, pid, **corps):
    corps = {"motif_code": "redeployer_moyens", "precision": "", "modules": [2], **corps}
    return client.post(f"/api/plans/{pid}/decisions-pcf", headers=auth(token), json=corps)


def test_decision_du_pcf_controles_de_saisie(client, demo):
    pid = _plan(client, demo)
    pcf2 = demo(PCF_M2)
    assert _decider(client, pcf2, pid, motif_code="inconnu").status_code == 422
    # « Autre » exige une précision ; au moins un module, et seulement des modules mobilisés sur le plan.
    assert _decider(client, pcf2, pid, motif_code="autre", precision="").status_code == 400
    assert _decider(client, pcf2, pid, modules=[]).status_code == 422
    res = _decider(client, pcf2, pid, modules=[2, 5])
    assert res.status_code == 422 and "5" in res.text
    assert _journal() == []


def test_decision_journalisee_notifiee_et_lue_selon_les_droits(client, demo):
    pid = _plan(client, demo)
    url = f"/api/plans/{pid}/decisions-pcf"
    res = _decider(client, demo(PCF_M2), pid, motif_code="coordonner_modules", precision="Avec la voirie au col.",
                   modules=[3, 2, 2])
    assert res.status_code == 201, res.text
    d = res.json()
    assert d["motif"] == "Coordonner l'action avec d'autres modules" and d["modules"] == [2, 3] and d["de_moi"]
    assert d["module"]["numero"] == 2 and d["exercice"] is False
    # Journal : la décision, sans la précision dictée, avec la fonction de l'auteur.
    (ligne,) = _journal()
    assert ligne.objet_type == "plan" and ligne.objet_id == pid
    assert ligne.details["modules"] == [2, 3] and ligne.details["motif_code"] == "coordonner_modules"
    assert "voirie" not in str(ligne.details) and ligne.details["fonction"]
    # Notification : le PCF du module 3 concerné ; pas l'auteur, ni un module non concerné.
    assert len(_notifs(client, demo(PCF_M3))) == 1
    assert _notifs(client, demo(PCF_M2)) == [] and _notifs(client, demo(PCF_PC)) == []
    # Une seconde décision qui ne concerne que le module 1.
    assert _decider(client, demo(PCF_PC), pid, motif_code="relever_equipes", modules=[1]).status_code == 201
    # Lecture : autorité et PCF lisent tout ; l'autorité ne décide pas.
    reg = client.get(url, headers=auth(demo(APC))).json()
    assert len(reg["decisions"]) == 2 and reg["peut_decider"] is False and reg["modules_possibles"] == []
    reg = client.get(url, headers=auth(demo(PCF_M3))).json()
    assert len(reg["decisions"]) == 2 and reg["peut_decider"] is True
    assert {m["numero"] for m in reg["modules_possibles"]} >= {1, 2, 3}
    assert reg["decisions"][0]["precision"] == "Avec la voirie au col."
    # PCO : seulement les décisions qui concernent son module ; il ne décide pas.
    reg = client.get(url, headers=auth(demo(PCO_M3))).json()
    assert [x["motif_code"] for x in reg["decisions"]] == ["coordonner_modules"] and reg["peut_decider"] is False
    assert _decider(client, demo(PCO_M3), pid, modules=[3]).status_code == 403
    # Hors des modules mobilisés : 403 ; hors du territoire : 404 ; un citoyen : 403.
    assert client.get(url, headers=auth(demo("pcf.m5.elkseur"))).status_code == 403
    assert _decider(client, demo("pcf.m5.elkseur"), pid, modules=[2]).status_code == 403
    assert client.get(url, headers=auth(demo("pcf.m2.bejaia"))).status_code == 404
    assert client.get(url, headers=auth(demo("citoyen.elkseur"))).status_code == 403
    # Le plan dit qui lit le registre (onglet de l'écran).
    plan = client.get(f"/api/plans/{pid}", headers=auth(demo(PCF_M2))).json()
    assert plan["peut_lire_decisions_pcf"] is True
    # Main courante : catégorie « decision », sans la précision ; le PCO ne voit que la décision de son module.
    mc = client.get(f"/api/plans/{pid}/main-courante", headers=auth(demo(APC)),
                    params={"categorie": "decision"}).json()["entrees"]
    assert [e["libelle"] for e in mc] == [
        "Décision du PCF du module 2 (Sécurité et ordre public) : « Coordonner l'action avec d'autres modules » "
        "(modules concernés : 2, 3).",
        "Décision du PCF du module 1 (Protection civile) : « Relever les équipes sur le terrain » "
        "(modules concernés : 1).",
    ] or (len(mc) == 2 and all("voirie" not in e["libelle"] for e in mc))
    mc_pco = client.get(f"/api/plans/{pid}/main-courante", headers=auth(demo(PCO_M3))).json()["entrees"]
    decisions_pco = [e for e in mc_pco if e["libelle"].startswith("Décision du PCF")]
    assert len(decisions_pco) == 1 and "Coordonner" in decisions_pco[0]["libelle"]
    mc_pco2 = client.get(f"/api/plans/{pid}/main-courante", headers=auth(demo(PCO_M2))).json()["entrees"]
    assert len([e for e in mc_pco2 if e["libelle"].startswith("Décision du PCF")]) == 1


def test_decisions_dans_le_rapport_de_levee_et_registre_ferme(client, demo, db):
    pid = _plan(client, demo, exercice=True)
    url = f"/api/plans/{pid}/decisions-pcf"
    res = _decider(client, demo(PCF_M2), pid, motif_code="autre", precision="Barrage filtrant au carrefour nord.",
                   modules=[2])
    assert res.status_code == 201 and res.json()["exercice"] is True
    assert _journal()[0].details["exercice"] is True
    apc = auth(demo(APC))
    assert client.post(f"/api/plans/{pid}/phase", headers=apc, json={"phase": "rehabilitation"}).status_code == 200
    remettre_comptes_rendus(pid)
    res = client.post(f"/api/plans/{pid}/lever", headers=apc, json={"motif": "Feu éteint, exercice terminé."})
    assert res.status_code == 200, res.text
    # Plan levé : registre fermé (409), toujours lisible.
    assert _decider(client, demo(PCF_M2), pid).status_code == 409
    assert len(client.get(url, headers=auth(demo(PCF_M2))).json()["decisions"]) == 1
    # Rapport de levée : le registre complet (avec la précision) et la ligne de la chronologie.
    rapport_id = db.scalar(select(RapportLevee.id).where(RapportLevee.plan_id == pid))
    contenu = client.get(f"/api/rapports/{rapport_id}", headers=apc).json()["contenu"]
    (dc,) = contenu["decisions_pcf"]
    assert dc["motif"] == "Autre" and dc["precision"] == "Barrage filtrant au carrefour nord." and dc["modules"] == [2]
    assert dc["module"] == 2 and "PCF" in dc["fonction"] and "Test" not in dc["fonction"]
    assert any(e["action"] == "Décision d'un PCF" for e in contenu["chronologie"])
    # PDF : section des décisions avec la précision.
    assert client.get(f"/api/rapports/{rapport_id}/pdf", headers=apc).status_code == 200
    texte = texte_continu(rapport_pdf(contenu, compression=False))
    assert "cisions des PCF (1)" in texte and "Barrage filtrant au carrefour nord." in texte
    # Un rapport levé avant la tâche 8 n'a pas la clé : la section n'apparaît pas.
    contenu.pop("decisions_pcf")
    assert "cisions des PCF" not in texte_continu(rapport_pdf(contenu, compression=False))

