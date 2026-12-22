"""Suite 9, tâche 68 : scénario de l'IA relié au vrai exercice, et moteur d'injection par règles.

Le scénario est généré pour un exercice programmé (type, territoire et modules du programme) ; le pilote le relit et le
valide ; « Démarrer » envoie le signalement de départ d'exercice (route du lot 1) ; les événements prévus partent à
l'heure, comme de vrais objets marqués exercice ; le citoyen ne voit rien.

Jeu de démonstration (El Kseur) ; date du jour fixée (fixture `jour`). Le service d'IA ne répond pas dans les tests :
le serveur écrit alors un scénario par règles ; la conversion d'un scénario de l'IA est testée à part."""

from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.core import database
from app.modules.exercices import scenario as module_scenario
from app.modules.exercices.models import ExerciceInjection, ExerciceProgramme
from app.modules.exercices.scenario import convertir, injecter_dues, scenario_par_regles
from app.modules.signalements.models import Signalement
from tests.conftest import auth
from tests.levee import remettre_comptes_rendus

EX = "/api/exercices"
APC, SG, PCF_PC, PCO_PC = "apc.elkseur", "sg.elkseur", "pcf.elkseur", "resp.m1.elkseur"
CITOYEN = "citoyen.elkseur"

# Scénario au format actuel du service d'IA (`deroule_minute`), avec un module hors du type C4 (5).
SCENARIO_IA = {
    "titre": "Feu de forêt au-dessus du village",
    "objectif_pedagogique": "Tester la chaîne d'alerte.",
    "deroule_minute": [
        {"horaire": "T+00:00", "phase": "Alerte", "evenement": "Départ de feu signalé",
         "modules_impliques": ["Module 1", "Module 5"]},
        {"horaire": "T+00:30", "phase": "Intervention", "evenement": "Le feu gagne du terrain",
         "modules_impliques": ["Module 1", "Module 2"]},
        {"horaire": "T+01:00", "phase": "Intervention", "evenement": "La route nationale est coupée par les fumées",
         "modules_impliques": ["Module 8", "Module 9"]},
        {"horaire": "T+01:30", "phase": "Intervention", "evenement": "Coupure d'électricité dans le quartier",
         "modules_impliques": ["Module 6"]},
        {"horaire": "T+02:30", "phase": "Relèvement", "evenement": "La route reste fermée pour les travaux",
         "modules_impliques": ["Module 8"]},
    ],
}


def test_conversion_garde_les_modules_du_type_et_la_liste_fermee():
    contenu = convertir(SCENARIO_IA, "C4")
    assert set(contenu["modules_retires"]) == {5}
    natures = [(e["phase"], e["nature"], e["minutes"]) for e in contenu["evenements"]]
    # Route coupée au relèvement : impossible en C4 (ni le module 2, ni le 8 dans cette phase) : écartée.
    assert "rehabilitation" not in {phase for phase, _, _ in natures} and contenu["etapes_ecartees"] == 1
    assert natures == [("urgence", "aggravation", 30), ("urgence", "axe_coupe", 60), ("urgence", "reseau_coupe", 90)]
    assert all(e["nature"] in module_scenario.NATURES for e in contenu["evenements"])
    # Format du patch de l'équipe : natures et heures données, toujours filtrées.
    patch = {"signalement_depart": {"nombre_personnes": 4}, "evenements": [
        {"nature": "reseau_coupe", "phase": "urgence", "minutes": 20, "reseau": "eau"},  # module 9 : prévu en C4
        {"nature": "axe_coupe", "phase": "rehabilitation", "minutes": 15},  # ni module 2, ni 8 au relèvement de C4
        {"nature": "nouveau_signalement", "phase": "urgence", "minutes": 40},
        {"nature": "nouveau_signalement", "phase": "rehabilitation", "minutes": 10},  # pas en relèvement
        {"nature": "inconnue", "phase": "urgence", "minutes": 5},
    ]}
    contenu = convertir(patch, "C4")
    assert [(e["nature"], e["minutes"]) for e in contenu["evenements"]] == [("reseau_coupe", 20), ("nouveau_signalement", 40)]
    assert contenu["evenements"][0]["reseau"] == "eau"
    assert contenu["signalement_depart"]["nombre_personnes"] == 4 and contenu["etapes_ecartees"] == 3
    # C8 : pas de module 9 en urgence, la coupure passe sur un réseau tenu par un module du type.
    assert convertir(patch, "C8")["evenements"][0]["reseau"] == "electricite"


