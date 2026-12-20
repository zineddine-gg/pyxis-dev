"""Suite 10, tâche 70 : zone d'évacuation proposée par l'IA, décidée par l'autorité (décision du 19/12).

L'IA propose la zone avec sa raison écrite ; l'autorité la garde, la modifie ou la refuse (rien n'est évacué sans sa
décision). Niveau du risque : ThinkHazard (copie locale). Tracé : lieu du signalement, cartes ONS d'El Kseur, zones à
risque saisies, type. Données manquantes dites ; aucun nom inventé. Exercice : coupé (409). Service d'IA absent :
proposition par les règles. Le modèle est remplacé par un faux qui garde ce qu'il reçoit.
"""

import json

import pytest
from sqlalchemy import select

from app.core import database
from app.modules.evacuations.models import Evacuation
from app.modules.journal.models import Journal
from app.modules.plans.models import DemandeDeclenchement
from app.modules.risques.models import ZoneRisque
from app.modules.territoires.models import Territoire
from app.modules.zone_evacuation_ia import modele, regles, thinkhazard
from tests.conftest import auth, evac_decl, plan_sans_evacuation, territoire_id

APC, WALI, PCO = "apc.elkseur", "wali", "resp.m1.elkseur"
# Lieu d'essai dans la commune d'El Kseur (emprise des cartes ONS), sans donnée des autorités.
LAT, LNG = 36.68, 4.85
DESCRIPTION = "Le feu avance vers les maisons du haut du village."


class FauxModele:
    def __init__(self, reponse: dict | None = None):
        self.reponse = reponse or {}
        self.recus: list[dict] = []

    def __call__(self, faits: dict) -> dict:
        self.recus.append(json.loads(json.dumps(faits)))
        return self.reponse


@pytest.fixture
def faux(monkeypatch):
    f = FauxModele()
    monkeypatch.setattr(modele, "appeler", f)
    return f


def _signalement(client, demo) -> int:
    citoyen = demo("citoyen.elkseur")
    res = client.post("/api/signalements", headers=auth(citoyen), data={
        "categorie": "incendie_foret", "description": DESCRIPTION,
        "commune_id": str(territoire_id(client, citoyen, "El Kseur")), "latitude": str(LAT), "longitude": str(LNG),
        "nombre_personnes": "3",
    })
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _demande(client, demo, type_code="C4", avec_signalement=True, exercice=False) -> int:
    """Demande du P/APC d'El Kseur au wali (plan de wilaya), liée à un signalement placé à El Kseur."""
    res = client.post("/api/demandes", headers=auth(demo(APC)), json={"motif": "Feu au-delà de la commune.",
                                                                        "type_code": type_code})
    assert res.status_code == 201, res.text
    did = res.json()["id"]
    sid = _signalement(client, demo) if avec_signalement else None
    with database.new_session() as db:
        demande = db.get(DemandeDeclenchement, did)
        demande.signalement_id = sid
        demande.exercice = exercice
        db.commit()
    return did


def _proposer(client, token, did, attendu=200) -> dict:
    res = client.get(f"/api/zone-evacuation/demandes/{did}", headers=auth(token))
    assert res.status_code == attendu, res.text
    return res.json()


# ---------------------------------------------------------------------- ThinkHazard et règles


def test_niveaux_thinkhazard_de_bejaia_copie_locale():
    assert thinkhazard.niveaux_du_type("C4", "06") == {"WF": "HIG"}
    assert thinkhazard.niveaux_du_type("C1", "06") == {"EQ": "MED", "LS": "HIG"}
    assert thinkhazard.niveau_retenu(thinkhazard.niveaux_du_type("C2", "06")) == "MED"
    # Pas d'aléa ThinkHazard pour un risque industriel ; pas de copie pour une autre wilaya.
    assert thinkhazard.niveaux_du_type("C5", "06") == {}
    assert thinkhazard.niveaux_du_type("C4", "15") == {}
    assert thinkhazard.citation() == "ThinkHazard (GFDRR), données 2020"
    # Réponse de l'API publique : « no-data » devient None ; une réponse vide est refusée.
    lus = thinkhazard.lire_reponse_api([
        {"hazardtype": {"mnemonic": "WF"}, "hazardlevel": {"mnemonic": "HIG"}},
        {"hazardtype": {"mnemonic": "CF"}, "hazardlevel": {"mnemonic": "no-data"}},
    ])
    assert lus == {"WF": "HIG", "CF": None}
    with pytest.raises(ValueError):
        thinkhazard.lire_reponse_api([])


