"""Relecture des lots 0 et 1 (18/12) : un test par défaut corrigé.

Règles du chef de projet (18/12) : un vrai signalement ou un vrai plan passe toujours avant un exercice ; pendant un
exercice, l'IA qui AIDE est muette ; les modules d'un plan sont ceux prévus pour le type. Le reste est un choix de
l'application (voir les commentaires du code). Jeu de démonstration (El Kseur, Béjaïa) ; date du jour fixée."""

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core import database
from app.modules.conseil_ia import regles
from app.modules.evacuations.service import EvacuationService
from app.modules.exercices.models import ExerciceProgramme
from app.modules.exercices.service import ExerciceService, journal_de_l_exercice
from app.modules.interventions.models import MissionRenfort
from app.modules.journal.service import journaliser
from app.modules.organismes.models import Module
from app.modules.plans.models import DemandeDeclenchement, Participation, Plan
from app.modules.rapports.models import CompteRenduModule
from app.modules.signalements.models import Signalement
from app.modules.territoires.models import Territoire
from tests.conftest import EVAC_DECL, auth, territoire_id
from tests.levee import remettre_comptes_rendus
from tests.test_lot1_exercice_comme_en_vrai import (
    APC, CITOYEN, EX, PCF_PC, PCO_PC, SG, _circuit_jusqu_au_plan, _exercice_lance, _id, _notifs, _signalement_exercice,
    _signalement_reel,
)

URL_ZONES = "/api/zones-risque"
BERCHICHE = "Cité des Martyrs (Berchiche)"
M2 = "resp.m2.elkseur"
AGENT = "agent.m1.elkseur"


@pytest.fixture(autouse=True)
def _date_fixe(jour):
    return jour


def _intervention_exercice(client, demo, ex_id) -> tuple[int, int]:
    """Signalement d'exercice confirmé, intervention lancée avec l'agent du module 1. Renvoie (signalement, intervention)."""
    sid = _signalement_exercice(client, demo, ex_id)
    pc = auth(demo(PCO_PC))
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=pc, json={"gravite": 3}).status_code == 200
    res = client.post("/api/interventions", headers=pc,
                      json={"signalement_id": sid, "agents": [_id(client, demo(AGENT))]})
    assert res.status_code == 201, res.text
    return sid, res.json()["id"]


def _lever(client, demo, pid) -> None:
    apc = auth(demo(APC))
    remettre_comptes_rendus(pid)
    assert client.post(f"/api/plans/{pid}/phase", headers=apc, json={"phase": "rehabilitation"}).status_code == 200
    remettre_comptes_rendus(pid)
    assert client.post(f"/api/plans/{pid}/lever", headers=apc, json={"motif": "Fin de l'exercice."}).status_code == 200


# ---------------------------------------------------------------------- 1. agent pris par l'exercice : écrans du réel


def test_un_agent_pris_par_l_exercice_reste_cochable_pour_le_reel(client, demo, jour):
    ex_id = _exercice_lance(client, demo, jour)
    _intervention_exercice(client, demo, ex_id)
    agent = _id(client, demo(AGENT))
    (ligne,) = [a for a in client.get("/api/module/agents", headers=auth(demo(PCO_PC))).json() if a["id"] == agent]
    # Toutes missions : 1 (une mission d'exercice reste grisée) ; missions réelles : 0 (cochable pour le réel).
    assert (ligne["taches_en_cours"], ligne["taches_reelles"]) == (1, 0)
    res = client.get("/api/demandes-pcf/ressources", headers=auth(demo(PCF_PC)))
    assert res.status_code == 200, res.text
    (choix,) = [a for a in res.json()["agents"] if a["id"] == agent]
    assert (choix["occupe"], choix["occupe_reel"]) == (True, False)


# ---------------------------------------------------------------------- 2. vraie zone pendant un exercice


def _zone(client, demo) -> int:
    zones = client.get(URL_ZONES, headers=auth(demo("wali"))).json()
    return next(z["id"] for z in zones if z["libelle"] == BERCHICHE and z["territoire"] == "El Kseur")


def _surveiller(client, demo, zid) -> None:
    res = client.post(f"{URL_ZONES}/{zid}/surveillance", headers=auth(demo(PCO_PC)), json={
        "etat": "surveillee", "motif_code": "autre", "precision": "Crue annoncée pour la nuit.", "etat_actuel": "normale"})
    assert res.status_code == 200, res.text


