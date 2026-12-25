"""Regroupement des signalements d'une même catastrophe (25/12, signalements/groupes.py)."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core import database
from app.modules.auth.models import User
from app.modules.notifications.service import Notification
from app.modules.signalements.groupes import RAYONS_DEFAUT, REGLES
from app.modules.signalements.models import Signalement
from app.modules.signalements.referentiels import EVENEMENTS
from tests.conftest import PNG, auth, create_signalement, register, territoire_id

PC, M2 = "resp.m1.elkseur", "resp.m2.elkseur"
LAT, LNG = 36.6833, 4.85  # El Kseur
KM = 1 / 111.2  # degré de latitude


@pytest.fixture
def pc(client, demo):
    return auth(demo(PC))


def _signaler(client, token, categorie="incendie_foret", km=0.0, **extra):
    champs = {"categorie": categorie, "latitude": str(LAT + km * KM), "longitude": str(LNG), **extra}
    res = create_signalement(client, token, **champs)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _citoyens(client, n):
    return [register(client, f"temoin{i}@test.dz") for i in range(n)]


def _cartes(client, entetes, **params):
    return client.get("/api/module/alertes", headers=entetes, params=params).json()


def _version(client, entetes, sid):
    return client.get(f"/api/signalements/{sid}", headers=entetes).json()["groupe"]["version"]


def _rejeter(client, entetes, sid, **corps):
    return client.post(f"/api/signalements/{sid}/rejeter", headers=entetes,
                       json={"motif": "Brûlage autorisé.", "nature": "bonne_foi", **corps})


def _notifs(client, entetes, evenement):
    rows = client.get("/api/notifications", headers=entetes).json()
    return [n for n in rows if n["evenement"] == evenement]


def _vieillir(sid, heures):
    with database.new_session() as db:
        s = db.get(Signalement, sid)
        s.cree_le = datetime.now(UTC) - timedelta(hours=heures)
        db.commit()


def test_chaque_evenement_a_sa_regle():
    assert set(REGLES) == set(EVENEMENTS)


def test_une_catastrophe_une_carte_une_notification(client, demo, pc):
    a, b, c = _citoyens(client, 3)
    premier = _signaler(client, a, nombre_personnes="3")
    deuxieme = _signaler(client, b, km=1.5, nombre_personnes="2", files={"photo": ("p.png", PNG, "image/png")})
    troisieme = _signaler(client, c, km=-1.0)
    _signaler(client, a, km=0.1)  # la même personne insiste

    cartes = _cartes(client, pc)
    assert [x["id"] for x in cartes] == [premier]
    groupe = cartes[0]["groupe"]
    assert (groupe["total"], groupe["auteurs"], groupe["personnes_max"], groupe["photos"]) == (4, 3, 3, 1)
    assert len(_notifs(client, pc, "NOUVEAU_SIGNALEMENT")) == 1
    assert _notifs(client, pc, "SIGNALEMENT_AGGRAVE") == []

    detail = client.get(f"/api/signalements/{deuxieme}/groupe", headers=pc).json()
    assert detail["principal_id"] == premier and detail["total"] == 4
    assert [m["principal"] for m in detail["signalements"]] == [True, False, False, False]
    # La photo et le détail d'un signalement regroupé restent lisibles par le PCO, pas par un autre citoyen.
    assert client.get(f"/api/signalements/{deuxieme}/photo", headers=pc).status_code == 200
    lu = client.get(f"/api/signalements/{troisieme}", headers=pc).json()
    assert lu["principal_id"] == premier and lu["principal_reference"] == "SIG-00001"
    assert client.get(f"/api/signalements/{troisieme}", headers=auth(a)).status_code == 404
    assert client.get(f"/api/signalements/{troisieme}/groupe", headers=auth(a)).status_code == 403


def test_plus_de_personnes_touchees_re_previent_la_protection_civile(client, demo, pc):
    a, b = _citoyens(client, 2)
    premier = _signaler(client, a, nombre_personnes="3")
    _signaler(client, b, nombre_personnes="12")
    notifs = _notifs(client, pc, "SIGNALEMENT_AGGRAVE")
    assert len(notifs) == 1 and notifs[0]["objet_id"] == premier
    assert "12 personne(s)" in notifs[0]["message"] and "2 signalements" in notifs[0]["message"]


@pytest.mark.parametrize(("categorie", "km", "reunis"), [
    ("incendie_foret", 1.9, True), ("incendie_foret", 2.1, False),
    ("accident_route", 0.25, True), ("accident_route", 0.35, False),
    ("seisme", 6.0, True),
])
def test_distance_selon_le_type(client, demo, pc, categorie, km, reunis):
    a, b = _citoyens(client, 2)
    commune = str(territoire_id(client, a, "El Kseur"))
    _signaler(client, a, categorie, commune_id=commune)
    _signaler(client, b, categorie, km=km, commune_id=commune)
    assert len(_cartes(client, pc)) == (1 if reunis else 2)


def test_type_commune_et_duree_separent(client, demo, pc):
    a, b, c, d = _citoyens(client, 4)
    feu = _signaler(client, a)
    _signaler(client, b, "accident_route")  # autre type au même endroit
    ailleurs = territoire_id(client, a, "Béjaïa")
    _signaler(client, c, commune_id=str(ailleurs))  # autre commune
    assert len(_cartes(client, pc)) == 2
    _vieillir(feu, 25)
    _signaler(client, d)  # 25 heures plus tard : un autre feu
    assert len(_cartes(client, pc)) == 3


def test_sans_position_regroupe_un_feu_mais_pas_un_accident(client, demo, pc):
    a, b, c = _citoyens(client, 3)
    commune = str(territoire_id(client, a, "El Kseur"))
    for token in (a, b):
        assert create_signalement(client, token, categorie="incendie_foret", commune_id=commune).status_code == 201
        assert create_signalement(client, token, categorie="accident_route", commune_id=commune).status_code == 201
    cartes = _cartes(client, pc)
    assert sorted(x["categorie"] for x in cartes) == ["accident_route", "accident_route", "incendie_foret"]
    # Les deux accidents : l'application propose, le PCO décide. Un feu localisé : proposé aussi.
    recent = max((x for x in cartes if x["categorie"] == "accident_route"), key=lambda x: x["id"])
    assert [p["raison"] for p in recent["groupe"]["propositions"]] == ["sans_position"]
    localise = _signaler(client, c)
    carte = next(x for x in _cartes(client, pc) if x["id"] == localise)
    assert [(p["raison"], p["total"]) for p in carte["groupe"]["propositions"]] == [("sans_position", 2)]


def test_confirmer_vaut_pour_toute_la_carte(client, demo, pc):
    a, b, c = _citoyens(client, 3)
    premier, deuxieme = _signaler(client, a), _signaler(client, b)
    assert client.post(f"/api/signalements/{deuxieme}/confirmer", headers=pc, json={"gravite": 3}).status_code == 409
    res = client.post(f"/api/signalements/{premier}/confirmer", headers=pc,
                      json={"gravite": 3, "categorie": "accident_industriel"})
    assert res.status_code == 200, res.text
    for token, sid in ((a, premier), (b, deuxieme)):
        mien = client.get(f"/api/signalements/{sid}", headers=auth(token)).json()
        assert (mien["statut"], mien["gravite"], mien["categorie"]) == ("confirme", 3, "accident_industriel")
        notif = _notifs(client, auth(token), "SIGNALEMENT_SUIVI")
        assert len(notif) == 1 and mien["reference"] in notif[0]["message"]
    # Un retardataire, avec le type d'origine : il rejoint l'alerte confirmée et son auteur le sait tout de suite.
    troisieme = _signaler(client, c)
    assert client.get(f"/api/signalements/{troisieme}", headers=auth(c)).json()["statut"] == "confirme"
    assert "confirmé" in _notifs(client, auth(c), "SIGNALEMENT_SUIVI")[0]["message"]
    # Les autres modules voient une seule alerte.
    assert [x["id"] for x in _cartes(client, auth(demo(M2)))] == [premier]


def test_intervention_et_maitrise_suivies_par_tous(client, demo, pc):
    a, b, c = _citoyens(client, 3)
    premier, deuxieme = _signaler(client, a), _signaler(client, b)
    client.post(f"/api/signalements/{premier}/confirmer", headers=pc, json={"gravite": 3})
    agents = client.get("/api/module/agents", headers=pc).json()
    res = client.post("/api/interventions", headers=pc, json={"signalement_id": premier, "agents": [agents[0]["id"]]})
    assert res.status_code == 201, res.text
    assert client.post("/api/interventions", headers=pc,
                       json={"signalement_id": deuxieme, "agents": [agents[1]["id"]]}).status_code == 404
    statut = lambda t, sid: client.get(f"/api/signalements/{sid}", headers=auth(t)).json()["statut"]  # noqa: E731
    assert statut(b, deuxieme) == "en_intervention"
    assert client.post(f"/api/interventions/{res.json()['id']}/cloturer", headers=pc, json={}).status_code == 200
    assert statut(b, deuxieme) == "maitrise"
    messages = [n["message"] for n in _notifs(client, auth(b), "SIGNALEMENT_SUIVI")]
    assert len(messages) == 3 and all("SIG-00002" in m for m in messages)
    # Catastrophe finie : un nouveau signalement refait une carte, à vérifier.
    nouveau = _signaler(client, c)
    assert statut(c, nouveau) == "non_verifie" and nouveau in {x["id"] for x in _cartes(client, pc)}


def test_sortir_un_signalement_puis_le_remettre(client, demo, pc):
    a, b, c = _citoyens(client, 3)
    premier, deuxieme, troisieme = _signaler(client, a), _signaler(client, b), _signaler(client, c)
    client.post(f"/api/signalements/{premier}/confirmer", headers=pc, json={"gravite": 2})
    assert client.post(f"/api/signalements/{premier}/detacher", headers=pc).status_code == 409  # le principal
    sorti = client.post(f"/api/signalements/{deuxieme}/detacher", headers=pc)
    assert sorti.status_code == 200, sorti.text
    corps = sorti.json()
    assert (corps["statut"], corps["gravite"], corps["principal_id"]) == ("non_verifie", None, None)
    # Déjà séparés : plus demandé, mais une sortie faite par erreur se défait depuis le détail.
    assert [(p["id"], p["raison"]) for p in corps["groupe"]["propositions"]] == [(premier, "deja_sorti")]
    assert {x["id"] for x in _cartes(client, pc)} == {premier, deuxieme}
    remis = client.post(f"/api/signalements/{deuxieme}/rattacher", headers=pc, json={"principal_id": premier})
    assert remis.status_code == 200 and remis.json()["groupe"]["total"] == 3
    assert client.get(f"/api/signalements/{deuxieme}", headers=auth(b)).json()["statut"] == "confirme"
    assert troisieme not in {x["id"] for x in _cartes(client, pc)}


def test_sortir_le_principal_d_une_carte_a_verifier(client, demo, pc):
    a, b, c = _citoyens(client, 3)
    premier, deuxieme, troisieme = _signaler(client, a), _signaler(client, b), _signaler(client, c)
    assert client.post(f"/api/signalements/{premier}/detacher", headers=pc).status_code == 200
    cartes = {x["id"]: x for x in _cartes(client, pc)}
    assert set(cartes) == {premier, deuxieme} and cartes[deuxieme]["groupe"]["total"] == 2
    assert client.get(f"/api/signalements/{troisieme}/groupe", headers=pc).json()["principal_id"] == deuxieme
    assert client.post(f"/api/signalements/{premier}/detacher", headers=pc).status_code == 409  # seul maintenant


def test_ajouter_une_carte_a_la_main(client, demo, pc):
    a, b, c = _citoyens(client, 3)
    feu, usine = _signaler(client, a), _signaler(client, b, "accident_industriel", km=0.05)
    loin = _signaler(client, c, km=3.0)
    propositions = {x["id"]: x["groupe"]["propositions"] for x in _cartes(client, pc)}
    assert [(p["id"], p["raison"]) for p in propositions[usine]] == [(feu, "tres_proche")]
    assert [(p["id"], p["raison"]) for p in propositions[loin]] == [(feu, "meme_type")]
    res = client.post(f"/api/signalements/{usine}/rattacher", headers=pc, json={"principal_id": feu})
    assert res.status_code == 200 and res.json()["id"] == feu and res.json()["groupe"]["total"] == 2
    membre = client.get(f"/api/signalements/{feu}/groupe", headers=pc).json()["signalements"][1]
    assert membre["categorie"] == "accident_industriel"  # ce que le citoyen avait dit reste visible
    # Sorti : il retrouve son type.
    assert client.post(f"/api/signalements/{usine}/detacher", headers=pc).json()["categorie"] == "accident_industriel"


def test_droits_du_regroupement(client, demo, pc):
    a, b, c = _citoyens(client, 3)
    premier, loin = _signaler(client, a), _signaler(client, b, km=3.0)
    autre = _signaler(client, c, commune_id=str(territoire_id(client, a, "Béjaïa")))
    rattacher = f"/api/signalements/{loin}/rattacher"
    assert client.post(rattacher, headers=auth(a), json={"principal_id": premier}).status_code == 403
    assert client.post(rattacher, headers=auth(demo(M2)), json={"principal_id": premier}).status_code == 404
    assert client.post(rattacher, headers=pc, json={"principal_id": autre}).status_code == 404
    assert client.post(rattacher, headers=pc, json={"principal_id": loin}).status_code == 409
    client.post(f"/api/signalements/{premier}/confirmer", headers=pc, json={"gravite": 2})
    # Une carte confirmée ne rejoint plus une autre ; un module alerté ne sépare rien.
    assert client.post(f"/api/signalements/{premier}/rattacher", headers=pc, json={"principal_id": loin}).status_code == 409
    assert client.post(f"/api/signalements/{premier}/detacher", headers=auth(demo(M2))).status_code == 403


def test_reglages_de_l_administrateur(client, demo, pc, admin_token):
    a, b, c = _citoyens(client, 3)
    url, admin = "/api/admin/parametres", auth(admin_token)
    assert client.get(url, headers=admin).json()["regroupement_rayons"] == RAYONS_DEFAUT
    assert client.patch(url, headers=admin, json={"regroupement_rayons": {"volcan": 500}}).status_code == 422
    assert client.patch(url, headers=admin, json={"regroupement_rayons": {"incendie_foret": 10}}).status_code == 422
    res = client.patch(url, headers=admin, json={"regroupement_rayons": {"incendie_foret": 500}})
    assert res.status_code == 200 and res.json()["regroupement_rayons"]["incendie_foret"] == 500
    _signaler(client, a)
    _signaler(client, b, km=1.0)
    assert len(_cartes(client, pc)) == 2
    client.patch(url, headers=admin, json={"regroupement_actif": False})
    _signaler(client, c)
    assert len(_cartes(client, pc)) == 3


def test_effacer_le_principal_ne_change_pas_les_autres(client, demo, pc):
    """Loi 25-11 : le motif effacé avec un signalement ne disparaît pas de celui d'une autre personne."""
    from app.modules.donnees_personnelles.purge import anonymiser_signalement

    a, b = _citoyens(client, 2)
    premier, deuxieme = _signaler(client, a), _signaler(client, b)
    assert _rejeter(client, pc, premier, version=_version(client, pc, premier)).status_code == 200
    with database.new_session() as db:
        anonymiser_signalement(db, db.get(Signalement, premier))
        db.commit()
    with database.new_session() as db:
        assert db.get(Signalement, premier).motif_decision is None
        assert db.get(Signalement, deuxieme).motif_decision == "Brûlage autorisé."