def test_scenario_par_regles_couvre_les_deux_phases_et_seulement_les_modules_du_type():
    c4 = scenario_par_regles("C4")
    phases = {e["phase"] for e in c4["evenements"]}
    assert phases == {"urgence", "rehabilitation"}
    # Relèvement de C4 : pas de module 8, donc pas de route coupée ; les réseaux (6, 9, 11) y sont.
    assert {e["nature"] for e in c4["evenements"] if e["phase"] == "rehabilitation"} == {"reseau_coupe"}
    c1 = scenario_par_regles("C1")  # séisme : tous les modules, réseaux compris
    reseaux = [e for e in c1["evenements"] if e["nature"] == "reseau_coupe"]
    assert reseaux and all(e["reseau"] in module_scenario.RESEAUX for e in reseaux)


@pytest.fixture(autouse=True)
def _date_fixe(jour):
    return jour


def _exercice_arrete(client, demo, type_code="C4") -> int:
    res = client.post(EX, headers=auth(demo(APC)), json={"date_prevue": "2026-12-01", "type_code": type_code})
    assert res.status_code == 201, res.text
    url = f"{EX}/{res.json()['id']}"
    assert client.post(f"{url}/avis", headers=auth(demo(PCF_PC)), json={"avis": "favorable"}).status_code == 200
    assert client.post(f"{url}/arreter", headers=auth(demo(APC))).status_code == 200
    return res.json()["id"]


def _notifs(client, token, evenement) -> list[dict]:
    rows = client.get("/api/notifications", headers=auth(token), params={"limit": 200}).json()
    return [n for n in rows if n["evenement"] == evenement]


def _injections(ex_id) -> list[ExerciceInjection]:
    with database.new_session() as db:
        return list(db.scalars(select(ExerciceInjection).where(ExerciceInjection.exercice_id == ex_id)
                               .order_by(ExerciceInjection.ordre)))


def _injecter(minutes_apres_demarrage: int, ex_id: int):
    with database.new_session() as db:
        demarre = db.get(ExerciceProgramme, ex_id).demarre_le
        demarre = demarre if demarre.tzinfo else demarre.replace(tzinfo=module_scenario.UTC)
        return [i.nature for i in injecter_dues(db, demarre + timedelta(minutes=minutes_apres_demarrage))]