def test_pendant_un_exercice_une_vraie_zone_ne_se_ferme_que_confirmee_reelle(client, demo, jour):
    zid = _zone(client, demo)
    _surveiller(client, demo, zid)
    _exercice_lance(client, demo, jour)
    lu = client.get(f"{URL_ZONES}/{zid}/surveillance", headers=auth(demo(PCO_PC))).json()
    assert lu["exercice_en_cours"] is True
    demande = {"motif_code": "danger_immediat", "precision": "", "etat_actuel": "surveillee"}
    # Sans confirmation : refusé (le jeu passe par le périmètre de la coordination), aucun citoyen prévenu.
    res = client.post(f"{URL_ZONES}/{zid}/demande-interdiction", headers=auth(demo(PCO_PC)), json=demande)
    assert res.status_code == 409 and "périmètre" in res.json()["detail"]
    res = client.post(f"{URL_ZONES}/{zid}/surveillance", headers=auth(demo(M2)), json={
        "etat": "interdite", "motif_code": "autre", "precision": "Fermeture.", "etat_actuel": "surveillee",
        "mesures": ["patrouilles"]})
    assert res.status_code == 409
    assert _notifs(client, demo(CITOYEN), "ZONE_INTERDITE_CITOYENS") == []
    # Une vraie fermeture, confirmée réelle, passe (le réel n'est jamais bloqué).
    res = client.post(f"{URL_ZONES}/{zid}/demande-interdiction", headers=auth(demo(PCO_PC)),
                      json={**demande, "fermeture_reelle": True})
    assert res.status_code == 200, res.text


# ---------------------------------------------------------------------- 3. brouillon IA du compte rendu


def test_le_brouillon_ia_du_compte_rendu_est_muet_pendant_l_exercice(client, demo, jour):
    _, _, _, pid = _circuit_jusqu_au_plan(client, demo, jour)
    # Le compte rendu de l'urgence est demandé au passage en relèvement : le plan d'exercice reste actif.
    remettre_comptes_rendus(pid)
    assert client.post(f"/api/plans/{pid}/phase", headers=auth(demo(APC)),
                       json={"phase": "rehabilitation"}).status_code == 200
    with database.new_session() as db:
        cr = db.scalars(select(CompteRenduModule).join(Module, CompteRenduModule.module_id == Module.id).where(
            CompteRenduModule.plan_id == pid, CompteRenduModule.phase == "urgence", Module.numero == 1)).first()
        cr_id = cr.id
    res = client.post(f"/api/comptes-rendus/{cr_id}/brouillon-ia", headers=auth(demo(PCF_PC)), json={"langue": "fr"})
    assert res.status_code == 409, res.text
    lus = client.get("/api/comptes-rendus", headers=auth(demo(PCF_PC))).json()
    assert any(c["id"] == cr_id and c["plan_exercice"] is True for c in lus)


# ---------------------------------------------------------------------- 4. vrai plan direct pendant l'exercice