def test_un_signalement_arrive_pendant_le_rejet_n_est_jamais_rejete(client, demo, pc):
    a, b, c = _citoyens(client, 3)
    premier = _signaler(client, a)
    seul = _version(client, pc, premier)
    deuxieme = _signaler(client, b, km=1.5)  # pendant que le PCO écrit son motif
    for vue in ({"version": seul}, {}):
        refus = _rejeter(client, pc, premier, **vue)
        assert refus.status_code == 409 and "lisez-les" in refus.text
    assert client.get(f"/api/signalements/{deuxieme}", headers=auth(b)).json()["statut"] == "non_verifie"
    # Un qui part, un qui arrive : même nombre, mais le PCO n'a pas lu le nouveau.
    lue = _version(client, pc, premier)
    client.post(f"/api/signalements/{deuxieme}/detacher", headers=pc)
    troisieme = _signaler(client, c, km=-0.5)
    assert _cartes(client, pc)[-1]["groupe"]["total"] == 2
    assert _rejeter(client, pc, premier, version=lue).status_code == 409
    assert _rejeter(client, pc, premier, version=_version(client, pc, premier)).status_code == 200
    assert client.get(f"/api/signalements/{troisieme}", headers=auth(c)).json()["statut"] == "rejete"
    assert client.get(f"/api/signalements/{deuxieme}", headers=auth(b)).json()["statut"] == "non_verifie"


