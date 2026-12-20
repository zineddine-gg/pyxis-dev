"""Suite 12, tâche 93 : un citoyen qui demande de l'aide reçoit les numéros d'urgence, les consignes et les abris.

Cas signalés le 20/12 sur la station : « il y a des abris a elkseur ? » et « il y a un feu de foret je dois me
refugier je vais ou » répondaient « Pas accessible avec ce compte. » ; « je dois faire quoi il y aa un feu » partait vers
les textes de loi (« aucun élément », article 35 de la loi 24-04).
"""

from __future__ import annotations

import pytest

from app.modules.assistant_ia.base.secours import detecter
from tests.conftest import plan_sans_evacuation
from tests.test_suite6_recherche import demander

CIT = "citoyen.elkseur"
REFUS = ("Pas accessible avec ce compte.", "غير متاح بهذا الحساب.")


def _blocs(r, type_):
    return [b for b in r.blocs if b["type"] == type_]


def _boutons(r) -> set[str]:
    return {a["valeur"] for b in _blocs(r, "fiche") for a in b["actions"] if a["type"] == "appeler"}


@pytest.mark.parametrize("question", [
    "il y a un feu de foret je dois me refugier je vais ou",
    "je dois faire quoi il y aa un feu",
    "il y a un feu",
    "incendie de forêt à côté de chez moi",
    "au secours",
    "aidez moi je suis en danger",
    "il y a une inondation que faire",
    "que faire en cas de séisme",
    "كاين حريق في الغابة وين نروح",
    "حريق ماذا أفعل",
])
def test_demande_d_aide_jamais_refusee_toujours_les_numeros(demo, db, question):
    r = demander(db, CIT, question)
    assert r is not None, f"{question} : partie vers les textes"
    assert r.origine == "base"
    assert r.reponse not in REFUS and not r.reponse.startswith(REFUS)
    assert {"tel:14", "tel:1021"} <= _boutons(r), question
    tableaux = [b["titre"] for b in _blocs(r, "tableau")]
    assert any("urgence" in titre or "الطوارئ" in titre for titre in tableaux), question


def test_feu_de_foret_numero_des_forets_consignes_et_abris_d_el_kseur(demo, db):
    r = demander(db, CIT, "il y a un feu de foret je dois me refugier je vais ou")
    assert "tel:1070" in _boutons(r)
    assert "Éloignez-vous du feu, dans le sens opposé au vent." in r.reponse  # consignes du type C4 (seed.py)
    assert "Feux de forêts" in r.reponse
    assert "Stade communal" in r.reponse and "CFPA Berchiche" in r.reponse  # fiche 09-03, El Kseur
    assert "UPC El Kseur" in r.reponse and "EPSP El Kseur" in r.reponse
    assert "Protection civile de Béjaïa" in r.reponse  # source dite
    liens = {b["lien"] for b in _blocs(r, "lien")}
    assert {"/resources", "/contacts", "/consignes"} <= liens


def test_feu_sans_foret_donne_aussi_les_consignes_feux_de_forets_et_le_1070(demo, db):
    r = demander(db, CIT, "je dois faire quoi il y aa un feu")
    assert "tel:1070" in _boutons(r)
    assert "sens opposé au vent" in r.reponse
    assert "Loi 24-04" not in r.reponse and "article" not in r.reponse.lower()


def test_abris_d_el_kseur_pour_le_citoyen(demo, db):
    for question in ("il y a des abris a elkseur ?", "il y a des abris à El Kseur ?", "abris", "مراكز الايواء"):
        r = demander(db, CIT, question)
        assert r is not None and r.reponse not in REFUS, question
        assert "Stade communal" in r.reponse, question
        assert "14" in r.reponse, question


def test_abris_d_une_commune_sans_site_donne_la_plus_proche(demo, db):
    r = demander(db, CIT, "abris à Oued Ghir")
    assert "Pas de site prévu à Oued Ghir" in r.reponse
    assert "Le plus proche" in r.reponse


def test_en_arabe(demo, db):
    r = demander(db, CIT, "حريق في الغابة وين نروح", langue="ar")
    assert "الحماية المدنية" in r.reponse and "14" in r.reponse
    assert "ابتعدوا عن النار" in r.reponse  # version arabe des consignes C4 (messages_ar.py)
    assert "Que faire" not in r.reponse