def test_rayon_des_regles_selon_le_type_et_le_niveau():
    # Suite 11, tâche 82 : rayons de base doublés, C6 à 10 km ; facteurs ThinkHazard inchangés ; limite de 20 km.
    assert regles.rayon("C4", "HIG") == 3000
    assert regles.rayon("C4", "LOW") == 1600
    assert regles.rayon("C2", "MED") == 800
    assert regles.rayon("C6", None) == 10_000
    assert regles.rayon("C6", "HIG") == 15_000
    assert regles.rayon("C6", "HIG", {"C6": 18_000}) == 20_000
    assert regles.rayon("C99", None) == regles.RAYON_DEFAUT_M
    # Inondation : la zone va jusqu'au cours d'eau proche, pas au-delà s'il est déjà dedans ou trop loin.
    assert regles.ajuster_inondation(400, 600) == (800, True)
    assert regles.ajuster_inondation(400, 100) == (400, False)
    assert regles.ajuster_inondation(400, 5000) == (400, False)


# ---------------------------------------------------------------------- proposition par les règles (IA éteinte)


def test_proposition_par_les_regles_quand_l_ia_est_eteinte(client, demo, db):
    did = _demande(client, demo)
    p = _proposer(client, demo(WALI), did)
    assert p["origine"] == "regles" and p["echec"] == "desactivee"
    assert p["mode"] == "cercle" and p["rayon_m"] == 3000
    assert (p["latitude"], p["longitude"]) == (LAT, LNG) and p["centre_source"] == "signalement"
    assert p["thinkhazard"]["niveau"] == "HIG" and p["thinkhazard"]["citation"] == "ThinkHazard (GFDRR), données 2020"
    assert "élevé" in p["raison"] and "ThinkHazard" not in p["raison"] and p["raison_ar"]  # source retirée (décision du 19/12)
    # Données qui manquent dites : relief et contour de la forêt (absents des cartes ONS).
    assert {"relief", "foret"} <= set(p["donnees_manquantes"])
    # Cartes ONS d'El Kseur lues autour du lieu.
    assert p["faits_ons"]["couvert"] is True and isinstance(p["faits_ons"]["constructions"], int)
    assert p["au_declenchement"] is True
    # Aucun motif n'est proposé : la proposition ne touche que la zone.
    assert "motif_code" not in p
    ligne = db.scalars(select(Journal).where(Journal.action == "ZONE_EVACUATION_PROPOSEE")).one()
    assert ligne.objet_type == "demande" and ligne.details["origine"] == "regles" and ligne.details["rayon_m"] == 3000


def test_zone_a_risque_saisie_qui_contient_le_lieu_est_proposee_telle_quelle(client, demo):
    did = _demande(client, demo)
    with database.new_session() as db:
        el_kseur = db.scalars(select(Territoire).where(Territoire.nom == "El Kseur", Territoire.type == "commune")).one()
        # Plus petite que toute zone du référentiel qui contiendrait le lieu : c'est elle qui est proposée.
        zone = ZoneRisque(territoire_id=el_kseur.id, type_code="C4", libelle="Zone d'essai C4", niveau="eleve",
                          latitude=LAT, longitude=LNG, rayon_m=60)
        db.add(zone)
        db.commit()
        zid = zone.id
    p = _proposer(client, demo(WALI), did)
    assert p["mode"] == "zone" and p["zone_id"] == zid and p["rayon_m"] == 60
    assert "Zone d'essai C4" in p["raison"]


def test_sans_lieu_du_signalement_le_centre_est_celui_du_territoire_et_c_est_dit(client, demo):
    did = _demande(client, demo, avec_signalement=False)
    p = _proposer(client, demo(WALI), did)
    assert p["centre_source"] == "territoire" and "lieu_signalement" in p["donnees_manquantes"]
    assert "déplacez-le" in p["raison"]