def test_un_vrai_plan_declenche_directement_invite_l_autorite_et_le_pilote(client, demo, jour):
    ex_id = _exercice_lance(client, demo, jour)
    _signalement_exercice(client, demo, ex_id)
    res = client.post("/api/plans", headers=auth(demo(APC)),
                      json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Vrai feu de forêt.", "exercice": False})
    assert res.status_code == 201, res.text
    for compte in (APC, SG):  # l'autorité (peut interrompre) et le pilote (peut terminer)
        (n,) = _notifs(client, demo(compte), "EXERCICE_A_ARRETER")
        assert n["objet_type"] == "exercice" and n["objet_id"] == ex_id


# ---------------------------------------------------------------------- 5. fin : demandes d'exercice closes


def test_la_fin_de_l_exercice_refuse_ses_demandes_en_attente(client, demo, jour):
    ex_id = _exercice_lance(client, demo, jour)
    _, iid = _intervention_exercice(client, demo, ex_id)
    pc = auth(demo(PCO_PC))
    assert client.post(f"/api/interventions/{iid}/hors-controle", headers=pc,
                       json={"motif": "La situation simulée dépasse nos moyens."}).status_code == 200
    res = client.post(f"/api/interventions/{iid}/demande-plan", headers=auth(demo(PCF_PC)),
                      json={"motif": "Le PCO est dépassé (exercice)."})
    assert res.status_code == 200, res.text
    demande_id = res.json()["demande"]["id"]
    res = client.post(f"{EX}/{ex_id}/terminer", headers=auth(demo(SG)))
    assert res.status_code == 200, res.text
    with database.new_session() as db:
        demande = db.get(DemandeDeclenchement, demande_id)
        assert demande.etat == "refusee" and "Exercice terminé" in demande.motif_refus
    # Plus aucun plan d'exercice ne peut naître de cette demande.
    res = client.post(f"/api/demandes/{demande_id}/traiter", headers=auth(demo(APC)),
                      json={"accepter": True, "evacuation": EVAC_DECL})
    assert res.status_code == 409


def test_une_demande_d_un_exercice_termine_ne_declenche_plus(client, demo, jour):
    ex_id = _exercice_lance(client, demo, jour)
    _, iid = _intervention_exercice(client, demo, ex_id)
    assert client.post(f"/api/interventions/{iid}/hors-controle", headers=auth(demo(PCO_PC)),
                       json={"motif": "La situation simulée dépasse nos moyens."}).status_code == 200
    res = client.post(f"/api/interventions/{iid}/demande-plan", headers=auth(demo(PCF_PC)),
                      json={"motif": "Le PCO est dépassé (exercice)."})
    demande_id = res.json()["demande"]["id"]
    with database.new_session() as db:  # exercice fini par un autre chemin : la demande est restée en attente
        db.get(ExerciceProgramme, ex_id).termine_le = datetime.now(UTC)
        db.commit()
    res = client.post(f"/api/demandes/{demande_id}/traiter", headers=auth(demo(APC)),
                      json={"accepter": True, "evacuation": EVAC_DECL})
    assert res.status_code == 409 and "terminé" in res.json()["detail"]


# ---------------------------------------------------------------------- 6. l'autorité interrompt l'exercice


def test_l_autorite_invitee_peut_interrompre_l_exercice(client, demo, jour):
    ex_id = _exercice_lance(client, demo, jour)
    sid = _signalement_exercice(client, demo, ex_id)
    # Un vrai feu confirmé : l'autorité ET le pilote sont invités à arrêter l'exercice.
    reel = _signalement_reel(client, demo)
    assert client.post(f"/api/signalements/{reel}/confirmer", headers=auth(demo(PCO_PC)),
                       json={"gravite": 3}).status_code == 200
    assert len(_notifs(client, demo(SG), "EXERCICE_A_ARRETER")) == 1
    lu = client.get(f"{EX}/{ex_id}", headers=auth(demo(APC))).json()
    assert lu["peut_interrompre"] is True
    assert client.get(f"{EX}/{ex_id}", headers=auth(demo(SG))).json()["peut_interrompre"] is False
    assert client.post(f"{EX}/{ex_id}/interrompre", headers=auth(demo(SG))).status_code == 403
    assert client.post(f"{EX}/{ex_id}/interrompre", headers=auth(demo("apc.bejaia"))).status_code == 404
    res = client.post(f"{EX}/{ex_id}/interrompre", headers=auth(demo(APC)))
    assert res.status_code == 200, res.text
    assert res.json()["fin"] == "interrompue" and res.json()["en_cours"] is False
    with database.new_session() as db:
        assert db.get(Signalement, sid).statut == "clos"


# ---------------------------------------------------------------------- 7. bouton « Terminer » après la levée


def test_apres_la_levee_l_exercice_reste_en_cours_jusqu_a_sa_fin(client, demo, jour):
    ex_id, _, _, pid = _circuit_jusqu_au_plan(client, demo, jour)
    _lever(client, demo, pid)
    lu = client.get(f"{EX}/{ex_id}", headers=auth(demo(SG))).json()
    # Le bloc du pilote (avec « Terminer ») reste affiché : en cours, jeu fini, plus de plan actif.
    assert (lu["en_cours"], lu["jeu_fini"], lu["plan_actif"], lu["pilote"]) == (True, True, False, True)
    commune = territoire_id(client, demo(CITOYEN), "El Kseur")
    res = client.post(f"{EX}/{ex_id}/signalements", headers=auth(demo(SG)), json={
        "categorie": "incendie_foret", "description": "Feu simulé après la levée (refusé).", "commune_id": commune})
    assert res.status_code == 409
    res = client.post(f"{EX}/{ex_id}/terminer", headers=auth(demo(SG)))
    assert res.status_code == 200 and res.json()["fin"] == "terminee"


# ---------------------------------------------------------------------- 8. type d'un signalement d'exercice figé


def test_le_type_d_un_signalement_d_exercice_ne_change_pas(client, demo, jour):
    ex_id = _exercice_lance(client, demo, jour)
    sid = _signalement_exercice(client, demo, ex_id)
    pc = auth(demo(PCO_PC))
    res = client.post(f"/api/signalements/{sid}/confirmer", headers=pc, json={"gravite": 3, "categorie": "inondation"})
    assert res.status_code == 409
    assert client.post(f"/api/signalements/{sid}/confirmer", headers=pc, json={"gravite": 3}).status_code == 200
    res = client.post(f"/api/signalements/{sid}/corriger-type", headers=pc,
                      json={"categorie": "inondation", "motif": "photo", "precision": ""})
    assert res.status_code in (409, 422)
    with database.new_session() as db:
        assert db.get(Signalement, sid).type_code == "C4"


# ---------------------------------------------------------------------- 9. un seul exercice d'un type à la fois


def test_plan_d_exercice_direct_et_exercice_programme_ne_se_melangent_pas(client, demo, jour):
    ex_id = _exercice_lance(client, demo, jour)
    # Exercice programmé C4 en cours : un plan d'exercice C4 direct est refusé (il bloquerait son circuit).
    res = client.post("/api/plans", headers=auth(demo(APC)),
                      json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Exercice direct.", "exercice": True})
    assert res.status_code == 409, res.text
    # Le circuit de l'exercice programmé arrive jusqu'à son plan.
    _intervention_exercice(client, demo, ex_id)


def test_un_plan_d_exercice_direct_empeche_le_lancement_d_un_exercice_programme(client, demo, jour):
    res = client.post("/api/plans", headers=auth(demo(APC)),
                      json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Exercice direct.", "exercice": True})
    assert res.status_code == 201, res.text
    res = client.post(EX, headers=auth(demo(APC)), json={"date_prevue": "2026-12-01", "type_code": "C4"})
    url = f"{EX}/{res.json()['id']}"
    assert client.post(f"{url}/avis", headers=auth(demo(PCF_PC)), json={"avis": "favorable"}).status_code == 200
    assert client.post(f"{url}/arreter", headers=auth(demo(APC))).status_code == 200
    jour(date(2026, 12, 1))
    res = client.post(f"{url}/lancer", headers=auth(demo(SG)), json={})
    assert res.status_code == 409 and "autre exercice" in res.json()["detail"]


# ---------------------------------------------------------------------- 10. anomalie « agent déjà occupé »


def test_une_participation_d_exercice_n_est_pas_une_anomalie_du_plan_reel(client, demo):
    res = client.post("/api/plans", headers=auth(demo(APC)),
                      json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Exercice.", "exercice": True})
    exercice_id = res.json()["id"]
    res = client.post("/api/plans", headers=auth(demo(APC)),
                      json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Vrai feu.", "exercice": False})
    reel_id = res.json()["id"]
    agent = _id(client, demo(AGENT))
    with database.new_session() as db:
        module = db.scalar(select(Module.id).where(Module.numero == 1))
        for pid in (exercice_id, reel_id):
            p = db.scalar(select(Participation).where(Participation.plan_id == pid, Participation.agent_id == agent))
            if p is None:
                p = Participation(plan_id=pid, agent_id=agent, module_id=module)
                db.add(p)
            p.etat = "confirme"
        db.commit()
        maintenant = datetime.now(UTC)
        assert regles.r_agent_deja_occupe(db, db.get(Plan, reel_id), maintenant) == []
        # Côté exercice, le plan réel compte toujours (l'agent est pris par le réel).
        assert [c.regle for c in regles.r_agent_deja_occupe(db, db.get(Plan, exercice_id), maintenant)] == [
            "agent_deja_occupe"]


# ---------------------------------------------------------------------- 11. rappel « exercice resté ouvert »


def test_un_exercice_reste_ouvert_est_rappele_au_pilote(client, demo, jour):
    ex_id = _exercice_lance(client, demo, jour)
    with database.new_session() as db:
        db.get(ExerciceProgramme, ex_id).lance_le = datetime.now(UTC) - timedelta(hours=13)
        db.commit()
    with database.new_session() as db:
        assert ex_id in [e.id for e in ExerciceService(db).rappeler()]
        db.commit()
    with database.new_session() as db:  # une seule fois
        assert ex_id not in [e.id for e in ExerciceService(db).rappeler()]
    rappels = [n for n in _notifs(client, demo(SG), "EXERCICE_RAPPEL") if "ouvert depuis" in n["message"]]
    assert len(rappels) == 1


# ---------------------------------------------------------------------- 12. chronologie : missions des renforts


def test_les_missions_des_renforts_entrent_dans_la_chronologie(client, demo, jour):
    ex_id, _, _, _ = _circuit_jusqu_au_plan(client, demo, jour)
    with database.new_session() as db:
        mission = db.scalars(select(MissionRenfort).order_by(MissionRenfort.id.desc())).first()
        ligne = journaliser(db, None, "MISSION_MAJ", "mission", mission.id, etat="faite", renfort=mission.appui_id)
        db.commit()
        assert ligne.details.get("exercice") is True and ligne.details.get("exercice_id") == ex_id
        exercice = db.get(ExerciceProgramme, ex_id)
        assert "MISSION_MAJ" in [j.action for j in journal_de_l_exercice(db, exercice)]


# ---------------------------------------------------------------------- 13. zone réelle sans signalement d'exercice


def test_les_signalements_d_exercice_ne_comptent_pas_dans_une_vraie_zone(client, demo, jour):
    zid = _zone(client, demo)
    _surveiller(client, demo, zid)
    ex_id = _exercice_lance(client, demo, jour)
    zone = next(z for z in client.get(URL_ZONES, headers=auth(demo("wali"))).json() if z["id"] == zid)
    commune = territoire_id(client, demo(CITOYEN), "El Kseur")
    point = {"latitude": zone.get("latitude") or 36.68, "longitude": zone.get("longitude") or 4.85}
    res = client.post(f"{EX}/{ex_id}/signalements", headers=auth(demo(SG)), json={
        "categorie": "incendie_foret", "description": "Feu simulé dans la cité (exercice).", "commune_id": commune,
        **point})
    assert res.status_code == 201, res.text
    sid = res.json()["id"]
    res = client.post("/api/signalements", headers=auth(demo(CITOYEN)), data={
        "categorie": "incendie_foret", "description": "Un vrai feu dans la cité.", "commune_id": str(commune),
        "latitude": str(point["latitude"]), "longitude": str(point["longitude"])})
    assert res.status_code == 201, res.text
    reel = res.json()["id"]
    res = client.get(f"{URL_ZONES}/{zid}/signalements", headers=auth(demo(PCO_PC)))
    assert res.status_code == 200, res.text
    ids = [s["id"] for s in res.json()["items"]]
    # Le vrai signalement compte ; celui de l'exercice, au même endroit, non.
    assert reel in ids and sid not in ids
    lu = client.get(f"{URL_ZONES}/{zid}/surveillance", headers=auth(demo(PCO_PC))).json()
    assert lu["signalements"] == len(ids)


# ---------------------------------------------------------------------- 14. évacuation en relèvement


def test_une_evacuation_en_releve_ne_previent_pas_le_module_1_non_mobilise(client, demo):
    apc = auth(demo(APC))
    res = client.post("/api/plans", headers=apc,
                      json={"evacuation": EVAC_DECL, "type_code": "C4", "motif": "Vrai feu.", "exercice": False})
    pid = res.json()["id"]
    remettre_comptes_rendus(pid)
    assert client.post(f"/api/plans/{pid}/phase", headers=apc, json={"phase": "rehabilitation"}).status_code == 200
    with database.new_session() as db:
        service = EvacuationService(db)
        plan = db.get(Plan, pid)
        actifs = service.modules_mobilises(plan)
        assert 1 not in actifs
        # Suite 11, tâche 84 : tous les modules mobilisés sont prévenus d'office (le 1 n'en est pas en relèvement).
        assert service.modules_prevenus(plan) == sorted(actifs) and 1 not in service._modules([], plan)
        assert 1 not in [m["numero"] for m in service.listes(plan)["modules"]]


# ---------------------------------------------------------------------- 15. position du signalement d'exercice


def test_le_signalement_d_exercice_sans_point_prend_le_centre_de_la_commune(client, demo, jour):
    ex_id = _exercice_lance(client, demo, jour)
    commune = territoire_id(client, demo(CITOYEN), "El Kseur")
    res = client.post(f"{EX}/{ex_id}/signalements", headers=auth(demo(SG)), json={
        "categorie": "incendie_foret", "description": "Feu simulé sans point choisi.", "commune_id": commune})
    assert res.status_code == 201, res.text
    with database.new_session() as db:
        s = db.get(Signalement, res.json()["id"])
        t = db.get(Territoire, commune)
        assert (s.latitude, s.longitude) == (t.latitude, t.longitude) and s.latitude is not None