def test_le_motif_de_la_confirmation_reste_a_son_auteur(client, demo, pc):
    a, b, c = _citoyens(client, 3)
    premier, deuxieme = _signaler(client, a), _signaler(client, b)
    client.post(f"/api/signalements/{premier}/confirmer", headers=pc, json={"gravite": 3, "motif": "Famille au 2e étage."})
    troisieme = _signaler(client, c)
    motif = lambda t, sid: client.get(f"/api/signalements/{sid}", headers=t).json()["motif_decision"]  # noqa: E731
    assert motif(auth(a), premier) == motif(pc, premier) == "Famille au 2e étage."
    assert motif(auth(b), deuxieme) is None and motif(auth(c), troisieme) is None
    assert all(s["motif_decision"] is None for s in client.get("/api/signalements/mes", headers=auth(c)).json())


def test_alerte_deja_traitee_le_pco_est_prevenu_une_fois_par_heure(client, demo, pc):
    a, b, c = _citoyens(client, 3)
    premier = _signaler(client, a)
    client.post(f"/api/signalements/{premier}/confirmer", headers=pc, json={"gravite": 3})
    _signaler(client, b, km=1.8)
    _signaler(client, c, km=1.0)
    (avis,) = _notifs(client, pc, "SIGNALEMENT_REJOINT")
    assert avis["objet_id"] == premier and "à 18" in avis["message"] and "même catastrophe" in avis["message"]