def test_scenario_valide_par_le_pilote_demarrage_et_injections_a_l_heure(client, demo, jour):
    ex_id = _exercice_arrete(client, demo)
    sg = auth(demo(SG))
    # Seul le pilote (secrétaire général par défaut) prépare le scénario ; les joueurs ne le voient pas.
    assert client.post(f"{EX}/{ex_id}/scenario", headers=auth(demo(APC)), json={}).status_code == 403
    assert client.get(f"{EX}/{ex_id}/scenario", headers=sg).status_code == 404
    res = client.post(f"{EX}/{ex_id}/scenario", headers=sg, json={})
    assert res.status_code == 201, res.text
    sc = res.json()
    assert sc["statut"] == "brouillon" and sc["source"] == "regles" and sc["type_code"] == "C4"
    assert sc["modules_cibles"]["urgence"] == [1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13]
    assert client.get(f"{EX}/{ex_id}/scenario", headers=auth(demo(PCO_PC))).status_code == 403
    # Ni dans la page des scénarios d'exercice IA (IA1), où les joueurs pourraient le lire.
    for joueur in (PCO_PC, PCF_PC, SG):
        res = client.get("/api/scenarios-exercice", headers=auth(demo(joueur)))
        assert res.status_code in (200, 403)
        assert res.status_code == 403 or sc["scenario_id"] not in [x["id"] for x in res.json()]
    assert client.get(f"/api/scenarios-exercice/{sc['scenario_id']}", headers=sg).status_code == 404
    # Démarrage refusé sans scénario validé, puis sans exercice lancé.
    assert client.post(f"{EX}/{ex_id}/demarrer", headers=sg).status_code == 409
    res = client.post(f"{EX}/{ex_id}/scenario/valider", headers=sg, json={"approuver": True})
    assert res.status_code == 200, res.text
    assert res.json()["statut"] == "valide" and all(e["statut"] == "prevue" for e in res.json()["evenements"])
    assert client.post(f"{EX}/{ex_id}/demarrer", headers=sg).status_code == 409
    jour(date(2026, 12, 1))
    assert client.post(f"{EX}/{ex_id}/lancer", headers=sg, json={}).status_code == 200
    # Un exercice lancé mais pas démarré : le moteur ne fait rien.
    with database.new_session() as db:
        assert injecter_dues(db) == []
    res = client.post(f"{EX}/{ex_id}/demarrer", headers=sg)
    assert res.status_code == 200, res.text
    assert res.json()["demarre_le"]
    assert client.post(f"{EX}/{ex_id}/demarrer", headers=sg).status_code == 409
    # Le signalement de départ est un signalement d'exercice, envoyé à la Protection civile comme un vrai.
    (depart,) = client.get(f"{EX}/{ex_id}/signalements", headers=sg).json()
    assert depart["exercice_id"] == ex_id and depart["type_code"] == "C4"
    (alerte,) = [n for n in _notifs(client, demo(PCO_PC), "NOUVEAU_SIGNALEMENT") if n["objet_id"] == depart["id"]]
    assert alerte["message"].startswith("[EXERCICE]")
    # Injections à l'heure : rien avant 30 min ; l'aggravation à 30 ; l'axe coupé à 45 ; le réseau à 60 ;
    # le nouveau signalement à 90.
    assert _injecter(29, ex_id) == []
    assert _injecter(31, ex_id) == ["aggravation"]
    (aggravation,) = _notifs(client, demo(PCO_PC), "EXERCICE_INJECTION")
    assert aggravation["message"].startswith("[EXERCICE] Aggravation simulée sur El Kseur")
    assert _injecter(46, ex_id) == ["axe_coupe"]
    assert _notifs(client, demo("pcf.m2.elkseur"), "EXERCICE_INJECTION")
    assert _notifs(client, demo("pcf.m8.elkseur"), "EXERCICE_INJECTION")
    assert not _notifs(client, demo("pcf.m6.elkseur"), "EXERCICE_INJECTION")
    assert _injecter(61, ex_id) == ["reseau_coupe"]
    assert _notifs(client, demo("pcf.m6.elkseur"), "EXERCICE_INJECTION")
    # Jamais un module non prévu pour le type (C4 : pas de module 5).
    assert not _notifs(client, demo("pcf.m5.elkseur"), "EXERCICE_INJECTION")
    assert _injecter(91, ex_id) == ["nouveau_signalement"]
    assert len(client.get(f"{EX}/{ex_id}/signalements", headers=sg).json()) == 2
    # Les événements du relèvement attendent le passage en relèvement du plan d'exercice.
    assert _injecter(600, ex_id) == []
    assert [i.statut for i in _injections(ex_id)] == ["injectee"] * 4 + ["prevue"]
    # Le citoyen ne voit rien : ni message d'exercice, ni signalement.
    citoyen = demo(CITOYEN)
    assert not _notifs(client, citoyen, "EXERCICE_INJECTION")
    assert not [n for n in client.get("/api/notifications", headers=auth(citoyen)).json()
                if "EXERCICE" in n["message"]]
    with database.new_session() as db:
        citoyen_id = db.scalar(select(Signalement.auteur_id).where(Signalement.exercice_id == ex_id).limit(1))
    me = client.get("/api/auth/me", headers=auth(citoyen)).json()["id"]
    assert citoyen_id != me
    # Le pilote suit l'état des événements.
    suivi = client.get(f"{EX}/{ex_id}/scenario", headers=sg).json()
    assert [e["statut"] for e in suivi["evenements"]] == ["injectee"] * 4 + ["prevue"]


