"""L4 (EQ02-453, tâche A) : les PCF parlent aux PCF et déploient les agents ; les PCO demandent (décision de
l'utilisateur du 11/12 ; décret 19-59, art. 32 et 39 pour la demande du PCO à son PCF, le reste est un choix de
l'application).

Feu de forêt à El Kseur sous un plan C4 : la Protection civile (resp.m1.elkseur) demande la fermeture de la route au
module 2 ; son PCF (pcf.elkseur) valide ; la demande part au PCF du module 2 (pcf.m2.elkseur), qui envoie ses agents
(par leur nom) et ses moyens, ou refuse avec un motif prédéfini. Le PCO peut aussi demander à son propre PCF des agents
et des moyens en plus (demande interne). Les PCF du plan s'écrivent dans un fil de messages."""

import re
from datetime import UTC, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from app.core import database
from app.modules.demandes_pcf.models import DemandeInterne
from app.modules.interventions.models import DemandeAppui
from app.modules.journal.models import Journal
from app.modules.organismes.models import Module
from app.modules.postes_commandement.models import PresenceTente
from app.modules.renforts.relance import RelanceRenfortService
from tests.conftest import EVAC_DECL, auth, territoire_id
from tests.levee import remettre_comptes_rendus

PCO_PC, PCF_PC, PCO_M2, PCF_M2 = "resp.m1.elkseur", "pcf.elkseur", "resp.m2.elkseur", "pcf.m2.elkseur"
ROUTE = [{"texte": "Fermez la route et déviez la circulation."}]
ICI = {"latitude": 36.684, "longitude": 4.851, "source": "carte"}


def _id(client, token) -> int:
    return client.get("/api/auth/me", headers=auth(token)).json()["id"]


def _notifs(client, token, evenement=None) -> list[dict]:
    rows = client.get("/api/notifications", headers=auth(token)).json()
    return [n for n in rows if evenement is None or n["evenement"] == evenement]


def _journal(*actions) -> list[Journal]:
    with database.new_session() as db:
        return list(db.scalars(select(Journal).where(Journal.action.in_(actions)).order_by(Journal.id)))


def _plan(client, demo) -> int:
    res = client.post("/api/plans", headers=auth(demo("apc.elkseur")),
                      json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Feux de forêt sur Djebel Arbalou.", "exercice": False})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _module_du_plan(client, demo, pid, numero) -> dict:
    plan = client.get(f"/api/plans/{pid}", headers=auth(demo("apc.elkseur"))).json()
    return next(m for m in plan["modules"] if m["numero"] == numero)


def _signalement_et_intervention(client, demo, agent="agent.m1.elkseur", latitude="36.68") -> int:
    citoyen = demo("citoyen.elkseur")
    res = client.post("/api/signalements", headers=auth(citoyen), data={
        "categorie": "incendie_foret", "description": "Le feu avance vers la route nationale.",
        "commune_id": str(territoire_id(client, citoyen, "El Kseur")), "latitude": latitude, "longitude": "4.85",
    })
    assert res.status_code == 201, res.text
    sid = res.json()["id"]
    pc = auth(demo(PCO_PC))
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=pc, json={"gravite": 3}).status_code == 200
    res = client.post("/api/interventions", headers=pc, json={"signalement_id": sid, "agents": [_id(client, demo(agent))]})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _module_id(numero) -> int:
    with database.new_session() as db:
        return db.scalar(select(Module.id).where(Module.numero == numero))


def _renfort_valide(client, demo, iid, numero=2, urgence="immediat") -> int:
    """Le PCO de la Protection civile demande, son PCF valide : la demande part au PCF du module demandé."""
    res = client.post(f"/api/interventions/{iid}/renforts", headers=auth(demo(PCO_PC)),
                      json={"renforts": [{"module_id": _module_id(numero), "missions": ROUTE}], "urgence": urgence})
    assert res.status_code == 200, res.text
    aid = next(a["id"] for a in res.json()["appuis"] if a["module"]["numero"] == numero)
    res = client.post(f"/api/demandes-renfort/{aid}/valider", headers=auth(demo(PCF_PC)))
    assert res.status_code == 200, res.text
    return aid


