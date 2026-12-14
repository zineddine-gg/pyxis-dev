"""Suite 2 : relecture croisée de L1, L2 et L4. Un test par correction confirmée."""

from sqlalchemy import select

from app.core import database
from app.modules.journal.models import Journal
from tests.conftest import auth, evac_decl

APC, PCO_PC = "apc.elkseur", "resp.m1.elkseur"
POINT = {"deces": 0, "blesses": 0, "disparus": 0, "sinistres": 1, "heberges": 0,
         "precision_moyens": "", "besoins_modules": []}


def _journal(objet_id: int) -> list[Journal]:
    with database.new_session() as db:
        return list(db.scalars(select(Journal).where(Journal.objet_type == "plan", Journal.objet_id == objet_id)))


def test_toute_action_sur_un_plan_d_exercice_porte_le_marqueur(client, demo, jour):
    """CONSIGNES.md : chaque action porte le marqueur d'exercice du plan. Les points de situation, les points au niveau
    supérieur et les évacuations décidées pendant le plan l'oubliaient ; un plan réel n'en porte pas."""
    apc, pco = auth(demo(APC)), auth(demo(PCO_PC))
    ids = {}
    for exercice in (True, False):
        type_code = "C2" if exercice else "C4"
        res = client.post("/api/plans", headers=apc, json={**evac_decl(type_code), "type_code": type_code,
                                                           "motif": "Essai.", "exercice": exercice})
        assert res.status_code == 201, res.text
        pid = ids[exercice] = res.json()["id"]
        assert client.post(f"/api/plans/{pid}/points-situation", headers=pco, json=POINT).status_code in (200, 201)
        res = client.post(f"/api/plans/{pid}/points-superieurs", headers=apc, json={"motif_code": "evolution", "precision": ""})
        assert res.status_code == 201, res.text
    lignes = _journal(ids[True])
    actions = {j.action for j in lignes}
    assert {"PLAN_DECLENCHE", "POINT_SITUATION", "POINT_SUPERIEUR"} <= actions
    assert all(j.details.get("exercice") is True for j in lignes), [j.action for j in lignes if not j.details.get("exercice")]
    assert not any(j.details.get("exercice") for j in _journal(ids[False]))


# ---------------------------------------------------------------------- L1 / L4 : renforts traités deux fois


def _intervention_avec_renfort(client, demo) -> tuple[int, int]:
    from app.modules.organismes.models import Module
    from tests.conftest import territoire_id

    citoyen = demo("citoyen.elkseur")
    res = client.post("/api/signalements", headers=auth(citoyen), data={
        "categorie": "incendie_foret", "description": "Le feu avance vers la route nationale.",
        "commune_id": str(territoire_id(client, citoyen, "El Kseur")), "latitude": "36.68", "longitude": "4.85",
    })
    sid = res.json()["id"]
    pco = auth(demo(PCO_PC))
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=pco, json={"gravite": 3}).status_code == 200
    agent = client.get("/api/auth/me", headers=auth(demo("agent.m1.elkseur"))).json()["id"]
    iid = client.post("/api/interventions", headers=pco, json={"signalement_id": sid, "agents": [agent]}).json()["id"]
    with database.new_session() as db:
        module_id = db.scalar(select(Module.id).where(Module.numero == 2))
    res = client.post(f"/api/interventions/{iid}/renforts", headers=pco, json={
        "renforts": [{"module_id": module_id, "missions": [{"texte": "Fermez la route."}]}], "urgence": "immediat"})
    assert res.status_code == 200, res.text
    appui = next(a for a in res.json()["appuis"] if a["module"]["numero"] == 2)
    return iid, appui["id"]


def _pendant_la_lecture(monkeypatch, methode: str, **valeurs):
    """Entre la lecture de la demande par la route et son écriture, une autre transaction la traite (tâche des relances
    qui la transmet d'office, ou autre PCF qui répond)."""
    from sqlalchemy import update

    from app.modules.interventions.models import DemandeAppui
    from app.modules.renforts.service import RenfortService

    origine = getattr(RenfortService, methode)

    def lire_puis_course(self, renfort_id, user):
        appui = origine(self, renfort_id, user)
        with database.new_session() as autre:
            autre.execute(update(DemandeAppui).where(DemandeAppui.id == renfort_id).values(**valeurs))
            autre.commit()
        return appui

    monkeypatch.setattr(RenfortService, methode, lire_puis_course)


def _compter(action: str) -> int:
    with database.new_session() as db:
        return len(list(db.scalars(select(Journal).where(Journal.action == action))))


