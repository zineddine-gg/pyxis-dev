"""Suite 1 : scénario complet de bout en bout des lots L1 à L6, joué par l'API avec les comptes de démonstration
d'El Kseur (fixtures de `tests/conftest.py`).

1. Crise réelle (inondation, C2) : signalement d'un citoyen, confirmation par la Protection civile, mise en alerte par
   le P/APC (L3), déclenchement avec la zone d'évacuation (L3), tente de la Protection civile (L4), renfort du module 2
   validé par le PCF du module 1 puis accepté par le PCF du module 2 qui choisit ses agents (L1 + L4), demande interne
   (L4), points de situation, gravité critique et délais (L1), « évacuation non faite » traitée par l'autorité (L3),
   réquisition puis restitution (L4), relèvement et ses mesures (L5), levée et rapport de levée (écran et PDF).
2. Exercice (L6) : programmé, avis de la Protection civile, arrêt, lancement, aucune notification au public, rien de
   mêlé à la crise réelle en cours, levée, rapport relié à l'exercice.
3. Représentant (L2) : le P/APC délègue au SG, le SG agit sur la crise, le P/APC est informé de ses actes.

À chaque étape : les droits (un compte d'une autre commune reçoit 403 ou 404) et les notifications attendues.
"""

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select

from app.core import database
from app.modules.journal.models import Journal
from app.modules.organismes.models import Module
from app.modules.plans.models import Plan
from app.modules.plans.points_situation import PointSituationService
from app.modules.rapports.models import RapportLevee
from app.modules.rapports.pdf import rapport_pdf
from tests.conftest import auth, territoire_id
from tests.lire_pdf import texte_continu
from tests.exercice_circuit import plan_par_le_circuit

APC, WALI, SG = "apc.elkseur", "wali", "sg.elkseur"
PCO_PC, PCF_PC, PCO_M2, PCF_M2 = "resp.m1.elkseur", "pcf.elkseur", "resp.m2.elkseur", "pcf.m2.elkseur"
CITOYEN = "citoyen.elkseur"
# Comptes d'une autre commune de la wilaya (Béjaïa) : ils ne voient ni ne touchent rien d'El Kseur.
AUTRE_APC, AUTRE_PCF = "apc.bejaia", "pcf.bejaia"
# Zone d'essai, sans donnée des autorités (comme `EVAC_DECL` de conftest).
EVACUATION = {"latitude": 36.684, "longitude": 4.852, "rayon_m": 400, "motif_code": "montee_eaux", "precision": "",
              "consignes": ["point_regroupement"]}
ICI = {"latitude": 36.684, "longitude": 4.851, "source": "carte"}
POINT = {"deces": 0, "blesses": 2, "disparus": 0, "sinistres": 6, "heberges": 4,
         "precision_moyens": "Deux motopompes sur place.", "besoins_modules": []}


def _id(client, token) -> int:
    return client.get("/api/auth/me", headers=auth(token)).json()["id"]


def _notifs(client, token, evenement) -> list[dict]:
    rows = client.get("/api/notifications", headers=auth(token), params={"limit": 200}).json()
    return [n for n in rows if n["evenement"] == evenement]


def _journal(*actions) -> list[Journal]:
    with database.new_session() as db:
        return list(db.scalars(select(Journal).where(Journal.action.in_(actions)).order_by(Journal.id)))


def _module_id(numero) -> int:
    with database.new_session() as db:
        return db.scalar(select(Module.id).where(Module.numero == numero))


def _module_du_plan(client, demo, pid, numero) -> dict:
    plan = client.get(f"/api/plans/{pid}", headers=auth(demo(APC))).json()
    return next(m for m in plan["modules"] if m["numero"] == numero)


def _aware(value):
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _local(delta: timedelta = timedelta()) -> str:
    """Heure d'Algérie sans fuseau, comme l'écran l'envoie (UTC+1)."""
    return (datetime.now(UTC) + timedelta(hours=1) + delta).replace(tzinfo=None).isoformat(timespec="minutes")


def _pcf(numero: int) -> str:
    return PCF_PC if numero == 1 else f"pcf.m{numero}.elkseur"