def _ressources(client, token) -> dict:
    res = client.get("/api/demandes-pcf/ressources", headers=auth(token))
    assert res.status_code == 200, res.text
    return res.json()


def _moyen(client, token, nom) -> dict:
    return next(m for m in _ressources(client, token)["moyens"] if m["designation"] == nom)


# ---------------------------------------------------------------------- renfort de PCF à PCF


def test_le_renfort_valide_part_au_pcf_du_module_demande_qui_envoie_ses_agents(client, demo):
    pid = _plan(client, demo)
    # La Protection civile installe sa tente : le PCO du module 2 la rejoindra quand son PCF enverra les agents.
    tente = client.post(f"/api/plans/{pid}/postes/tentes", headers=auth(demo(PCO_PC)),
                        json={"position": ICI, "emplacement": "place_publique", "precision": ""})
    assert tente.status_code == 201, tente.text
    iid = _signalement_et_intervention(client, demo)
    aid = _renfort_valide(client, demo, iid)
    # Le PCF du module 2 reçoit la demande à décider (sirène) ; le PCO du module 2 n'en voit rien tant qu'elle n'est pas
    # acceptée, et ne peut pas y répondre à la place de son PCF.
    note = _notifs(client, demo(PCF_M2), "RENFORT_A_DECIDER")
    assert len(note) == 1 and "IMMÉDIAT" in note[0]["message"] and "validé par son PCF" in note[0]["message"]
    a_decider = client.get("/api/demandes-renfort/a-decider", headers=auth(demo(PCF_M2))).json()
    assert [a["id"] for a in a_decider] == [aid] and a_decider[0]["circuit"] == "pcf"
    assert client.get("/api/demandes-renfort/recus", headers=auth(demo(PCO_M2))).json() == []
    assert _notifs(client, demo(PCO_M2), "RENFORT_IMMEDIAT") == []
    agent = _id(client, demo("agent.m2.elkseur"))
    assert client.post(f"/api/demandes-renfort/{aid}/accepter", headers=auth(demo(PCO_M2)),
                       json={"agents": [agent]}).status_code == 409
    # Le PCF de la wilaya (la commune a son PCF du module 2), un autre module, la Protection civile : refusés.
    assert client.post(f"/api/demandes-renfort/{aid}/envoyer", headers=auth(demo("directeur.m2")),
                       json={"agents": []}).status_code == 403
    for compte in ("pcf.m3.elkseur", PCF_PC):
        assert client.post(f"/api/demandes-renfort/{aid}/envoyer", headers=auth(demo(compte)),
                           json={"agents": []}).status_code == 404, compte
    # Ressources du PCF : ses agents par leur nom, son inventaire.
    ressources = _ressources(client, demo(PCF_M2))
    assert agent in {a["id"] for a in ressources["agents"]}
    barrieres = _moyen(client, demo(PCF_M2), "Barrières de bouclage (lot)")
    # Ni agent ni moyen : refusé ; agent d'un autre module : refusé ; quantité au-delà de l'inventaire : refusée.
    url = f"/api/demandes-renfort/{aid}/envoyer"
    assert client.post(url, headers=auth(demo(PCF_M2)), json={"agents": []}).status_code == 422
    assert client.post(url, headers=auth(demo(PCF_M2)),
                       json={"agents": [_id(client, demo("agent.m3.elkseur"))]}).status_code == 422
    assert client.post(url, headers=auth(demo(PCF_M2)), json={
        "agents": [agent], "moyens": [{"moyen_id": barrieres["id"], "quantite": barrieres["quantite"] + 1}],
    }).status_code == 422
    res = client.post(url, headers=auth(demo(PCF_M2)),
                      json={"agents": [agent], "moyens": [{"moyen_id": barrieres["id"], "quantite": 1}]})
    assert res.status_code == 200, res.text
    corps = res.json()
    assert corps["etat"] == "acceptee" and corps["circuit"] == "pcf"
    assert [(m["libelle"], m["quantite_envoyee"]) for m in corps["moyens_envoyes"]] == [("Barrières de bouclage (lot)", 1)]
    # Le module 2 est engagé sur le plan ; l'intervention du module 2 est dirigée par son PCO, avec l'agent choisi.
    m2 = _module_du_plan(client, demo, pid, 2)
    assert m2["etat"] == "engage" and m2["etat_motif_code"] == "renfort_accepte"
    recu = client.get("/api/demandes-renfort/recus", headers=auth(demo(PCO_M2))).json()
    assert [r["id"] for r in recu] == [aid]
    mes = client.get("/api/interventions", headers=auth(demo(PCO_M2))).json()
    iid2 = next(i["id"] for i in mes if i["module"]["numero"] == 2)
    detail = client.get(f"/api/interventions/{iid2}", headers=auth(demo(PCO_M2))).json()
    assert [a["agent"]["id"] for a in detail["affectations"]] == [agent]
    # Le PCO du module 2 est prévenu qu'il dirige les agents et il est dans la tente du PCO de la Protection civile.
    diriger = _notifs(client, demo(PCO_M2), "RENFORT_A_DIRIGER")
    assert len(diriger) == 1 and "tente" in diriger[0]["message"]
    with database.new_session() as db:
        presents = db.scalars(select(PresenceTente).where(PresenceTente.poste_id == tente.json()["id"],
                                                          PresenceTente.depart_le.is_(None))).all()
        assert _id(client, demo(PCO_M2)) in {p.pco_id for p in presents}
    # La Protection civile le sait ; l'agent a sa tâche.
    assert any("accepté par le PCF" in n["message"] for n in _notifs(client, demo(PCF_PC), "RENFORT_REPONSE"))
    assert _notifs(client, demo("agent.m2.elkseur"), "AFFECTATION")
    (ligne,) = [j for j in _journal("RENFORT_ACCEPTE") if j.details.get("renfort") == aid]
    assert ligne.details["par"] == "pcf" and ligne.details["moyens"] == 1
    # Déjà acceptée : plus de réponse possible.
    assert client.post(url, headers=auth(demo(PCF_M2)), json={"agents": [agent]}).status_code == 409
    assert client.get("/api/demandes-renfort/a-decider", headers=auth(demo(PCF_M2))).json() == []
    # Main courante du plan : l'acceptation par le PCF, avec agents et moyens.
    mc = client.get(f"/api/plans/{pid}/main-courante", headers=auth(demo("apc.elkseur")),
                    params={"categorie": "renfort"}).json()["entrees"]
    assert any(e["libelle"].startswith("Le PCF du module 2") and "1 moyen(s)" in e["libelle"] for e in mc)