def test_type_corrige_un_vrai_feu_plus_loin_a_sa_carte(client, demo, pc):
    a, b, c = _citoyens(client, 3)
    usine = _signaler(client, a)
    client.post(f"/api/signalements/{usine}/confirmer", headers=pc, json={"gravite": 3, "categorie": "accident_industriel"})
    feu = _signaler(client, b, km=1.5)
    carte = next(x for x in _cartes(client, pc) if x["id"] == feu)
    assert (carte["categorie"], carte["statut"]) == ("incendie_foret", "non_verifie")
    assert [(p["id"], p["raison"]) for p in carte["groupe"]["propositions"]] == [(usine, "meme_type")]
    assert len(_notifs(client, pc, "NOUVEAU_SIGNALEMENT")) == 2
    # Un autre témoin de l'usine, au même endroit : il rejoint l'usine, pas le feu.
    _signaler(client, c, km=0.05)
    assert next(x for x in _cartes(client, pc) if x["id"] == usine)["groupe"]["total"] == 2


def test_sortir_garde_le_type_corrige_par_le_pco(client, demo, pc):
    a, b = _citoyens(client, 2)
    feu, autre = _signaler(client, a), _signaler(client, b, "inondation")
    assert client.post(f"/api/signalements/{autre}/corriger-type", headers=pc,
                       json={"categorie": "accident_industriel", "motif": "photo"}).status_code == 200
    assert client.post(f"/api/signalements/{autre}/rattacher", headers=pc, json={"principal_id": feu}).status_code == 200
    sorti = client.post(f"/api/signalements/{autre}/detacher", headers=pc).json()
    assert (sorti["categorie"], sorti["type_code"]) == ("accident_industriel", "C5")