def test_le_releve_puis_la_fin_de_l_exercice(client, demo, jour):
    from tests.exercice_circuit import plan_par_le_circuit

    ex_id = _exercice_arrete(client, demo)
    sg = auth(demo(SG))
    assert client.post(f"{EX}/{ex_id}/scenario", headers=sg, json={}).status_code == 201
    assert client.post(f"{EX}/{ex_id}/scenario/valider", headers=sg, json={"approuver": True}).status_code == 200
    jour(date(2026, 12, 1))
    assert client.post(f"{EX}/{ex_id}/lancer", headers=sg, json={}).status_code == 200
    # Le signalement de départ manuel du lot 1 reste possible ; ici le plan vient du circuit, puis le pilote démarre.
    pid, _, _ = plan_par_le_circuit(client, demo, ex_id)
    assert client.post(f"{EX}/{ex_id}/demarrer", headers=sg).status_code == 200
    assert set(_injecter(120, ex_id)) == {"aggravation", "axe_coupe", "reseau_coupe", "nouveau_signalement"}
    remettre_comptes_rendus(pid)
    apc = auth(demo(APC))
    assert client.post(f"/api/plans/{pid}/phase", headers=apc, json={"phase": "rehabilitation"}).status_code == 200
    # Relèvement : le réseau coupé part 45 min après le passage, aux modules du relèvement (module 6).
    with database.new_session() as db:
        from app.modules.exercices.scenario import _passage_releve, plan_de_l_exercice

        exercice = db.get(ExerciceProgramme, ex_id)
        passage = _passage_releve(db, plan_de_l_exercice(db, exercice))
        assert passage is not None
        assert [i.nature for i in injecter_dues(db, passage + timedelta(minutes=31))] == []
        assert [i.nature for i in injecter_dues(db, passage + timedelta(minutes=46))] == ["reseau_coupe"]
    remettre_comptes_rendus(pid)
    assert client.post(f"/api/plans/{pid}/lever", headers=apc, json={"motif": "Fin de l'exercice."}).status_code == 200
    assert client.post(f"{EX}/{ex_id}/terminer", headers=sg).status_code == 200
    # Plus rien à injecter : le scénario ne change plus.
    assert client.post(f"{EX}/{ex_id}/scenario", headers=sg, json={}).status_code == 409
    assert all(i.statut in ("injectee", "annulee") for i in _injections(ex_id))


def test_scenario_de_l_ia_converti_et_filtre(client, demo, monkeypatch):
    monkeypatch.setattr(module_scenario.ScenarioService, "_appeler_ia", lambda self, *a, **k: SCENARIO_IA)
    ex_id = _exercice_arrete(client, demo)
    res = client.post(f"{EX}/{ex_id}/scenario", headers=auth(demo(SG)), json={})
    assert res.status_code == 201, res.text
    sc = res.json()
    assert sc["source"] == "ia" and set(sc["modules_retires"]) == {5}
    assert sc["resume_ia"]["titre"] == SCENARIO_IA["titre"]
    assert [e["nature"] for e in sc["evenements"]] == ["aggravation", "axe_coupe", "reseau_coupe"]
    # Un nouveau scénario remplace le brouillon (rejeté) ; rejeter laisse le pilote en demander un autre.
    res = client.post(f"{EX}/{ex_id}/scenario/valider", headers=auth(demo(SG)), json={"approuver": False})
    assert res.json()["statut"] == "rejete"
    assert client.post(f"{EX}/{ex_id}/scenario", headers=auth(demo(SG)), json={}).status_code == 201


def test_messages_du_scenario_en_arabe():
    from app.core.messages_ar import MESSAGES_AR
    from tests.extraction_messages import textes_serveur

    manquants = [t for t, fichiers in textes_serveur().items()
                 if any("exercices/scenario" in f for f in fichiers) and t not in MESSAGES_AR
                 and any(c.isalpha() for c in t.replace("{0}", "").replace("{1}", ""))]
    assert not manquants, manquants