def test_validation_du_pcf_pendant_la_transmission_d_office(client, demo, monkeypatch):
    """La tâche des relances transmet d'office la demande pendant que le PCF la valide : 409, pas de seconde
    transmission ni de « validé par le PCF » sur une demande déjà partie."""
    iid, rid = _intervention_avec_renfort(client, demo)
    _pendant_la_lecture(monkeypatch, "_a_valider", etat="envoyee", validation="sans_reponse")
    res = client.post(f"/api/demandes-renfort/{rid}/valider", headers=auth(demo("pcf.elkseur")))
    assert res.status_code == 409, res.text
    res = client.post(f"/api/demandes-renfort/{rid}/rejeter", headers=auth(demo("pcf.elkseur")),
                      json={"motif_code": "moyens_suffisants", "precision": ""})
    assert res.status_code == 409, res.text
    assert _compter("RENFORT_VALIDE") == 0 and _compter("RENFORT_REJETE") == 0
    with database.new_session() as db:
        from app.modules.interventions.models import DemandeAppui

        appui = db.get(DemandeAppui, rid)
        assert (appui.etat, appui.validation, appui.valide_par_id) == ("envoyee", "sans_reponse", None)


def test_deux_reponses_au_meme_renfort(client, demo, monkeypatch):
    """Le PCF du module demandé envoie ses agents pendant qu'une autre réponse arrive : 409, le module n'est pas engagé
    deux fois et la demande garde la première réponse."""
    iid, rid = _intervention_avec_renfort(client, demo)
    assert client.post(f"/api/demandes-renfort/{rid}/valider", headers=auth(demo("pcf.elkseur"))).status_code == 200
    autre = client.get("/api/auth/me", headers=auth(demo("pcf.m2.elkseur"))).json()["id"]
    _pendant_la_lecture(monkeypatch, "_a_decider", etat="refusee", repondu_par_id=autre)
    agent = client.get("/api/auth/me", headers=auth(demo("agent.m2.elkseur"))).json()["id"]
    res = client.post(f"/api/demandes-renfort/{rid}/envoyer", headers=auth(demo("pcf.m2.elkseur")),
                      json={"agents": [agent], "moyens": []})
    assert res.status_code == 409, res.text
    assert _compter("RENFORT_ACCEPTE") == 0


def test_deux_reponses_a_la_meme_demande_interne(client, demo, monkeypatch):
    """L4 : le PCF envoie ses agents pendant que la demande interne est annulée (intervention close) ou reçoit une autre
    réponse : 409, aucun agent affecté."""
    from sqlalchemy import update

    from app.modules.demandes_pcf.models import DemandeInterne
    from app.modules.demandes_pcf.service import DemandeInterneService
    from tests.test_circuit_pcf_a_pcf import _signalement_et_intervention

    iid = _signalement_et_intervention(client, demo)
    res = client.post(f"/api/interventions/{iid}/demandes-internes", headers=auth(demo(PCO_PC)), json={
        "nb_agents": 1, "moyens": [], "motif_code": "effectifs_insuffisants", "precision": ""})
    assert res.status_code == 201, res.text
    did = res.json()["id"]
    origine = DemandeInterneService._a_traiter

    def lire_puis_course(self, demande_id, pcf):
        demande = origine(self, demande_id, pcf)
        with database.new_session() as autre:
            autre.execute(update(DemandeInterne).where(DemandeInterne.id == demande_id).values(etat="annulee"))
            autre.commit()
        return demande

    monkeypatch.setattr(DemandeInterneService, "_a_traiter", lire_puis_course)
    agent = client.get("/api/auth/me", headers=auth(demo("agent2.m1.elkseur"))).json()["id"]
    res = client.post(f"/api/demandes-internes/{did}/envoyer", headers=auth(demo("pcf.elkseur")), json={"agents": [agent]})
    assert res.status_code == 409, res.text
    assert _compter("DEMANDE_INTERNE_SERVIE") == 0
    intervention = client.get(f"/api/interventions/{iid}", headers=auth(demo(PCO_PC))).json()
    assert agent not in {a["agent"]["id"] for a in intervention["affectations"]}


def test_deux_restitutions_de_la_meme_requisition(client, demo, monkeypatch):
    """L4 : une restitution arrive pendant qu'une autre est en cours : 409, une seule ligne au journal."""
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import update

    from app.modules.requisitions.models import Requisition
    from app.modules.requisitions.service import RequisitionService
    from tests.test_requisitions_moyens import _enregistrer, _plan

    pid = _plan(client, demo)
    rid = _enregistrer(client, demo(APC), pid).json()["id"]
    origine = RequisitionService._requisition

    def lire_puis_course(self, requisition_id, user):
        lu = origine(self, requisition_id, user)
        with database.new_session() as autre:
            autre.execute(update(Requisition).where(Requisition.id == requisition_id).values(
                restitue_le=datetime.now(UTC) - timedelta(minutes=1), etat_retour_code="bon_etat"))
            autre.commit()
        return lu

    monkeypatch.setattr(RequisitionService, "_requisition", lire_puis_course)
    res = client.post(f"/api/requisitions/{rid}/restituer", headers=auth(demo(APC)), json={"etat_retour": "endommage",
                                                                                         "precision": "Chenille cassée"})
    assert res.status_code == 409, res.text
    assert _compter("REQUISITION_RESTITUEE") == 0