def test_pco_change_le_nouveau_recoit_la_carte(client, demo, pc):
    a, b = _citoyens(client, 2)
    premier = _signaler(client, a)
    with database.new_session() as db:
        ancien = db.scalar(select(User).where(User.email == f"{PC}@cadm.dz"))
        ancien.actif = False
        db.add(User(nom_complet="Nouveau PCO", email="nouveau.m1.elkseur@cadm.dz", mot_de_passe_hash=ancien.mot_de_passe_hash,
                    role_code=ancien.role_code, module_id=ancien.module_id, territoire_id=ancien.territoire_id))
        db.commit()
    nouveau = auth(demo("nouveau.m1.elkseur"))
    assert _notifs(client, nouveau, "NOUVEAU_SIGNALEMENT") == []
    _signaler(client, b, nombre_personnes="40")
    assert [n["objet_id"] for n in _notifs(client, nouveau, "NOUVEAU_SIGNALEMENT")] == [premier]
    assert len(_notifs(client, nouveau, "SIGNALEMENT_AGGRAVE")) == 1


def test_effacer_le_compte_du_premier_temoin_d_une_alerte_ouverte(client, demo, pc):
    """Les autres témoins comptent sur sa carte : elle garde le lieu et la photo jusqu'à la fin de l'alerte."""
    from app.modules.donnees_personnelles.purge import anonymiser_compte, anonymiser_signalement, purger_signalements

    a, b = _citoyens(client, 2)
    premier, deuxieme = _signaler(client, a), _signaler(client, b)
    with database.new_session() as db:
        principal = db.get(Signalement, premier)
        assert anonymiser_compte(db, principal.auteur) == 1
        assert purger_signalements(db, 24, datetime.now(UTC)) == 0
        assert principal.latitude == LAT and principal.description
        db.commit()
    # Même anonymisé pendant l'alerte, il transmet encore son état aux autres.
    with database.new_session() as db:
        anonymiser_signalement(db, db.get(Signalement, premier))
        db.commit()
    assert client.post(f"/api/signalements/{premier}/confirmer", headers=pc, json={"gravite": 2}).status_code == 200
    assert client.get(f"/api/signalements/{deuxieme}", headers=auth(b)).json()["statut"] == "confirme"