def test_type_sans_alea_thinkhazard(client, demo):
    did = _demande(client, demo, type_code="C5")
    p = _proposer(client, demo(WALI), did)
    assert p["thinkhazard"] is None and "thinkhazard_type" in p["donnees_manquantes"]
    assert p["rayon_m"] == regles.RAYON_BASE_M["C5"]


# ---------------------------------------------------------------------- droits et exercice


def test_droits_et_exercice(client, demo):
    did = _demande(client, demo)
    # Le P/APC qui a demandé n'est pas l'autorité qui traite (le wali) ; ni un module ni un citoyen.
    for compte in (APC, PCO, "citoyen.elkseur"):
        _proposer(client, demo(compte), did, attendu=403)
    _proposer(client, demo(WALI), 999_999, attendu=404)
    # Exercice : l'IA d'aide est muette (lot 1) ; l'autorité trace elle-même.
    exercice = _demande(client, demo, type_code="C2", exercice=True)
    res = client.get(f"/api/zone-evacuation/demandes/{exercice}", headers=auth(demo(WALI)))
    assert res.status_code == 409 and "Exercice" in res.json()["detail"]
    # Demande déjà traitée.
    res = client.post(f"/api/demandes/{did}/traiter", headers=auth(demo(WALI)), json={"accepter": False,
                                                                                      "motif": "Pas nécessaire."})
    assert res.status_code == 200, res.text
    _proposer(client, demo(WALI), did, attendu=409)


# ---------------------------------------------------------------------- proposition de l'IA, relue par le serveur


def test_proposition_de_l_ia_relue_et_faits_sans_donnee_personnelle(client, demo, faux):
    faux.reponse = {
        "mode": "cercle", "latitude": LAT + 0.002, "longitude": LNG, "rayon_m": 1800,
        "raison": "Feu de forêt, risque élevé à Béjaïa : le cercle couvre le versant au-dessus du signalement.",
        "raison_ar": "حريق غابة، خطر مرتفع في بجاية.",
        "lieux_cites": ["Béjaïa"], "donnees_manquantes": ["contour du massif forestier"],
    }
    did = _demande(client, demo)
    p = _proposer(client, demo(WALI), did)
    assert p["origine"] == "ia" and p["echec"] is None
    assert p["rayon_m"] == 1800 and p["raison"].startswith("Feu de forêt") and p["raison_ar"]
    assert p["donnees_manquantes_ia"] == ["contour du massif forestier"]
    (faits,) = faux.recus
    assert faits["type_code"] == "C4" and faits["thinkhazard"]["niveau_retenu"] == "HIG"
    assert faits["proposition_regles"]["rayon_m"] == 3000
    # Jamais la description du citoyen, ni un nom de personne ou un téléphone.
    assert DESCRIPTION not in json.dumps(faits, ensure_ascii=False)
    assert "telephone" not in json.dumps(faits) and "nom_complet" not in json.dumps(faits)


@pytest.mark.parametrize("reponse", [
    # Un nom que l'application ne lui a pas donné : refusé (elle n'invente jamais un lieu).
    {"mode": "cercle", "latitude": LAT, "longitude": LNG, "rayon_m": 800, "lieux_cites": ["Tizi Ouzou"],
     "raison": "Feu de forêt près de Tizi Ouzou, à évacuer en priorité."},
    # Centre loin du lieu du signalement.
    {"mode": "cercle", "latitude": 36.75, "longitude": 3.06, "rayon_m": 800,
     "raison": "Feu de forêt, risque élevé : cercle prudent autour du lieu."},
    # Rayon hors des bornes, zone inconnue, raison trop courte, mode inconnu.
    {"mode": "cercle", "latitude": LAT, "longitude": LNG, "rayon_m": 90_000, "raison": "Feu de forêt, risque élevé."},
    {"mode": "zone", "zone_id": 424242, "raison": "Feu de forêt, risque élevé : zone saisie."},
    {"mode": "cercle", "latitude": LAT, "longitude": LNG, "rayon_m": 800, "raison": "Court."},
    {"mode": "polygone", "raison": "Feu de forêt, risque élevé : polygone du massif."},
])
def test_reponse_non_conforme_du_modele_les_regles_repondent(client, demo, faux, reponse):
    faux.reponse = reponse
    p = _proposer(client, demo(WALI), _demande(client, demo))
    assert p["origine"] == "regles" and p["echec"] == "reponse_non_conforme" and p["rayon_m"] == 3000