def test_le_pcf_du_module_demande_refuse_avec_un_motif(client, demo):
    iid = _signalement_et_intervention(client, demo)
    aid = _renfort_valide(client, demo, iid)
    url = f"/api/demandes-renfort/{aid}/refus-pcf"
    pcf = auth(demo(PCF_M2))
    assert client.post(url, headers=pcf, json={"motif_code": "inconnu"}).status_code == 422
    assert client.post(url, headers=pcf, json={"motif_code": "autre", "precision": " "}).status_code == 400
    assert client.post(url, headers=auth(demo(PCO_M2)), json={"motif_code": "aucun_agent_disponible"}).status_code == 403
    res = client.post(url, headers=pcf, json={"motif_code": "moyens_engages_ailleurs", "precision": "Accident sur la RN 26."})
    assert res.status_code == 200, res.text
    corps = res.json()
    assert corps["etat"] == "refusee" and corps["refus_code"] == "moyens_engages_ailleurs"
    assert corps["motif_refus"] == "Moyens déjà engagés ailleurs : Accident sur la RN 26."
    # Le PCO et le PCF de la Protection civile sont prévenus avec le motif.
    assert any("RN 26" in n["message"] for n in _notifs(client, demo(PCO_PC), "RENFORT_REPONSE"))
    assert any("RN 26" in n["message"] for n in _notifs(client, demo(PCF_PC), "RENFORT_REFUSE"))
    assert client.post(f"/api/demandes-renfort/{aid}/envoyer", headers=pcf, json={"agents": []}).status_code == 409
    (ligne,) = _journal("RENFORT_REFUSE")
    assert ligne.details["par"] == "pcf" and ligne.details["motif_code"] == "moyens_engages_ailleurs"