def _remettre(client, demo, pid):
    """Chaque PCF remet par l'API les comptes rendus demandés pour le plan (deux phases)."""
    for c in client.get(f"/api/plans/{pid}", headers=auth(demo(APC))).json()["comptes_rendus"]:
        if c["etat"] == "remis":
            continue
        res = client.post(f"/api/comptes-rendus/{c['compte_rendu_id']}/remettre", headers=auth(demo(_pcf(c["module_numero"]))),
                          json={"actions": f"Actions du module {c['module_numero']} pendant la phase."})
        assert res.status_code == 200, res.text


# ---------------------------------------------------------------------- 1. crise réelle


def test_crise_reelle_du_signalement_au_rapport_de_levee(client, demo, db):
    apc, pco, pcf_pc = auth(demo(APC)), auth(demo(PCO_PC)), auth(demo(PCF_PC))
    autre_apc, autre_pcf = auth(demo(AUTRE_APC)), auth(demo(AUTRE_PCF))

    # --- Signalement d'un citoyen, confirmé par la Protection civile.
    citoyen = demo(CITOYEN)
    res = client.post("/api/signalements", headers=auth(citoyen), data={
        "categorie": "inondation", "description": "L'eau de l'oued monte dans la rue principale.",
        "commune_id": str(territoire_id(client, citoyen, "El Kseur")), "latitude": "36.684", "longitude": "4.851",
    })
    assert res.status_code == 201, res.text
    sid = res.json()["id"]
    assert _notifs(client, demo(PCO_PC), "NOUVEAU_SIGNALEMENT")
    # La Protection civile d'une autre commune ne confirme pas un signalement d'El Kseur.
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=auth(demo("resp.m1.bejaia")),
                       json={"gravite": 3}).status_code in (403, 404)
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=pco, json={"gravite": 3}).status_code == 200

    # --- Mise en alerte du territoire par le P/APC (L3), sans déclencher le plan.
    corps = {"type_code": "C2", "motif_code": "menace", "precision": "Crue annoncée de l'oued Soummam."}
    assert client.post("/api/alertes-autorite", headers=pco, json=corps).status_code == 403
    res = client.post("/api/alertes-autorite", headers=apc, json=corps)
    assert res.status_code == 201, res.text
    alerte = res.json()
    assert alerte["active"] and alerte["territoire"]["nom"] == "El Kseur"
    assert _notifs(client, demo(PCF_PC), "ALERTE_AUTORITE")
    assert client.get(f"/api/alertes-autorite/{alerte['id']}", headers=autre_apc).status_code == 404

    # --- Déclenchement du plan inondation (C2) avec sa zone d'évacuation (L3) ; l'alerte est close.
    corps = {"type_code": "C2", "motif": "Crue de l'oued Soummam.", "evacuation": EVACUATION, "exercice": False}
    assert client.post("/api/plans", headers=pco, json=corps).status_code == 403
    res = client.post("/api/plans", headers=apc, json=corps)
    assert res.status_code == 201, res.text
    plan = res.json()
    pid = plan["id"]
    assert plan["phase"] == "urgence" and plan["exercice"] is False
    assert client.get(f"/api/alertes-autorite/{alerte['id']}", headers=apc).json()["active"] is False
    (evacuation,) = client.get(f"/api/plans/{pid}/evacuations", headers=apc).json()
    assert evacuation["etat"] == "decidee" and evacuation["au_declenchement"] is True
    assert _notifs(client, demo(PCF_PC), "PLAN_DECLENCHE")
    assert _notifs(client, demo("resp.m2.elkseur"), "EVACUATION_DECIDEE")
    assert client.get(f"/api/plans/{pid}", headers=autre_apc).status_code in (403, 404)
    assert client.get(f"/api/plans/{pid}/evacuations", headers=autre_apc).status_code in (403, 404)

    # --- La Protection civile installe sa tente (L4).
    res = client.post(f"/api/plans/{pid}/postes/tentes", headers=pco,
                      json={"position": ICI, "emplacement": "place_publique", "precision": ""})
    assert res.status_code == 201, res.text
    tente_id = res.json()["id"]
    assert client.get(f"/api/plans/{pid}/postes", headers=autre_pcf).status_code in (403, 404)

    # --- Intervention sur le signalement, puis renfort du module 2 demandé par le PCO de la Protection civile.
    res = client.post("/api/interventions", headers=pco, json={"signalement_id": sid, "agents": [_id(client, demo("agent.m1.elkseur"))]})
    assert res.status_code == 201, res.text
    iid = res.json()["id"]
    assert client.get(f"/api/interventions/{iid}", headers=autre_pcf).status_code in (403, 404)
    res = client.post(f"/api/interventions/{iid}/renforts", headers=pco, json={
        "renforts": [{"module_id": _module_id(2), "missions": [{"texte": "Fermez la route inondée et déviez la circulation."}]}],
        "urgence": "immediat",
    })
    assert res.status_code == 200, res.text
    aid = next(a["id"] for a in res.json()["appuis"] if a["module"]["numero"] == 2)
    assert _notifs(client, demo(PCF_PC), "RENFORT_A_VALIDER")
    # Le PCF du module 1 valide ; celui d'une autre commune ne le peut pas.
    assert client.post(f"/api/demandes-renfort/{aid}/valider", headers=autre_pcf).status_code in (403, 404)
    assert client.post(f"/api/demandes-renfort/{aid}/valider", headers=pcf_pc).status_code == 200
    # Le PCF du module 2 accepte et choisit ses agents par leur nom.
    assert [a["id"] for a in client.get("/api/demandes-renfort/a-decider", headers=auth(demo(PCF_M2))).json()] == [aid]
    assert _notifs(client, demo(PCF_M2), "RENFORT_A_DECIDER")
    agent_m2 = _id(client, demo("agent.m2.elkseur"))
    url = f"/api/demandes-renfort/{aid}/envoyer"
    assert client.post(url, headers=auth(demo("pcf.m2.bejaia")), json={"agents": [agent_m2]}).status_code in (403, 404)
    res = client.post(url, headers=auth(demo(PCF_M2)), json={"agents": [agent_m2]})
    assert res.status_code == 200, res.text
    assert res.json()["etat"] == "acceptee"
    # Module 2 engagé ; le PCO du module 2 dirige l'agent choisi et rejoint la tente de la Protection civile.
    assert _module_du_plan(client, demo, pid, 2)["etat"] == "engage"
    assert _notifs(client, demo(PCO_M2), "RENFORT_A_DIRIGER")
    assert _notifs(client, demo("agent.m2.elkseur"), "AFFECTATION")
    postes = client.get(f"/api/plans/{pid}/postes", headers=apc).json()
    assert tente_id in [t["id"] for t in postes["tentes"]]
    from app.modules.postes_commandement.models import PresenceTente

    presents = db.scalars(select(PresenceTente.pco_id).where(PresenceTente.poste_id == tente_id,
                                                             PresenceTente.depart_le.is_(None))).all()
    assert _id(client, demo(PCO_M2)) in presents

    # --- Demande interne d'agents et de moyens du PCO à son PCF (L4).
    options = client.get(f"/api/interventions/{iid}/demandes-internes/options", headers=pco).json()
    motopompe = next(m for m in options["moyens"] if m["designation"] == "Motopompe")
    res = client.post(f"/api/interventions/{iid}/demandes-internes", headers=pco, json={
        "nb_agents": 1, "moyens": [{"moyen_id": motopompe["id"], "quantite": 1}],
        "motif_code": "effectifs_insuffisants", "precision": "L'eau gagne le quartier bas.",
    })
    assert res.status_code == 201, res.text
    demande = res.json()
    assert _notifs(client, demo(PCF_PC), "DEMANDE_INTERNE")
    assert client.get("/api/demandes-internes/a-traiter", headers=autre_pcf).json() == []
    agent2 = _id(client, demo("agent2.m1.elkseur"))
    res = client.post(f"/api/demandes-internes/{demande['id']}/envoyer", headers=pcf_pc,
                      json={"agents": [agent2], "moyens": [{"moyen_id": motopompe["id"], "quantite": 1}]})
    assert res.status_code == 200, res.text
    assert res.json()["etat"] == "servie"
    assert _notifs(client, demo(PCO_PC), "DEMANDE_INTERNE_REPONSE")

    # --- Points de situation, passage en gravité critique et délais (L1).
    assert client.get(f"/api/plans/{pid}", headers=apc).json()["delai_point_minutes"] == 30
    res = client.post(f"/api/plans/{pid}/points-situation", headers=pco, json=POINT)
    assert res.status_code in (200, 201), res.text
    assert client.post(f"/api/plans/{pid}/points-situation", headers=auth(demo("resp.m1.bejaia")),
                       json=POINT).status_code in (403, 404)
    url = f"/api/plans/{pid}/gravite"
    corps = {"gravite": "critique", "motif_code": "victimes", "precision": "Deux blessés et des maisons inondées."}
    assert client.post(url, headers=pco, json=corps).status_code == 403
    assert client.post(url, headers=autre_apc, json=corps).status_code in (403, 404)
    res = client.post(url, headers=apc, json=corps)
    assert res.status_code == 200, res.text
    assert (res.json()["regime"], res.json()["delai_point_minutes"]) == ("critique", 15)
    assert "15 min" in _notifs(client, demo(PCO_PC), "GRAVITE_PLAN")[-1]["message"]
    # Sans nouveau point pendant plus de 15 min, la Protection civile est rappelée.
    rappels = PointSituationService(db).rappeler(now=datetime.now(UTC) + timedelta(minutes=16))
    assert (pid, "rappel") in rappels
    assert _notifs(client, demo(PCO_PC), "RAPPEL_POINT_SITUATION")

    # --- « Évacuation non faite » signalée par la Protection civile, traitée par l'autorité (L3).
    res = client.post(f"/api/evacuations/{evacuation['id']}/anomalies", headers=pcf_pc,
                      json={"nature": "non_faite", "motif_code": "moyens_insuffisants"})
    assert res.status_code == 201, res.text
    anomalie = res.json()
    assert _notifs(client, demo(APC), "EVACUATION_NON_FAITE")
    url = f"/api/evacuations/anomalies/{anomalie['id']}/traiter"
    assert client.post(url, headers=pco, json={"motif_code": "moyens_envoyes"}).status_code == 403
    assert client.post(url, headers=autre_apc, json={"motif_code": "moyens_envoyes"}).status_code in (403, 404)
    res = client.post(url, headers=apc, json={"motif_code": "moyens_envoyes"})
    assert res.status_code == 200 and res.json()["ouverte"] is False, res.text
    assert _notifs(client, demo(PCF_PC), "ANOMALIE_EVACUATION_TRAITEE")

    # --- Réquisition puis restitution (L4).
    requisition = {
        "nature": "moyen", "categorie": "engin", "designation": "Pompe d'épuisement de grande capacité", "quantite": 1,
        "proprietaire": "Entreprise de travaux d'essai", "motif_code": "travaux", "motif_precision": "",
        "reference_arrete": "Arrêté d'essai", "debut": _local(), "fin_prevue": _local(timedelta(days=2)),
    }
    assert client.post(f"/api/plans/{pid}/requisitions", headers=pcf_pc, json=requisition).status_code == 403
    assert client.post(f"/api/plans/{pid}/requisitions", headers=autre_apc, json=requisition).status_code in (403, 404)
    res = client.post(f"/api/plans/{pid}/requisitions", headers=apc, json=requisition)
    assert res.status_code == 201, res.text
    rid = res.json()["id"]
    url = f"/api/requisitions/{rid}/restituer"
    assert client.post(url, headers=autre_apc, json={"etat_retour": "bon_etat"}).status_code in (403, 404)
    res = client.post(url, headers=apc, json={"etat_retour": "bon_etat"})
    assert res.status_code == 200 and res.json()["restituee"], res.text

    # --- Passage en relèvement et mesures de relèvement des modules (L5) ; les comptes rendus d'urgence sont demandés.
    assert client.post(f"/api/plans/{pid}/phase", headers=autre_apc, json={"phase": "rehabilitation"}).status_code in (403, 404)
    res = client.post(f"/api/plans/{pid}/phase", headers=apc, json={"phase": "rehabilitation"})
    assert res.status_code == 200, res.text
    assert _notifs(client, demo(PCF_PC), "CHANGEMENT_PHASE")
    releve = client.get(f"/api/plans/{pid}/releve", headers=apc).json()
    codes = [m["code"] for m in releve["mesures"]]
    assert "services_essentiels" in codes and "vie_normale" in codes
    faites = 0
    for mesure in releve["mesures"]:
        for ligne in mesure["modules"]:
            pcf = demo(_pcf(ligne["numero"]))
            if not ligne["mobilise"]:
                continue
            if _module_du_plan(client, demo, pid, ligne["numero"]).get("etat") == "attente":
                res = client.post(f"/api/plans/{pid}/modules/{ligne['numero']}/engager", headers=auth(pcf),
                                  json={"motif_code": "besoin_pc"})
                assert res.status_code == 200, res.text
            res = client.put(f"/api/plans/{pid}/releve/{mesure['code']}", headers=auth(pcf),
                             json={"etat": "fait", "commentaire": "Mesure menée par le module."})
            assert res.status_code == 200, res.text
            faites += 1
    assert faites
    assert client.put(f"/api/plans/{pid}/releve/vie_normale", headers=auth(demo("pcf.m7.bejaia")),
                      json={"etat": "fait"}).status_code in (403, 404)

    # --- Levée, puis rapport de levée (écran et PDF) avec toutes ses sections.
    assert client.post(f"/api/plans/{pid}/lever", headers=apc, json={"motif": "Décrue."}).status_code == 409
    _remettre(client, demo, pid)
    assert client.post(f"/api/plans/{pid}/lever", headers=autre_apc, json={"motif": "Fin."}).status_code in (403, 404)
    res = client.post(f"/api/plans/{pid}/lever", headers=apc, json={"motif": "Décrue, retour à la normale."})
    assert res.status_code == 200, res.text
    # Les modules encore mobilisés (relèvement de C2 : 4, 6, 7, 8, 9, 11, 12, 13) et les citoyens apprennent la levée.
    assert _notifs(client, demo("pcf.m7.elkseur"), "PLAN_LEVE") and _notifs(client, demo(CITOYEN), "PLAN_LEVE")
    rapport_id = db.scalar(select(RapportLevee.id).where(RapportLevee.plan_id == pid))
    assert rapport_id
    res = client.get(f"/api/rapports/{rapport_id}", headers=apc)
    assert res.status_code == 200, res.text
    contenu = res.json()["contenu"]
    for section in ("plan", "phases", "modules", "effectifs", "interventions", "alertes", "points_situation",
                    "anomalies_evacuation", "requisitions", "releve", "chronologie"):
        assert contenu.get(section), section
    assert contenu["exercice"] is False and contenu["plan"]["gravite"] == "critique"
    assert [p["phase"] for p in contenu["phases"]] == ["urgence", "rehabilitation"]
    assert contenu["anomalies_evacuation"][0]["traitee_le"]
    assert contenu["requisitions"][0]["restitue_le"]
    assert client.get(f"/api/rapports/{rapport_id}", headers=autre_apc).status_code in (403, 404)
    pdf = client.get(f"/api/rapports/{rapport_id}/pdf", headers=apc)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    texte = texte_continu(rapport_pdf(contenu, compression=False))
    # Le PDF a toutes les sections du rapport, y compris celles de L1 (points), L3 (anomalies), L4 et L5.
    for titre in ("1. Le plan", "2. Phases", "3. Modules mobilis", "4. Interventions et appuis",
                  "5. Territoires mis en alerte", "6. Chronologie", "Points de situation", "vacuations non faites",
                  "quisitions (1)", "Mesures de rel"):
        assert titre in texte, titre
    # Chaque étape est journalisée.
    for action in ("ALERTE_AUTORITE", "PLAN_DECLENCHE", "EVACUATION_DECIDEE", "RENFORT_ACCEPTE", "DEMANDE_INTERNE_SERVIE",
                   "PLAN_GRAVITE", "EVACUATION_NON_FAITE", "EVACUATION_ANOMALIE_TRAITEE", "REQUISITION_RESTITUEE",
                   "PLAN_PHASE"):
        assert _journal(action), action