def test_modele_injoignable(client, demo, monkeypatch):
    def injoignable(_faits):
        raise modele.EchecModele("injoignable")

    monkeypatch.setattr(modele, "appeler", injoignable)
    p = _proposer(client, demo(WALI), _demande(client, demo))
    assert p["origine"] == "regles" and p["echec"] == "injoignable"


# ---------------------------------------------------------------------- décision de l'autorité


def test_l_autorite_garde_la_proposition_a_l_acceptation_et_c_est_trace(client, demo, db):
    did = _demande(client, demo)
    wali = demo(WALI)
    p = _proposer(client, wali, did)
    options = client.get("/api/plans/evacuation-au-declenchement/options", headers=auth(wali),
                         params={"type_code": "C4"}).json()
    el_kseur = next(c["id"] for c in options["communes"] if c["nom"] == "El Kseur")
    # Le motif reste à choisir par l'autorité (aucun n'est pré-choisi).
    evacuation = {"latitude": p["latitude"], "longitude": p["longitude"], "rayon_m": p["rayon_m"],
                  "commune_id": el_kseur, "motif_code": "front_feu", "consignes": ["point_regroupement"],
                  "zone_origine": "regles_gardee", "zone_raison": p["raison"]}
    res = client.post(f"/api/demandes/{did}/traiter", headers=auth(wali), json={"accepter": True,
                                                                                "evacuation": evacuation})
    assert res.status_code == 200, res.text
    plan = res.json()["plan"]
    (e,) = client.get(f"/api/plans/{plan['id']}/evacuations", headers=auth(wali)).json()
    assert e["zone_origine"] == "regles_gardee" and e["zone_raison"] == p["raison"] and e["rayon_m"] == 3000
    ligne = db.scalars(select(Journal).where(Journal.action == "EVACUATION_DECIDEE")).all()[-1]
    assert ligne.details["zone_origine"] == "regles_gardee"


def test_zone_tracee_a_la_main_ne_garde_pas_de_raison(client, demo):
    apc = demo(APC)
    res = client.post("/api/plans", headers=auth(apc), json={
        **evac_decl("C2"), "type_code": "C2", "motif": "Crue de l'oued Soummam.",
    })
    assert res.status_code == 201, res.text
    pid = res.json()["id"]
    res = client.post(f"/api/plans/{pid}/evacuations", headers=auth(apc), json={
        "latitude": LAT, "longitude": LNG, "rayon_m": 300, "motif_code": "montee_eaux",
        "zone_origine": "manuelle", "zone_raison": "texte qui ne doit pas être gardé",
    })
    assert res.status_code == 201, res.text
    assert res.json()["zone_origine"] == "manuelle" and res.json()["zone_raison"] == ""
    # Pendant le plan : proposition pour l'autorité du plan ; pas pour un module.
    assert client.get(f"/api/zone-evacuation/plans/{pid}", headers=auth(apc)).status_code == 200
    assert client.get(f"/api/zone-evacuation/plans/{pid}", headers=auth(demo(PCO))).status_code in (403, 404)
    # Origine inconnue refusée.
    res = client.post(f"/api/plans/{pid}/evacuations", headers=auth(apc), json={
        "latitude": LAT, "longitude": LNG, "rayon_m": 300, "motif_code": "montee_eaux", "zone_origine": "devinee",
    })
    assert res.status_code == 422


def test_exercice_pas_de_zone_proposee_par_l_ia(client, demo):
    pid = plan_sans_evacuation(f"{APC}@cadm.dz", "C2", "Exercice de crue.", exercice=True)
    apc = demo(APC)
    assert client.get(f"/api/zone-evacuation/plans/{pid}", headers=auth(apc)).status_code == 409
    corps = {"latitude": LAT, "longitude": LNG, "rayon_m": 300, "motif_code": "montee_eaux"}
    res = client.post(f"/api/plans/{pid}/evacuations", headers=auth(apc), json={**corps, "zone_origine": "ia_gardee"})
    assert res.status_code == 422 and "Exercice" in res.json()["detail"]
    res = client.post(f"/api/plans/{pid}/evacuations", headers=auth(apc), json={**corps, "zone_origine": "manuelle"})
    assert res.status_code == 201, res.text
    with database.new_session() as db:
        assert db.scalars(select(Evacuation).where(Evacuation.plan_id == pid)).one().zone_origine == "manuelle"