def test_relances_au_pcf_du_module_demande(client, demo, db):
    iid = _signalement_et_intervention(client, demo)
    aid = _renfort_valide(client, demo, iid)
    depart = db.get(DemandeAppui, aid).transmise_le
    depart = depart if depart.tzinfo else depart.replace(tzinfo=UTC)
    service = RelanceRenfortService(db)
    assert service.rappeler(now=depart + timedelta(minutes=4)) == []
    assert service.rappeler(now=depart + timedelta(minutes=5)) == [(aid, "relance")]
    relance = _notifs(client, demo(PCF_M2), "RELANCE_RENFORT")
    assert len(relance) == 1 and "Relance n° 1" in relance[0]["message"]
    assert _notifs(client, demo(PCO_M2), "RELANCE_RENFORT") == []
    # Deux délais : la Protection civile apprend que le PCF du module ne répond pas.
    assert (aid, "remontee") in service.rappeler(now=depart + timedelta(minutes=10))
    assert any("le PCF du module n'a pas répondu" in n["message"]
               for n in _notifs(client, demo(PCF_PC), "RENFORT_SANS_REPONSE"))


def test_sans_pcf_joignable_le_pco_du_module_demande_repond(client, demo):
    """Repli (choix de l'application : la chaîne ne s'arrête jamais) : aucun PCF du module 2, ni dans la commune ni
    dans la wilaya : la demande va à son PCO, comme dans l'OC-11."""
    from app.modules.auth.models import User

    with database.new_session() as s:
        for email in ("pcf.m2.elkseur@cadm.dz", "directeur.m2@cadm.dz"):
            s.scalar(select(User).where(User.email == email)).actif = False
        s.commit()
    iid = _signalement_et_intervention(client, demo)
    aid = _renfort_valide(client, demo, iid)
    assert [r["id"] for r in client.get("/api/demandes-renfort/recus", headers=auth(demo(PCO_M2))).json()] == [aid]
    res = client.post(f"/api/demandes-renfort/{aid}/accepter", headers=auth(demo(PCO_M2)),
                      json={"agents": [_id(client, demo("agent.m2.elkseur"))]})
    assert res.status_code == 200 and res.json()["circuit"] is None, res.text


# ---------------------------------------------------------------------- demande interne du PCO à son PCF


def _demande_interne(client, token, iid, **corps):
    return client.post(f"/api/interventions/{iid}/demandes-internes", headers=auth(token), json={
        "nb_agents": 2, "moyens": [], "motif_code": "effectifs_insuffisants", "precision": "", **corps,
    })