def test_alerte_jamais_traitee_ne_garde_pas_les_donnees_pour_toujours(client, demo, pc):
    """Confirmée sans intervention, elle n'atteint aucun état final : 72 heures après le dernier témoin au plus."""
    from app.modules.donnees_personnelles.purge import anonymiser_compte, purger_signalements

    a, b = _citoyens(client, 2)
    premier = _signaler(client, a)
    _signaler(client, b)
    client.post(f"/api/signalements/{premier}/confirmer", headers=pc, json={"gravite": 2})
    with database.new_session() as db:
        principal = db.get(Signalement, premier)
        assert anonymiser_compte(db, principal.auteur) == 1
        assert purger_signalements(db, 24, datetime.now(UTC) + timedelta(days=1)) == 0
        assert purger_signalements(db, 24, datetime.now(UTC) + timedelta(days=4)) == 1
        assert principal.latitude == round(LAT, 2) and principal.description == ""


def test_motif_ecrit_apres_l_anonymisation_est_efface(client, demo, pc):
    from app.modules.donnees_personnelles.purge import anonymiser_signalement, purger_signalements

    a, b = _citoyens(client, 2)
    premier, deuxieme = _signaler(client, a), _signaler(client, b)
    with database.new_session() as db:
        anonymiser_signalement(db, db.get(Signalement, deuxieme))
        db.commit()
    assert _rejeter(client, pc, premier, version=_version(client, pc, premier), motif="Mme X dit non.").status_code == 200
    with database.new_session() as db:
        purger_signalements(db, 24, datetime.now(UTC))
        db.commit()
    with database.new_session() as db:
        membre, principal = db.get(Signalement, deuxieme), db.get(Signalement, premier)
        assert (membre.statut, membre.motif_decision) == ("rejete", None)
        assert principal.motif_decision == "Mme X dit non."  # gardé pendant la durée normale


def test_taux_de_prise_en_charge_par_alerte(client, demo, pc):
    a, b, c = _citoyens(client, 3)
    premier = _signaler(client, a)
    for token in (b, c):
        _signaler(client, token)
    client.post(f"/api/signalements/{premier}/confirmer", headers=pc, json={"gravite": 3})
    agents = client.get("/api/module/agents", headers=pc).json()
    client.post("/api/interventions", headers=pc, json={"signalement_id": premier, "agents": [agents[0]["id"]]})
    from app.modules.kpi.repository import resume

    with database.new_session() as db:
        admin = db.scalar(select(User).where(User.role_code == "ministre"))
        maintenant = datetime.now(UTC)
        chiffres = resume(db, admin, maintenant - timedelta(days=1), maintenant + timedelta(minutes=1))
    assert (chiffres["signalements_total"], chiffres["taux_prise_charge"]) == (3, 100.0)
    _vieillir(premier, 30)  # premier témoin avant la période : la catastrophe reste prise en charge
    with database.new_session() as db:
        admin = db.scalar(select(User).where(User.role_code == "ministre"))
        chiffres = resume(db, admin, maintenant - timedelta(days=1), maintenant + timedelta(minutes=1))
    assert (chiffres["signalements_total"], chiffres["taux_prise_charge"]) == (2, 100.0)


def test_nouvelles_en_double_evitees(client, demo, pc):
    (a,) = _citoyens(client, 1)
    premier = _signaler(client, a)
    _signaler(client, a)
    client.post(f"/api/signalements/{premier}/confirmer", headers=pc, json={"gravite": 1})
    _signaler(client, a)
    with database.new_session() as db:
        rows = db.scalars(select(Notification).where(Notification.evenement == "SIGNALEMENT_SUIVI")).all()
        assert len(rows) == 1