def test_declenchement_direct_propose_autour_du_territoire(client, demo):
    p = client.get("/api/zone-evacuation/declenchement", headers=auth(demo(APC)), params={"type_code": "C1"})
    assert p.status_code == 200, p.text
    p = p.json()
    assert p["centre_source"] == "territoire" and p["thinkhazard"]["niveau"] == "HIG"
    assert client.get("/api/zone-evacuation/declenchement", headers=auth(demo(PCO)),
                      params={"type_code": "C1"}).status_code == 403


# ---------------------------------------------------------------------- suite 11, tâche 82


def test_rayons_de_base_reglables_par_l_administrateur(client, demo, admin_token):
    params = client.get("/api/admin/parametres", headers=auth(admin_token)).json()
    # Valeurs par défaut : choix de l'application (décision du 19/12).
    assert params["zone_rayon_c4_m"] == 2000 and params["zone_rayon_c6_m"] == 10_000
    assert params["zone_rayon_defaut_m"] == 1000
    # Bornes de la saisie d'une évacuation (50 m à 20 km).
    for valeur in (10, 25_000):
        res = client.patch("/api/admin/parametres", headers=auth(admin_token), json={"zone_rayon_c4_m": valeur})
        assert res.status_code == 422, res.text
    res = client.patch("/api/admin/parametres", headers=auth(admin_token), json={"zone_rayon_c4_m": 1200})
    assert res.status_code == 200 and res.json()["zone_rayon_c4_m"] == 1200
    # La proposition par les règles suit le réglage (niveau élevé : x 1,5).
    p = _proposer(client, demo(WALI), _demande(client, demo))
    assert p["origine"] == "regles" and p["rayon_m"] == 1800 and p["regles_rayon_m"] == 1800


def test_raison_arabe_ecrite_par_les_regles_sans_le_patch_raison_ar(client, demo, faux):
    faux.reponse = {
        "mode": "cercle", "latitude": LAT, "longitude": LNG, "rayon_m": 2500,
        "raison": "Feu de forêt, risque élevé à Béjaïa : le cercle couvre le versant au-dessus du signalement.",
        "lieux_cites": ["Béjaïa"],
    }
    p = _proposer(client, demo(WALI), _demande(client, demo))
    assert p["origine"] == "ia" and p["raison_ar_regles"] is True
    # Jamais le texte français seul : type, niveau ThinkHazard et rayon, en arabe.
    assert "حريق غابة" in p["raison_ar"] and "مرتفع" in p["raison_ar"] and "2500" in p["raison_ar"]
    assert "Feu" not in p["raison_ar"]


def test_raison_arabe_du_modele_gardee_quand_il_la_donne(client, demo, faux):
    faux.reponse = {
        "mode": "cercle", "latitude": LAT, "longitude": LNG, "rayon_m": 2500,
        "raison": "Feu de forêt, risque élevé à Béjaïa : le cercle couvre le versant au-dessus du signalement.",
        "raison_ar": "حريق غابة، خطر مرتفع في بجاية.", "lieux_cites": ["Béjaïa"],
    }
    p = _proposer(client, demo(WALI), _demande(client, demo))
    assert p["raison_ar"] == "حريق غابة، خطر مرتفع في بجاية." and p["raison_ar_regles"] is False


def test_pluriels_des_equipements_en_francais_et_en_arabe():
    """Suite 11, tâche 84 : plus de « 4 établissement de santés » ni de « 11 équipement sportif ou culturels »."""
    from app.modules.zone_evacuation_ia.service import equipements_ar, equipements_fr

    assert equipements_fr(1, "sante") == "1 établissement de santé"
    assert equipements_fr(4, "sante") == "4 établissements de santé"
    assert equipements_fr(11, "sport_culture") == "11 équipements sportifs ou culturels"
    assert equipements_fr(2, "securite") == "2 postes de sécurité"
    assert equipements_ar(4, "sante") == "مؤسسات صحية: 4"