def test_le_pco_demande_a_son_pcf_qui_choisit_les_agents_par_leur_nom(client, demo):
    iid = _signalement_et_intervention(client, demo)
    pco = demo(PCO_PC)
    options = client.get(f"/api/interventions/{iid}/demandes-internes/options", headers=auth(pco))
    assert options.status_code == 200, options.text
    assert [p["id"] for p in options.json()["pcf"]] == [_id(client, demo(PCF_PC))]
    motopompe = next(m for m in options.json()["moyens"] if m["designation"] == "Motopompe")
    vsav = next(m for m in options.json()["moyens"] if m["designation"] == "Ambulance de secours (VSAV) n° 2")
    # Rien demandé, motif inconnu, « autre » sans précision, moyen indisponible : refusés.
    assert _demande_interne(client, pco, iid, nb_agents=0).status_code == 422
    assert _demande_interne(client, pco, iid, motif_code="inconnu").status_code == 422
    assert _demande_interne(client, pco, iid, motif_code="autre").status_code == 400
    assert _demande_interne(client, pco, iid, moyens=[{"moyen_id": vsav["id"], "quantite": 1}]).status_code == 422
    # Seul le PCO de l'intervention demande.
    assert _demande_interne(client, demo(PCF_PC), iid).status_code == 403
    assert _demande_interne(client, demo(PCO_M2), iid).status_code in (403, 404)
    res = _demande_interne(client, pco, iid, moyens=[{"moyen_id": motopompe["id"], "quantite": 1}],
                           precision="Le feu gagne la crête.")
    assert res.status_code == 201, res.text
    demande = res.json()
    assert demande["etat"] == "a_traiter" and demande["nb_agents"] == 2
    assert demande["motif"] == "Effectifs insuffisants sur place : Le feu gagne la crête."
    # Une seule demande en attente par intervention.
    assert _demande_interne(client, pco, iid).status_code == 409
    # Le PCF est prévenu et la voit dans « à traiter » ; un autre PCF, non.
    assert len(_notifs(client, demo(PCF_PC), "DEMANDE_INTERNE")) == 1
    a_traiter = client.get("/api/demandes-internes/a-traiter", headers=auth(demo(PCF_PC))).json()
    assert [d["id"] for d in a_traiter] == [demande["id"]]
    assert client.get("/api/demandes-internes/a-traiter", headers=auth(demo(PCF_M2))).json() == []
    # Le PCF choisit deux agents par leur nom et envoie une motopompe (quantité ajustée possible).
    agents = [_id(client, demo("agent2.m1.elkseur")), _id(client, demo("agent3.m1.elkseur"))]
    url = f"/api/demandes-internes/{demande['id']}/envoyer"
    assert client.post(url, headers=auth(demo("directeur.m1")), json={"agents": agents}).status_code == 403
    assert client.post(url, headers=auth(demo(PCO_PC)), json={"agents": agents}).status_code == 404
    res = client.post(url, headers=auth(demo(PCF_PC)),
                      json={"agents": agents, "moyens": [{"moyen_id": motopompe["id"], "quantite": 1}]})
    assert res.status_code == 200, res.text
    servie = res.json()
    assert servie["etat"] == "servie" and sorted(a["id"] for a in servie["agents_envoyes"]) == sorted(agents)
    assert [(ligne["libelle"], ligne["quantite_demandee"], ligne["quantite_envoyee"]) for ligne in servie["lignes"]] == [
        ("Motopompe", 1, 1)
    ]
    # Les agents sont affectés à l'intervention ; le PCO le sait.
    detail = client.get(f"/api/interventions/{iid}", headers=auth(pco)).json()
    assert set(agents) <= {a["agent"]["id"] for a in detail["affectations"]}
    assert [d["etat"] for d in detail["demandes_internes"]] == ["servie"]
    assert any("envoie 2 agent(s)" in n["message"] for n in _notifs(client, pco, "DEMANDE_INTERNE_REPONSE"))
    assert client.post(url, headers=auth(demo(PCF_PC)), json={"agents": agents}).status_code == 409
    assert [j.details["demande"] for j in _journal("DEMANDE_INTERNE_CREEE", "DEMANDE_INTERNE_SERVIE")] == [
        demande["id"], demande["id"]
    ]


def test_un_agent_n_a_qu_une_mission_a_la_fois(client, demo):
    iid = _signalement_et_intervention(client, demo)
    # agent2 part sur un autre incident.
    _signalement_et_intervention(client, demo, agent="agent2.m1.elkseur", latitude="36.75")
    demande = _demande_interne(client, demo(PCO_PC), iid, nb_agents=1).json()
    ressources = _ressources(client, demo(PCF_PC))
    occupe = next(a for a in ressources["agents"] if a["id"] == _id(client, demo("agent2.m1.elkseur")))
    assert occupe["occupe"] is True
    res = client.post(f"/api/demandes-internes/{demande['id']}/envoyer", headers=auth(demo(PCF_PC)),
                      json={"agents": [occupe["id"]]})
    assert res.status_code == 409, res.text
    # Refus motivé du PCF.
    res = client.post(f"/api/demandes-internes/{demande['id']}/refuser", headers=auth(demo(PCF_PC)),
                      json={"motif_code": "aucun_agent_disponible"})
    assert res.status_code == 200 and res.json()["etat"] == "refusee", res.text
    assert any("refuse" in n["message"] for n in _notifs(client, demo(PCO_PC), "DEMANDE_INTERNE_REPONSE"))
    # Après un refus, le PCO peut redemander.
    assert _demande_interne(client, demo(PCO_PC), iid).status_code == 201