# ---------------------------------------------------------------------- 2. exercice


def _signalement_et_intervention(client, demo, categorie="incendie_foret") -> int:
    """Signalement réel d'un citoyen d'El Kseur, confirmé par la Protection civile, intervention lancée."""
    citoyen = demo(CITOYEN)
    res = client.post("/api/signalements", headers=auth(citoyen), data={
        "categorie": categorie, "description": "Le feu avance vers les maisons.",
        "commune_id": str(territoire_id(client, citoyen, "El Kseur")), "latitude": "36.68", "longitude": "4.85",
    })
    assert res.status_code == 201, res.text
    sid = res.json()["id"]
    pco = auth(demo(PCO_PC))
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=pco, json={"gravite": 3}).status_code == 200
    res = client.post("/api/interventions", headers=pco, json={"signalement_id": sid, "agents": [_id(client, demo("agent.m1.elkseur"))]})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def test_exercice_programme_lance_sans_public_et_separe_de_la_crise_reelle(client, demo, db, jour):
    apc, pcf_pc = auth(demo(APC)), auth(demo(PCF_PC))
    autre_apc, autre_pcf = auth(demo(AUTRE_APC)), auth(demo(AUTRE_PCF))
    # Une crise réelle (feux de forêt, C4) est en cours sur El Kseur.
    res = client.post("/api/plans", headers=apc, json={"type_code": "C4", "motif": "Feux de forêt sur Djebel Arbalou.",
                                                       "evacuation": EVACUATION, "exercice": False})
    assert res.status_code == 201, res.text
    reel = res.json()["id"]
    notes_citoyen_avant = len(client.get("/api/notifications", headers=auth(demo(CITOYEN)), params={"limit": 200}).json())

    # --- Exercice d'inondation (C2) programmé par le P/APC.
    corps = {"date_prevue": "2026-12-01", "type_code": "C2"}
    assert client.post("/api/exercices", headers=autre_apc, json=corps).status_code in (201, 403, 404)
    res = client.post("/api/exercices", headers=apc, json=corps)
    assert res.status_code == 201, res.text
    ex = res.json()
    url = f"/api/exercices/{ex['id']}"
    assert _notifs(client, demo(PCF_PC), "EXERCICE_AVIS_DEMANDE")
    assert client.get(url, headers=autre_apc).status_code == 404
    # --- Avis de la Protection civile, puis arrêt par l'autorité.
    assert client.post(f"{url}/avis", headers=autre_pcf, json={"avis": "favorable"}).status_code == 404
    assert client.post(f"{url}/avis", headers=pcf_pc, json={"avis": "favorable"}).status_code == 200
    assert _notifs(client, demo(APC), "EXERCICE_AVIS_DONNE")
    assert client.post(f"{url}/arreter", headers=autre_apc).status_code == 404
    assert client.post(f"{url}/arreter", headers=apc).status_code == 200
    assert _notifs(client, demo(PCF_PC), "EXERCICE_ARRETE")
    # --- Lancement le jour prévu par le pilote (SG, lot 1), puis plan d'exercice par le vrai circuit.
    jour(date(2026, 12, 1))
    assert client.post(f"{url}/lancer", headers=autre_apc, json={}).status_code in (403, 404)
    res = client.post(f"{url}/lancer", headers=auth(demo("sg.elkseur")), json={})
    assert res.status_code == 200, res.text
    pex, sid_ex, iid_ex = plan_par_le_circuit(client, demo, ex["id"], "C2")
    plan_ex = client.get(f"/api/plans/{pex}", headers=apc).json()
    assert plan_ex["exercice"] is True and plan_ex["type"]["code"] == "C2"
    assert client.get(f"/api/plans/{pex}", headers=autre_apc).status_code in (403, 404)
    # La page publique ne montre que la crise réelle.
    publics = [p["plan"]["id"] for p in client.get("/api/situation/publique").json()["plans"]]
    assert reel in publics and pex not in publics
    # Les modules sont prévenus comme d'un exercice ; le public ne reçoit rien.
    assert all(n["message"].startswith("[EXERCICE]") for n in _notifs(client, demo(PCF_PC), "PLAN_DECLENCHE")
               if n["objet_id"] == pex)
    assert any(n["objet_id"] == pex for n in _notifs(client, demo(PCF_PC), "PLAN_DECLENCHE"))

    # --- Pendant l'exercice, la crise réelle continue : une intervention réelle et son point de situation.
    iid = _signalement_et_intervention(client, demo)
    assert client.post(f"/api/plans/{reel}/points-situation", headers=auth(demo(PCO_PC)), json=POINT).status_code in (200, 201)
    # Rien n'est mêlé : la main courante de l'exercice n'a ni l'intervention ni le point de la crise réelle.
    from app.modules.plans.main_courante import MainCouranteService

    lignes_reelles = {j.id for j in _journal("INTERVENTION_LANCEE", "SIGNALEMENT_CREE", "SIGNALEMENT_CONFIRME")
                      if j.objet_type in ("intervention", "signalement")}
    assert lignes_reelles
    assert not lignes_reelles & {e.id for e in MainCouranteService(db).entrees(db.get(Plan, pex), rapport=True)}
    assert lignes_reelles & {e.id for e in MainCouranteService(db).entrees(db.get(Plan, reel), rapport=True)}
    assert client.get(f"/api/plans/{pex}/main-courante", headers=apc).status_code == 200
    assert client.get(f"/api/plans/{pex}/points-situation", headers=apc).json() == []
    assert len(client.get(f"/api/plans/{reel}/points-situation", headers=apc).json()) == 1

    # --- Levée de l'exercice : rapport relié à l'exercice programmé, sans les données de la crise réelle.
    assert client.post(f"/api/plans/{pex}/phase", headers=apc, json={"phase": "rehabilitation"}).status_code == 200
    _remettre(client, demo, pex)
    res = client.post(f"/api/plans/{pex}/lever", headers=apc, json={"motif": "Fin de la simulation."})
    assert res.status_code == 200, res.text
    lu = client.get(url, headers=apc).json()
    assert lu["rapport_id"] and lu["plan_actif"] is False
    contenu = client.get(f"/api/rapports/{lu['rapport_id']}", headers=apc).json()["contenu"]
    assert contenu["exercice"] is True and contenu["exercice_programme"]["id"] == ex["id"]
    # Lot 1 : seule l'intervention de l'exercice (jamais celle de la crise réelle).
    assert contenu["interventions"]["total"] == 1
    assert contenu["points_situation"]["total"] == 0
    assert client.get(f"/api/rapports/{lu['rapport_id']}", headers=autre_apc).status_code in (403, 404)
    assert client.get(f"/api/rapports/{lu['rapport_id']}/pdf", headers=apc).content.startswith(b"%PDF")
    # Le public n'a reçu aucune notification de l'exercice, ni au lancement ni à la levée.
    citoyen = client.get("/api/notifications", headers=auth(demo(CITOYEN)), params={"limit": 200}).json()
    assert not [n for n in citoyen if n["objet_type"] == "plan" and n["objet_id"] == pex]
    assert not [n for n in citoyen if n["message"].startswith("[EXERCICE]")]
    assert len(citoyen) >= notes_citoyen_avant
    # La crise réelle est toujours active ; le journal de l'exercice porte son marqueur.
    assert client.get(f"/api/plans/{reel}", headers=apc).json()["etat"] != "leve"
    lignes = [j for j in _journal("PLAN_DECLENCHE", "PLAN_LEVE") if j.objet_id == pex]
    assert lignes and all(j.details.get("exercice") is True for j in lignes)