def test_plan_reel_declenche_sur_la_commune_est_dit_pas_l_exercice(demo, db):
    r = demander(db, CIT, "il y a un feu")
    assert "Plan ORSEC déclenché" not in r.reponse
    plan_sans_evacuation("apc.elkseur@cadm.dz", "C4", "Exercice feu de forêt.", exercice=True)
    db.expire_all()
    assert "Plan ORSEC déclenché" not in demander(db, CIT, "il y a un feu").reponse
    plan_sans_evacuation("apc.elkseur@cadm.dz", "C2", "Crue de la Soummam à El Kseur.")
    db.expire_all()
    r = demander(db, CIT, "il y a un feu")
    assert "Plan ORSEC déclenché sur El Kseur : Inondations" in r.reponse
    assert "Montez en hauteur" in r.reponse  # consignes du plan déclenché, en plus de celles du feu


def test_afficher_a_nouveau_et_suite_sur_une_autre_commune(demo, db):
    from app.modules.assistant_ia.base import repondre_depuis_base
    from app.modules.assistant_ia.schemas import DemandeAssistantIn
    from tests.test_suite6_recherche import _user

    r = demander(db, CIT, "il y a un feu de forêt, je vais où ?")
    rejoue = repondre_depuis_base(db, _user(db, CIT), DemandeAssistantIn(question="x", reafficher=r.message_id))
    assert "tel:1070" in _boutons(rejoue) and "Stade communal" in rejoue.reponse
    suite = demander(db, CIT, "et à Amizour ?", conversation_id=r.conversation_id)
    assert suite is not None and "Lycée Fatma N'Soumer" in suite.reponse


def test_les_comptes_professionnels_gardent_leur_chemin(demo, db):
    # Questions sur les textes : toujours vers les textes ; données : toujours lues avec leurs droits.
    assert demander(db, "pcf.elkseur", "que dit la loi en cas de séisme") is None
    assert "Pas accessible" in demander(db, "admin@test.dz", "plans en cours").reponse
    # Un refus sur une demande d'aide devient les numéros d'urgence.
    r = demander(db, "admin@test.dz", "feu de forêt : moyens disponibles ?")
    assert r.reponse not in REFUS and "tel:14" in _boutons(r)



@pytest.mark.parametrize("question", [
    "que faire en cas de séisme",
    "il y a un feu je fais quoi",
    "au secours il y a une inondation",
    "il y a un feu de forêt je vais où",
    "حريق ماذا أفعل",
])
def test_les_comptes_professionnels_recoivent_aussi_les_secours(demo, db, question):
    # Décision du 20/12 : un pro qui demande de l'aide ou ce qu'il faut faire reçoit les secours, comme le citoyen.
    for compte in ("pcf.elkseur", "admin@test.dz"):
        r = demander(db, compte, question)
        assert r is not None and r.reponse not in REFUS and "tel:14" in _boutons(r), (compte, question)


def test_detection():
    assert detecter("il y a un feu de foret").risque == "C4"
    assert detecter("il y a un feu").feu and detecter("il y a un feu").risque is None
    assert detecter("inondation à Akbou").risque == "C2"
    assert detecter("tremblement de terre").risque == "C1"
    assert detecter("je vais ou").detresse
    for neutre in ("numéro du maire", "moyens disponibles", "plans en cours", "mes signalements", "bonjour",
                   "qui déclenche le plan ORSEC communal ?", "les pompiers", "abris"):
        assert detecter(neutre) is None, neutre


def test_par_l_api_sans_appeler_le_service_d_ia(client, demo, monkeypatch):
    from app.modules.assistant_ia import service
    from tests.conftest import auth

    class Coupe:
        def __init__(self, *args, **kwargs):
            raise AssertionError("une demande d'aide n'appelle jamais le service d'IA")

    jeton = demo("citoyen.elkseur")
    # Seul le client du service d'IA est coupé (le client de test est lui aussi un httpx.Client).
    monkeypatch.setattr(service.httpx, "Client", Coupe)
    res = client.post("/api/assistant/ask", headers=auth(jeton), json={"question": "je dois faire quoi il y aa un feu"})
    assert res.status_code == 200 and res.json()["origine"] == "base"
    assert "14" in res.json()["reponse"]
    flux = client.post("/api/assistant/ask/stream", headers=auth(jeton), json={"question": "il y a un feu de forêt"})
    assert flux.status_code == 200 and "10 70" in flux.text