def test_demande_interne_relancee_puis_signalee_puis_annulee_a_la_cloture(client, demo, db):
    iid = _signalement_et_intervention(client, demo)
    did = _demande_interne(client, demo(PCO_PC), iid, urgence="immediat").json()["id"]
    t0 = db.get(DemandeInterne, did).cree_le
    t0 = t0 if t0.tzinfo else t0.replace(tzinfo=UTC)
    service = RelanceRenfortService(db)
    assert service.rappeler(now=t0 + timedelta(minutes=4)) == []
    assert service.rappeler(now=t0 + timedelta(minutes=5)) == [(did, "relance_interne")]
    assert service.rappeler(now=t0 + timedelta(minutes=6)) == []
    assert len(_notifs(client, demo(PCF_PC), "RELANCE_DEMANDE_INTERNE")) == 1
    assert (did, "interne_sans_reponse") in service.rappeler(now=t0 + timedelta(minutes=10))
    assert any("sans réponse" in n["message"] for n in _notifs(client, demo(PCO_PC), "RELANCE_DEMANDE_INTERNE"))
    # Clôture de l'intervention : la demande tombe, le PCF n'a plus à y répondre.
    assert client.post(f"/api/interventions/{iid}/cloturer", headers=auth(demo(PCO_PC))).status_code == 200
    db.expire_all()
    assert db.get(DemandeInterne, did).etat == "annulee"
    assert client.get("/api/demandes-internes/a-traiter", headers=auth(demo(PCF_PC))).json() == []


# ---------------------------------------------------------------------- messages entre PCF