# ---------------------------------------------------------------------- 3. représentant de l'autorité


def test_le_representant_conduit_la_crise_au_nom_du_president_de_l_apc(client, demo, jour):
    """Le P/APC d'El Kseur, en déplacement, délègue au SG : le SG conduit la crise en son nom (journal « au nom de »),
    le P/APC est informé de chaque acte ; rien hors d'El Kseur, plus rien après la révocation."""
    apc, sg, autre_apc = auth(demo(APC)), auth(demo(SG)), auth(demo(AUTRE_APC))
    fin = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    # L'autorité d'une autre commune ne délègue pas au SG d'El Kseur ; le SG ne se délègue rien.
    corps = {"delegue_id": _id(client, demo(SG)), "fin": fin, "motif": "deplacement"}
    assert client.post("/api/delegations", headers=autre_apc, json=corps).status_code == 422
    assert client.post("/api/delegations", headers=sg, json=corps).status_code == 403
    res = client.post("/api/delegations", headers=apc, json=corps)
    assert res.status_code == 201, res.text
    delegation = res.json()
    id_apc = _id(client, demo(APC))

    # Le SG déclenche le plan inondation avec sa zone d'évacuation, au nom du P/APC.
    res = client.post("/api/plans", headers=sg, json={"type_code": "C2", "motif": "Crue de l'oued Soummam.",
                                                       "evacuation": EVACUATION, "exercice": False})
    assert res.status_code == 201, res.text
    pid = res.json()["id"]
    # Gravité, point au niveau supérieur, passage en relèvement : tout au nom du P/APC.
    res = client.post(f"/api/plans/{pid}/gravite", headers=sg,
                      json={"gravite": "critique", "motif_code": "victimes", "precision": "Maisons inondées."})
    assert res.status_code == 200, res.text
    res = client.post(f"/api/plans/{pid}/points-superieurs", headers=sg, json={"motif_code": "evolution", "precision": ""})
    assert res.status_code == 201, res.text
    res = client.post(f"/api/plans/{pid}/phase", headers=sg, json={"phase": "rehabilitation"})
    assert res.status_code == 200, res.text
    for action in ("PLAN_DECLENCHE", "EVACUATION_DECIDEE", "PLAN_GRAVITE", "POINT_SUPERIEUR", "PLAN_PHASE"):
        # (le passage en relèvement envoie aussi un point automatique, sans auteur : on prend la ligne du SG)
        ligne = [j for j in _journal(action) if j.objet_id == pid and j.acteur_id is not None][-1]
        assert ligne.acteur_id == _id(client, demo(SG)), action
        assert ligne.details.get("au_nom_de_id") == id_apc, action
    # Le P/APC est informé des actes de son représentant ; le SG ne reçoit pas ces avis.
    actes = [n for n in _notifs(client, demo(APC), "ACTE_REPRESENTANT") if n["objet_id"] == pid]
    assert len(actes) >= 3
    assert _notifs(client, demo(SG), "ACTE_REPRESENTANT") == []
    assert _notifs(client, demo(AUTRE_APC), "ACTE_REPRESENTANT") == []

    # Rien sur le plan d'une autre commune.
    autre = client.post("/api/plans", headers=autre_apc, json={"type_code": "C2", "motif": "Crue à Béjaïa.",
                                                                "evacuation": EVACUATION, "exercice": False})
    assert autre.status_code == 201, autre.text
    res = client.post(f"/api/plans/{autre.json()['id']}/gravite", headers=sg,
                      json={"gravite": "critique", "motif_code": "victimes", "precision": ""})
    assert res.status_code in (403, 404)

    # Révocation : le SG ne conduit plus la crise, le P/APC si.
    assert client.post(f"/api/delegations/{delegation['id']}/revoquer", headers=apc).status_code == 200
    res = client.post(f"/api/plans/{pid}/points-superieurs", headers=sg, json={"motif_code": "evolution", "precision": ""})
    assert res.status_code == 403
    assert client.get(f"/api/plans/{pid}", headers=sg).status_code == 403
    assert client.get(f"/api/plans/{pid}", headers=apc).json()["peut_gerer"] is True