def test_messages_entre_pcf_du_plan(client, demo):
    pid = _plan(client, demo)
    url = f"/api/plans/{pid}/messages-pcf"
    pcf2 = auth(demo(PCF_M2))
    # Phrase prédéfinie obligatoire ; « autre » exige une précision.
    assert client.post(url, headers=pcf2, json={"phrase_code": "inconnue"}).status_code == 422
    assert client.post(url, headers=pcf2, json={"phrase_code": "autre", "precision": ""}).status_code == 400
    res = client.post(url, headers=pcf2, json={"phrase_code": "agents_disponibles", "precision": "Deux patrouilles."})
    assert res.status_code == 201, res.text
    assert res.json()["phrase"] == "Des agents de notre module sont disponibles" and res.json()["de_moi"]
    # Les autres PCF du plan sont prévenus ; pas l'auteur, pas un PCF d'un module non mobilisé.
    assert len(_notifs(client, demo(PCF_PC), "MESSAGE_PCF")) == 1
    assert len(_notifs(client, demo("pcf.m3.elkseur"), "MESSAGE_PCF")) == 1
    assert _notifs(client, demo(PCF_M2), "MESSAGE_PCF") == []
    assert _notifs(client, demo("pcf.m5.elkseur"), "MESSAGE_PCF") == []
    # Lecture : PCF du plan et autorité (sans écrire) ; un PCO, un PCF non mobilisé : 403 ; hors du territoire : 404.
    fil = client.get(url, headers=auth(demo(PCF_PC))).json()
    assert [m["precision"] for m in fil["messages"]] == ["Deux patrouilles."] and fil["peut_ecrire"]
    fil = client.get(url, headers=auth(demo("apc.elkseur"))).json()
    assert len(fil["messages"]) == 1 and fil["peut_ecrire"] is False
    assert client.post(url, headers=auth(demo("apc.elkseur")), json={"phrase_code": "bien_recu"}).status_code == 403
    for compte in (PCO_M2, "pcf.m5.elkseur"):
        assert client.get(url, headers=auth(demo(compte))).status_code == 403, compte
        assert client.post(url, headers=auth(demo(compte)), json={"phrase_code": "bien_recu"}).status_code == 403, compte
    assert client.get(url, headers=auth(demo("pcf.m2.bejaia"))).status_code == 404
    # Journal et main courante (sans la précision dictée) ; un PCO ne voit pas ces lignes.
    (ligne,) = _journal("MESSAGE_PCF")
    assert ligne.objet_id == pid and "Deux patrouilles" not in str(ligne.details)
    mc = client.get(f"/api/plans/{pid}/main-courante", headers=auth(demo("apc.elkseur")),
                    params={"categorie": "message"}).json()["entrees"]
    assert [e["libelle"] for e in mc] == [
        "Message du PCF du module 2 (Sécurité et ordre public) aux PCF du plan : « Des agents de notre module sont "
        "disponibles »."
    ] or (len(mc) == 1 and "Des agents de notre module sont disponibles" in mc[0]["libelle"])
    mc_pco = client.get(f"/api/plans/{pid}/main-courante", headers=auth(demo(PCO_M2))).json()["entrees"]
    assert not any("aux PCF du plan" in e["libelle"] for e in mc_pco)
    # Plan levé : le fil est fermé, il reste lisible.
    apc = auth(demo("apc.elkseur"))
    assert client.post(f"/api/plans/{pid}/phase", headers=apc, json={"phase": "rehabilitation"}).status_code == 200
    remettre_comptes_rendus(pid)
    res = client.post(f"/api/plans/{pid}/lever", headers=apc, json={"motif": "Feu éteint, plan levé."})
    assert res.status_code == 200, res.text
    assert client.post(url, headers=pcf2, json={"phrase_code": "bien_recu"}).status_code == 409
    assert len(client.get(url, headers=pcf2).json()["messages"]) == 1


# ---------------------------------------------------------------------- écrans : alertes sonores et titres


ORSEC_TS = Path(__file__).resolve().parents[2] / "frontend" / "src" / "domain" / "orsec.ts"
DPCF_TS = Path(__file__).resolve().parents[2] / "frontend" / "src" / "application" / "i18n" / "demandesPcf.ts"


@pytest.mark.skipif(not ORSEC_TS.exists(), reason="front absent")
def test_le_front_sonne_et_titre_les_evenements_du_circuit_pcf():
    """Renfort à décider, agents à diriger, demande interne et sa relance : sirène (le compte est sur le chemin des
    agents) ; réponse du PCF et message entre PCF : bip. Chaque événement a un titre en français et en arabe."""
    texte = ORSEC_TS.read_text(encoding="utf-8")

    def liste(nom):
        bloc = re.search(rf"export const {nom} = \[(.*?)\];", texte, re.S)
        assert bloc, nom
        return set(re.findall(r'"([A-Z_]+)"', bloc.group(1)))

    sirene, bip = liste("EVENEMENTS_SIRENE"), liste("EVENEMENTS_BIP")
    assert {"RENFORT_A_DECIDER", "RENFORT_A_DIRIGER", "DEMANDE_INTERNE", "RELANCE_DEMANDE_INTERNE"} <= sirene
    assert {"DEMANDE_INTERNE_REPONSE", "MESSAGE_PCF"} <= bip
    assert not sirene & bip
    i18n = DPCF_TS.read_text(encoding="utf-8")
    for evenement in ("RENFORT_A_DECIDER", "RENFORT_A_DIRIGER", "DEMANDE_INTERNE", "DEMANDE_INTERNE_REPONSE",
                      "RELANCE_DEMANDE_INTERNE", "MESSAGE_PCF"):
        assert i18n.count(f'"alerte.titre.{evenement}"') == 2, evenement
