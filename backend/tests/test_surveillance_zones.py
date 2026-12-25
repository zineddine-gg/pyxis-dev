"""OC-12 C3 (D29) : surveillance des zones dangereuses par la Protection civile (choix de l'application, BF43).

État de chaque zone (normale, surveillée, interdite) posé par le PCO de la Protection civile du territoire, historique,
signalements reçus dans une zone (sans rien du citoyen), alertes à chaque changement d'état et quand une alerte confirmée
tombe dans une zone surveillée ou interdite."""

import importlib.util
from pathlib import Path

from sqlalchemy import create_engine, inspect, select, text, update

from app.core import database
from app.core.access.permissions import RoleCode
from app.core.database import Base
from app.core.exceptions import BusinessRuleError, ConflictError
from app.core.security import hash_password
from app.modules.auth.models import User
from app.modules.journal.models import Journal
from app.modules.organismes.models import Module
from app.modules.risques.models import ChangementEtatZone, ZoneRisque
from app.modules.risques.referentiel import RETRAIT_SUSPENDU, synchroniser_zones
from app.modules.risques.service import ZoneRisqueService
from app.modules.risques.surveillance import SurveillanceZoneService
from app.modules.territoires.models import Territoire
from app.seed import WILAYA
from tests.conftest import DEMO, auth, territoire_id

URL = "/api/zones-risque"
PC, PCF_PC, M2, PCF_M2 = "resp.m1.elkseur", "pcf.elkseur", "resp.m2.elkseur", "pcf.m2.elkseur"
# Cité des Martyrs (Berchiche), El Kseur : cercle de 500 m autour de (36.6875, 4.8555) dans le référentiel.
BERCHICHE = "Cité des Martyrs (Berchiche)"
DEDANS = ("36.6876", "4.8556")
DEHORS = ("36.7100", "4.8000")  # El Kseur, à plus de 4 km du centre de la zone


MESURES = ["barrages_acces", "patrouilles"]


def _m2_de(compte: str) -> str:
    """Retour du test du 06/12 : seul le module 2 ferme l'accès et le rouvre. Le compte du module 2 du même territoire
    que le PCO de la Protection civile donné (créé s'il n'existe pas)."""
    if not compte.startswith("resp.m1."):
        return compte
    m2 = "resp.m2." + compte[len("resp.m1."):]
    with database.new_session() as db:
        if db.scalar(select(User).where(User.email == f"{m2}@cadm.dz")) is None:
            pc = db.scalar(select(User).where(User.email == f"{compte}@cadm.dz"))
            module = db.scalar(select(Module).where(Module.numero == 2))
            if pc is not None:
                db.add(User(nom_complet=f"{m2} (test)", email=f"{m2}@cadm.dz", mot_de_passe_hash=hash_password(DEMO),
                            role_code=RoleCode.RESPONSABLE_MODULE, module_id=module.id,
                            territoire_id=pc.territoire_id, actif=True))
                db.commit()
    return m2


def _zone(client, demo, libelle=BERCHICHE, commune="El Kseur") -> dict:
    zones = client.get(URL, headers=auth(demo("wali"))).json()
    return next(z for z in zones if z["libelle"] == libelle and z["territoire"] == commune)


def _zone_commune_entiere(client, demo, commune="El Kseur") -> dict:
    zones = client.get(URL, headers=auth(demo("wali"))).json()
    return next(z for z in zones if z["territoire"] == commune and z["rayon_m"] is None)


_LU = object()


def _etat_lu(zid) -> str:
    """L'état que l'écran affiche : celui de la zone en base au moment de la demande."""
    with database.new_session() as db:
        zone = db.get(ZoneRisque, zid)
        return zone.etat_surveillance if zone is not None else "normale"


def _changer(client, demo, zid, etat, compte=PC, motif="Crue annoncée par la météo pour la nuit.", etat_actuel=_LU,
             motif_code="autre", **extra):
    """Envoie l'état lu (`etat_actuel`), comme l'écran ; `etat_actuel=None` n'en envoie aucun. Le motif est envoyé comme
    précision du motif prédéfini `motif_code` (« autre » par défaut, qui l'exige)."""
    data = {"etat": etat, "motif_code": motif_code, "precision": motif, **extra}
    if "interdite" in (etat, _etat_lu(zid)):
        compte = _m2_de(compte)
        if etat == "interdite":
            data.setdefault("mesures", MESURES)
    if etat_actuel is _LU:
        data["etat_actuel"] = _etat_lu(zid)
    elif etat_actuel is not None:
        data["etat_actuel"] = etat_actuel
    return client.post(f"{URL}/{zid}/surveillance", headers=auth(demo(compte)), json=data)


def _signaler(client, demo, position=DEDANS, categorie="inondation") -> int:
    citoyen = demo("citoyen.elkseur")
    res = client.post("/api/signalements", headers=auth(citoyen), data={
        "categorie": categorie, "description": "L'eau monte dans la rue, les caves sont inondées.",
        "commune_id": str(territoire_id(client, citoyen, "El Kseur")), "latitude": position[0], "longitude": position[1],
    })
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _confirmer(client, demo, sid, compte=PC):
    res = client.post(f"/api/signalements/{sid}/confirmer", headers=auth(demo(compte)), json={"gravite": 3})
    assert res.status_code == 200, res.text


def _notifs(client, token, evenement) -> list[dict]:
    rows = client.get("/api/notifications", headers=auth(token)).json()
    return [n for n in rows if n["evenement"] == evenement]


def _journal(action: str) -> list[Journal]:
    with database.new_session() as db:
        return list(db.scalars(select(Journal).where(Journal.action == action).order_by(Journal.id)))


# ------------------------------------------------------------------ 1. lecture de l'état


def test_every_zone_starts_normal_and_is_read_by_modules_and_authorities_of_its_territory(client, demo):
    zone = _zone(client, demo)
    zid = zone["id"]
    # Lisible par les comptes des modules et les autorités dont le territoire concerne la zone.
    for compte in (PC, PCF_PC, M2, PCF_M2, "agent.m1.elkseur", "resp.m3.elkseur", "directeur.m1", "apc.elkseur",
                   "wali", "ministre"):
        res = client.get(f"{URL}/{zid}/surveillance", headers=auth(demo(compte)))
        assert res.status_code == 200, (compte, res.text)
        body = res.json()
        assert (body["etat"], body["etat_libelle"], body["historique"]) == ("normale", "Normale", []), compte
        assert body["peut_modifier"] is (compte == PC), compte
        assert body["peut_voir_signalements"] is (compte in (PC, PCF_PC, "directeur.m1")), compte
    # Pas pour une autre commune, ni pour les comptes hors modules et autorités (D30 ouvrira les zones interdites au
    # citoyen) ; une autre wilaya ne voit même pas la zone.
    for compte in ("resp.m1.bejaia", "apc.bejaia", "citoyen.elkseur", "sg.elkseur", "sg.wilaya"):
        assert client.get(f"{URL}/{zid}/surveillance", headers=auth(demo(compte))).status_code == 403, compte
    assert client.get(f"{URL}/{zid}/surveillance", headers=auth(demo("wali.15"))).status_code == 404
    assert client.get(f"{URL}/999999/surveillance", headers=auth(demo(PC))).status_code == 404
    assert client.get(f"{URL}/{zid}/surveillance").status_code == 401
    # Dans la liste des zones, l'état n'est donné qu'à ceux qui le lisent.
    assert _zone(client, demo)["etat_surveillance"] == "normale"
    citoyen = client.get(URL, headers=auth(demo("citoyen.elkseur"))).json()
    assert {z["etat_surveillance"] for z in citoyen} == {None}
    bejaia = {z["libelle"]: z for z in client.get(URL, headers=auth(demo("resp.m1.bejaia"))).json()}
    assert bejaia[BERCHICHE]["etat_surveillance"] is None
    # Aucune zone surveillée ni interdite au départ.
    assert client.get(f"{URL}/surveillance", headers=auth(demo(PC))).json() == []


# ------------------------------------------------------------------ 2. changement d'état


def test_only_the_civil_protection_pco_of_the_territory_changes_the_state_with_a_reason(client, demo):
    zid = _zone(client, demo)["id"]
    for compte in (PCF_PC, M2, "agent.m1.elkseur", "resp.m1.bejaia", "directeur.m1", "apc.elkseur", "wali",
                   "sg.elkseur", "citoyen.elkseur"):
        assert _changer(client, demo, zid, "surveillee", compte).status_code == 403, compte
    assert _changer(client, demo, zid, "surveillee", "wali.15").status_code == 404
    # Validation : état connu, motif prédéfini connu et permis pour le nouvel état, précision obligatoire pour « autre »
    # (5 caractères au moins, blancs seuls refusés), 1 000 caractères au plus.
    assert _changer(client, demo, zid, "fermee").status_code == 422
    assert _changer(client, demo, zid, "surveillee", motif_code="crue_inventee").status_code == 422
    assert _changer(client, demo, zid, "surveillee", motif_code=None).status_code == 422
    assert _changer(client, demo, zid, "surveillee", motif_code="danger_ecarte").status_code == 422
    assert _changer(client, demo, zid, "surveillee", motif_code="danger_immediat").status_code == 422
    assert _changer(client, demo, zid, "surveillee", motif="Non").status_code == 400
    assert _changer(client, demo, zid, "surveillee", motif=" " * 8).status_code == 400
    assert _changer(client, demo, zid, "surveillee", motif="x" * 1001).status_code == 422
    assert _changer(client, demo, zid, "normale").status_code == 409  # déjà normale

    res = _changer(client, demo, zid, "surveillee")
    assert res.status_code == 200, res.text
    body = res.json()
    assert (body["etat"], body["etat_libelle"], body["motif"]) == (
        "surveillee", "Surveillée", "Autre : Crue annoncée par la météo pour la nuit.")
    assert (body["motif_code"], body["precision"]) == ("autre", "Crue annoncée par la météo pour la nuit.")
    assert body["modifie_par"] == "PCO module 1 — El Kseur (démo)" and body["modifie_le"] is not None
    assert [(h["ancien_etat"], h["nouvel_etat"]) for h in body["historique"]] == [("normale", "surveillee")]
    # L'écran affichait un état périmé : refus, rien n'est écrit.
    assert _changer(client, demo, zid, "interdite", etat_actuel="normale").status_code == 409
    res = _changer(client, demo, zid, "interdite", motif="Oued en crue : accès dangereux.", etat_actuel="surveillee")
    assert res.status_code == 200, res.text
    historique = res.json()["historique"]
    assert [(h["ancien_etat"], h["nouvel_etat"], h["nouvel_libelle"]) for h in historique] == [
        ("surveillee", "interdite", "Interdite d'accès"), ("normale", "surveillee", "Surveillée")]
    # Retour du test du 06/12 : c'est le module 2 qui ferme l'accès.
    assert historique[0]["auteur"] == "PCO module 2 — El Kseur (démo)"
    # Journal : chaque changement, avec l'ancien et le nouvel état.
    entrees = _journal("ZONE_ETAT_MODIFIE")
    assert [(e.details["ancien"], e.details["nouveau"]) for e in entrees] == [("normale", "surveillee"), ("surveillee", "interdite")]
    assert all(e.objet_id == zid and e.objet_type == "zone_risque" for e in entrees)
    # La date de la zone reste celle du secrétaire général ; l'historique est en base.
    with database.new_session() as db:
        assert len(list(db.scalars(select(ChangementEtatZone).where(ChangementEtatZone.zone_id == zid)))) == 2


def test_a_concurrent_change_is_refused_instead_of_overwritten(client, demo):
    """Deux PCO décident en même temps : le second, qui a lu l'ancien état, reçoit 409 (pas d'état écrasé)."""
    zid = _zone(client, demo)["id"]
    with database.new_session() as db:
        pco = db.scalar(select(User).where(User.email == "resp.m1.elkseur@cadm.dz"))
        service = SurveillanceZoneService(db)
        lue = db.get(ZoneRisque, zid)  # zone lue (gardée en mémoire de la session) : « normale »
        with database.new_session() as autre:
            autre.execute(update(ZoneRisque).where(ZoneRisque.id == zid).values(etat_surveillance="interdite"))
            autre.commit()
        try:
            # L'écran (comme la session) affiche encore « normale » : le refus vient du contrôle refait en base.
            service.changer_etat(zid, pco, "surveillee", "autre", "Surveillance renforcée cette nuit.", "normale")
            raise AssertionError(f"changement accepté sur un état périmé ({lue.etat_surveillance})")
        except ConflictError:
            pass
        assert list(db.scalars(select(ChangementEtatZone))) == []
    assert client.get(f"{URL}/{zid}/surveillance", headers=auth(demo(PC))).json()["etat"] == "interdite"


# ------------------------------------------------------------------ 3. alertes à chaque changement


def test_each_change_alerts_civil_protection_and_module_2_when_access_is_forbidden(client, demo):
    zid = _zone(client, demo)["id"]
    assert _changer(client, demo, zid, "surveillee").status_code == 200
    for compte in (PCF_PC, "directeur.m1"):
        notifs = _notifs(client, demo(compte), "ZONE_ETAT_CHANGE")
        assert len(notifs) == 1, compte
        assert notifs[0]["objet_type"] == "zone_risque" and notifs[0]["objet_id"] == zid
        assert BERCHICHE in notifs[0]["message"] and "normale → surveillée" in notifs[0]["message"]
    # Ni l'auteur, ni le module 2 (la zone n'est pas interdite), ni une autre commune, ni l'autorité (accès pas fermé).
    for compte in (PC, M2, PCF_M2, "resp.m1.bejaia", "pcf.bejaia", "apc.elkseur", "wali", "resp.m3.elkseur"):
        assert _notifs(client, demo(compte), "ZONE_ETAT_CHANGE") == [], compte

    assert _changer(client, demo, zid, "interdite", motif="Oued en crue : accès dangereux.").status_code == 200
    for compte in (PCF_M2, "directeur.m2"):
        notifs = _notifs(client, demo(compte), "ZONE_ETAT_CHANGE")
        assert len(notifs) == 1 and "surveillée → interdite d'accès" in notifs[0]["message"], compte
    # Le PCO du module 2 d'El Kseur a fermé l'accès lui-même : il n'est pas prévenu de son propre geste ; la
    # Protection civile l'est.
    assert _notifs(client, demo(M2), "ZONE_ETAT_CHANGE") == []
    assert _notifs(client, demo(M2), "INTERDICTION_A_FAIRE_RESPECTER") == []
    assert len(_notifs(client, demo(PCF_PC), "ZONE_ETAT_CHANGE")) == 2
    assert len(_notifs(client, demo(PC), "ZONE_ETAT_CHANGE")) == 1
    # Fin de l'interdiction (par le module 2) : la Protection civile et le PCF du module 2 sont prévenus.
    assert _changer(client, demo, zid, "normale", motif="Décrue constatée sur place.").status_code == 200
    assert len(_notifs(client, demo(PCF_M2), "ZONE_ETAT_CHANGE")) == 2
    assert len(_notifs(client, demo(PC), "ZONE_ETAT_CHANGE")) == 2
    # L'autorité de la commune apprend la fermeture et la réouverture, pas la simple surveillance ; le wali, sans plan
    # de wilaya, n'est pas concerné.
    avis = [n["message"] for n in reversed(_notifs(client, demo("apc.elkseur"), "ZONE_ETAT_CHANGE"))]
    assert len(avis) == 2 and avis[0].startswith("Accès fermé") and avis[1].startswith("Accès rouvert")
    assert _notifs(client, demo("wali"), "ZONE_ETAT_CHANGE") == []
    # Le journal garde les destinataires des modules.
    dernier = _journal("ZONE_ETAT_MODIFIE")[-1]
    with database.new_session() as db:
        m2 = db.scalar(select(User.id).where(User.email == "pcf.m2.elkseur@cadm.dz"))
        apc = db.scalar(select(User.id).where(User.email == "apc.elkseur@cadm.dz"))
    assert m2 in dernier.details["destinataires"] and apc not in dernier.details["destinataires"]


# ------------------------------------------------------------------ 4. zones surveillées et interdites (prépare D30)


def test_forbidden_zones_are_listed_by_a_route(client, demo):
    berchiche = _zone(client, demo)
    entiere = _zone_commune_entiere(client, demo)
    assert _changer(client, demo, berchiche["id"], "interdite").status_code == 200
    assert _changer(client, demo, entiere["id"], "surveillee").status_code == 200
    for compte in (PC, "agent.m2.elkseur", "apc.elkseur", "wali"):
        rows = client.get(f"{URL}/surveillance", headers=auth(demo(compte))).json()
        assert [(r["zone_id"], r["etat"]) for r in rows] == [(berchiche["id"], "interdite"), (entiere["id"], "surveillee")], compte
        interdites = client.get(f"{URL}/surveillance", headers=auth(demo(compte)), params={"etat": "interdite"}).json()
        assert [r["zone_id"] for r in interdites] == [berchiche["id"]], compte
    zone = interdites[0]
    # Emprise donnée pour la carte (D30).
    assert (zone["latitude"], zone["longitude"], zone["rayon_m"]) == (berchiche["latitude"], berchiche["longitude"], berchiche["rayon_m"])
    assert zone["etat_libelle"] == "Interdite d'accès" and zone["motif"]
    # Une autre commune ne lit pas les zones d'El Kseur ; le citoyen pas encore (D30).
    assert client.get(f"{URL}/surveillance", headers=auth(demo("resp.m1.bejaia"))).json() == []
    assert client.get(f"{URL}/surveillance", headers=auth(demo("citoyen.elkseur"))).status_code == 403
    assert client.get(f"{URL}/surveillance", headers=auth(demo(PC)), params={"etat": "fermee"}).status_code == 422
    normales = client.get(f"{URL}/surveillance", headers=auth(demo(PC)), params={"etat": "normale"}).json()
    assert berchiche["id"] not in {r["zone_id"] for r in normales} and normales


def test_a_watched_zone_cannot_be_withdrawn_until_it_is_back_to_normal(client, demo):
    zid = _zone(client, demo)["id"]
    sg = auth(demo("sg.elkseur"))
    assert _changer(client, demo, zid, "surveillee").status_code == 200
    res = client.post(f"{URL}/{zid}/retirer", headers=sg, json={"motif": "Zone mal placée sur la carte."})
    assert res.status_code == 409 and "Protection civile" in res.json()["detail"]
    assert _changer(client, demo, zid, "normale", motif="Plus de danger constaté.").status_code == 200
    assert client.post(f"{URL}/{zid}/retirer", headers=sg, json={"motif": "Zone mal placée sur la carte."}).status_code == 200
    # Zone retirée : plus de surveillance.
    assert client.get(f"{URL}/{zid}/surveillance", headers=auth(demo(PC))).status_code == 404
    assert _changer(client, demo, zid, "surveillee").status_code == 404
    assert client.get(f"{URL}/{zid}/surveillance", headers=sg).status_code == 403


# ------------------------------------------------------------------ 5. signalements reçus dans une zone


def test_reports_received_in_a_zone_are_listed_for_civil_protection_without_the_citizen(client, demo):
    berchiche = _zone(client, demo)
    entiere = _zone_commune_entiere(client, demo)
    dedans = _signaler(client, demo, DEDANS)
    dehors = _signaler(client, demo, DEHORS)
    _confirmer(client, demo, dedans)

    res = client.get(f"{URL}/{berchiche['id']}/signalements", headers=auth(demo(PC)))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total"] == 1 and [s["id"] for s in body["items"]] == [dedans]
    item = body["items"][0]
    assert item["statut"] == "confirme" and item["gravite"] == 3 and item["commune"] == "El Kseur"
    assert item["reference"] == f"SIG-{dedans:05d}" and item["type_libelle"] == "Inondation"
    assert 0 <= item["distance_m"] < 50
    # Rien du citoyen : ni auteur, ni description, ni photo, ni adresse, ni position.
    for cle in ("auteur", "auteur_id", "description", "photo", "photo_fichier", "adresse", "latitude", "longitude"):
        assert cle not in item, cle
    # Zone sans emprise : toute la commune (les deux signalements), sans distance ; filtre par statut.
    rows = client.get(f"{URL}/{entiere['id']}/signalements", headers=auth(demo(PC))).json()
    assert [s["id"] for s in rows["items"]] == [dehors, dedans] and {s["distance_m"] for s in rows["items"]} == {None}
    filtre = client.get(f"{URL}/{entiere['id']}/signalements", headers=auth(demo(PC)), params={"statut": "non_verifie"}).json()
    assert [s["id"] for s in filtre["items"]] == [dehors]
    page = client.get(f"{URL}/{entiere['id']}/signalements", headers=auth(demo(PC)), params={"limit": 1, "offset": 1}).json()
    assert page["total"] == 2 and [s["id"] for s in page["items"]] == [dedans]
    assert client.get(f"{URL}/{entiere['id']}/signalements", headers=auth(demo(PC)), params={"statut": "x"}).status_code == 422
    assert client.get(f"{URL}/{entiere['id']}/signalements", headers=auth(demo(PC)), params={"limit": 500}).status_code == 422
    # Nombre de signalements dans le détail : Protection civile seule.
    detail = client.get(f"{URL}/{berchiche['id']}/surveillance", headers=auth(demo(PCF_PC))).json()
    assert (detail["signalements"], detail["signalements_confirmes"]) == (1, 1)
    detail = client.get(f"{URL}/{berchiche['id']}/surveillance", headers=auth(demo(M2))).json()
    assert (detail["signalements"], detail["signalements_confirmes"]) == (None, None)
    # Qui lit la liste : PCO et PCF de la Protection civile du territoire.
    for compte in (PCF_PC, "directeur.m1"):
        assert client.get(f"{URL}/{berchiche['id']}/signalements", headers=auth(demo(compte))).json()["total"] == 1, compte
    for compte in (M2, "agent.m1.elkseur", "apc.elkseur", "wali", "resp.m1.bejaia", "citoyen.elkseur", "sg.elkseur"):
        assert client.get(f"{URL}/{berchiche['id']}/signalements", headers=auth(demo(compte))).status_code == 403, compte
    assert client.get(f"{URL}/{berchiche['id']}/signalements", headers=auth(demo("wali.15"))).status_code == 404


# ------------------------------------------------------------------ 6. alerte confirmée dans une zone surveillée


def test_a_confirmed_alert_in_a_watched_or_forbidden_zone_alerts_the_civil_protection_pco(client, demo):
    zid = _zone(client, demo)["id"]
    # Types différents : trois alertes, pas une seule carte (regroupement du 25/12).
    # Zone normale : rien.
    sid = _signaler(client, demo, DEDANS, "incendie_foret")
    _confirmer(client, demo, sid)
    assert _notifs(client, demo(PC), "ALERTE_DANS_ZONE") == []

    assert _changer(client, demo, zid, "surveillee").status_code == 200
    # Pas encore confirmée : rien ; rejetée : rien.
    sid = _signaler(client, demo, DEDANS)
    assert _notifs(client, demo(PC), "ALERTE_DANS_ZONE") == []
    rejet = _signaler(client, demo, DEDANS, "fuite_gaz")
    assert client.post(f"/api/signalements/{rejet}/rejeter", headers=auth(demo(PC)),
                       json={"nature": "bonne_foi", "motif": "Fausse alerte vérifiée."}).status_code == 200
    _confirmer(client, demo, sid)
    notifs = _notifs(client, demo(PC), "ALERTE_DANS_ZONE")
    assert len(notifs) == 1 and notifs[0]["objet_type"] == "signalement" and notifs[0]["objet_id"] == sid
    assert BERCHICHE in notifs[0]["message"] and "surveillée" in notifs[0]["message"]
    # Le PCO de la Protection civile seul : ni le module 2, ni le PCF, ni l'autorité.
    for compte in (M2, PCF_PC, "apc.elkseur", "resp.m1.bejaia"):
        assert _notifs(client, demo(compte), "ALERTE_DANS_ZONE") == [], compte
    entree = [e for e in _journal("ALERTE_DANS_ZONE") if e.objet_id == sid]
    assert len(entree) == 1 and entree[0].details["zones"] == [zid] and entree[0].details["etats"] == ["surveillee"]

    # Hors de la zone : rien. Zone interdite : alerte qui le dit.
    _confirmer(client, demo, _signaler(client, demo, DEHORS, "accident_route"))
    assert len(_notifs(client, demo(PC), "ALERTE_DANS_ZONE")) == 1
    assert _changer(client, demo, zid, "interdite").status_code == 200
    sid = _signaler(client, demo, DEDANS, "accident_industriel")
    _confirmer(client, demo, sid)
    dernier = _notifs(client, demo(PC), "ALERTE_DANS_ZONE")[0]
    assert dernier["objet_id"] == sid and "interdite d'accès" in dernier["message"]


def test_one_of_the_merged_reports_inside_the_zone_is_enough(client, demo):
    """Regroupement (25/12) : premier témoin hors du cercle, deuxième dedans, une seule carte."""
    zid = _zone(client, demo)["id"]
    assert _changer(client, demo, zid, "surveillee").status_code == 200
    premier = _signaler(client, demo, ("36.6950", "4.8556"))  # à environ 830 m du centre
    deuxieme = _signaler(client, demo, DEDANS)
    cartes = client.get("/api/module/alertes", headers=auth(demo(PC))).json()
    assert [c["id"] for c in cartes] == [premier]
    recus = client.get(f"{URL}/{zid}/signalements", headers=auth(demo(PC))).json()
    assert [s["id"] for s in recus["items"]] == [deuxieme]
    _confirmer(client, demo, premier)
    (notif,) = _notifs(client, demo(PC), "ALERTE_DANS_ZONE")
    assert notif["objet_id"] == premier and BERCHICHE in notif["message"]


# ------------------------------------------------------------------ 7. base reprise et remise à zéro


def test_an_existing_database_gets_the_state_columns_with_normal_by_default(tmp_path):
    moteur = create_engine(f"sqlite:///{tmp_path / 'ancienne.db'}")
    with moteur.begin() as conn:
        conn.execute(text("CREATE TABLE zones_risque (id INTEGER PRIMARY KEY, libelle VARCHAR(120))"))
        conn.execute(text("INSERT INTO zones_risque (libelle) VALUES ('Zone ancienne')"))
    database._upgrade_schema(moteur)
    database._upgrade_schema(moteur)  # idempotent
    colonnes = {c["name"] for c in inspect(moteur).get_columns("zones_risque")}
    assert {"etat_surveillance", "etat_motif", "etat_modifie_le", "etat_modifie_par_id"} <= colonnes
    with moteur.connect() as conn:
        assert conn.execute(text("SELECT etat_surveillance, etat_motif FROM zones_risque")).all() == [("normale", None)]
    moteur.dispose()


def test_demo_reset_empties_the_state_history():
    chemin = Path(__file__).resolve().parents[1] / "scripts" / "vider_activite.py"
    spec = importlib.util.spec_from_file_location("vider_activite", chemin)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    assert "changements_etat_zone" in script.ACTIVITE
    # Elle ne référence que des tables gardées (zones, comptes) : aucune table d'activité à vider avant elle.
    cibles = {fk.column.table.name for fk in Base.metadata.tables["changements_etat_zone"].foreign_keys}
    assert cibles == {"zones_risque", "utilisateurs"}
    assert "etat_surveillance = 'normale'" in chemin.read_text(encoding="utf-8")


# ------------------------------------------------------------------ 8. corrections de la relecture


PC_WILAYA = "resp.m1.wilaya"


def _pco_secours_wilaya():
    """PCO de la Protection civile de la wilaya de Béjaïa (le jeu de démonstration n'en a pas)."""
    with database.new_session() as db:
        wilaya = db.scalar(select(Territoire).where(Territoire.type == "wilaya", Territoire.nom == WILAYA[1]))
        secours = db.scalar(select(Module).where(Module.numero == 1))
        db.add(User(nom_complet="PCO module 1 — wilaya de Béjaïa (test)", email=f"{PC_WILAYA}@cadm.dz",
                    mot_de_passe_hash=hash_password(DEMO), role_code=RoleCode.RESPONSABLE_MODULE,
                    module_id=secours.id, territoire_id=wilaya.id, actif=True))
        db.commit()


def _signaler_a(client, demo, citoyen, commune, position) -> int:
    token = demo(citoyen)
    res = client.post("/api/signalements", headers=auth(token), data={
        "categorie": "inondation", "description": "L'eau monte dans la rue, les caves sont inondées.",
        "commune_id": str(territoire_id(client, token, commune)), "latitude": position[0], "longitude": position[1],
    })
    assert res.status_code == 201, res.text
    return res.json()["id"]


def test_a_zone_overflowing_on_another_commune_does_not_show_its_reports(client, demo):
    """Un cercle d'El Kseur qui déborde (20 km) jusqu'à Béjaïa ne montre pas au PCO d'El Kseur les alertes de Béjaïa,
    qu'il ne peut pas ouvrir ailleurs, et ne le prévient pas quand elles sont confirmées."""
    _pco_secours_wilaya()
    zid = _zone(client, demo)["id"]
    res = client.patch(f"{URL}/{zid}", headers=auth(demo("sg.elkseur")), json={"rayon_m": 20000})
    assert res.status_code == 200, res.text
    kseur = _signaler(client, demo, DEDANS)
    bejaia = _signaler_a(client, demo, "citoyen.bejaia", "Béjaïa", ("36.7300", "5.0200"))  # à environ 15 km du centre
    # Le PCO d'El Kseur ne voit pas l'alerte de Béjaïa ailleurs : pas plus dans la zone, ni dans les compteurs.
    assert client.get(f"/api/signalements/{bejaia}", headers=auth(demo(PC))).status_code == 404
    for compte in (PC, PCF_PC):
        rows = client.get(f"{URL}/{zid}/signalements", headers=auth(demo(compte))).json()
        assert (rows["total"], [s["id"] for s in rows["items"]]) == (1, [kseur]), compte
        detail = client.get(f"{URL}/{zid}/surveillance", headers=auth(demo(compte))).json()
        assert detail["signalements"] == 1, compte
    # La Protection civile de la wilaya couvre les deux communes : elle voit les deux.
    for compte in ("directeur.m1", PC_WILAYA):
        rows = client.get(f"{URL}/{zid}/signalements", headers=auth(demo(compte))).json()
        assert {s["id"] for s in rows["items"]} == {kseur, bejaia}, compte

    # Zone surveillée, alerte de Béjaïa confirmée par le PCO de Béjaïa : ni El Kseur (qui ne voit pas l'alerte), ni
    # Béjaïa (qui ne lit pas la surveillance d'une zone d'El Kseur) ; le PCO de la wilaya, qui voit les deux, oui.
    assert _changer(client, demo, zid, "surveillee").status_code == 200
    _confirmer(client, demo, bejaia, "resp.m1.bejaia")
    for compte in (PC, "resp.m1.bejaia", PCF_PC):
        assert _notifs(client, demo(compte), "ALERTE_DANS_ZONE") == [], compte
    notifs = _notifs(client, demo(PC_WILAYA), "ALERTE_DANS_ZONE")
    assert len(notifs) == 1 and notifs[0]["objet_id"] == bejaia and BERCHICHE in notifs[0]["message"]
    with database.new_session() as db:
        pco_wilaya = db.scalar(select(User.id).where(User.email == f"{PC_WILAYA}@cadm.dz"))
    entree = [e for e in _journal("ALERTE_DANS_ZONE") if e.objet_id == bejaia]
    assert len(entree) == 1 and entree[0].details["destinataires"] == [pco_wilaya]
    # Une alerte d'El Kseur dans la même zone prévient toujours le PCO d'El Kseur.
    _confirmer(client, demo, kseur)
    assert [n["objet_id"] for n in _notifs(client, demo(PC), "ALERTE_DANS_ZONE")] == [kseur]


def _zone_wilaya(client, demo, **extra) -> int:
    sg = demo("sg.wilaya")
    data = {
        "territoire_id": territoire_id(client, sg, WILAYA[1], "wilaya"), "type_code": "C2", "niveau": "eleve",
        "libelle": "Berges de la Soummam à El Kseur", "description": "Crue de la Soummam : berges instables en hiver.",
        "latitude": 36.6833, "longitude": 4.85, "rayon_m": 1000, "communes": ["El Kseur"],
        "sources": [{"titre": "Zone d'essai des tests", "url": ""}],
    }
    data.update(extra)
    res = client.post(URL, headers=auth(sg), json=data)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def test_a_wilaya_zone_alerts_the_modules_of_the_communes_where_it_lies(client, demo):
    _pco_secours_wilaya()
    zid = _zone_wilaya(client, demo)
    # Le PCO d'une commune lit la zone de wilaya mais ne la change pas ; celui de la wilaya, oui.
    assert client.get(f"{URL}/{zid}/surveillance", headers=auth(demo(PC))).status_code == 200
    assert _changer(client, demo, zid, "interdite", PC).status_code == 403
    assert _changer(client, demo, zid, "interdite", PC_WILAYA).status_code == 200
    # Modules 1 et 2 de la wilaya et d'El Kseur, où se trouve la zone (D30 : le module 2 de la commune l'appliquera).
    for compte in ("directeur.m1", "directeur.m2", PC, PCF_PC, PCF_M2):
        notifs = _notifs(client, demo(compte), "ZONE_ETAT_CHANGE")
        assert len(notifs) == 1 and notifs[0]["objet_id"] == zid, compte
    # D30 : le PCO du module 2 d'El Kseur reçoit la charge de l'interdiction à la place.
    assert len(_notifs(client, demo(M2), "INTERDICTION_A_FAIRE_RESPECTER")) == 1
    # Pas Béjaïa (à 19 km, non citée), ni les autres modules, ni l'auteur.
    for compte in ("resp.m1.bejaia", "pcf.bejaia", "resp.m2.bejaia", "pcf.m2.bejaia", "resp.m3.elkseur",
                   "resp.m2.wilaya", "apc.bejaia"):
        assert _notifs(client, demo(compte), "ZONE_ETAT_CHANGE") == [], compte
    # Accès fermé : le wali (zone de wilaya) et le président de l'APC de la commune où elle se trouve le savent.
    for compte in ("wali", "apc.elkseur"):
        assert len(_notifs(client, demo(compte), "ZONE_ETAT_CHANGE")) == 1, compte
    # Le module 2 de la wilaya a fermé l'accès : la Protection civile de la wilaya en est prévenue.
    assert len(_notifs(client, demo(PC_WILAYA), "ZONE_ETAT_CHANGE")) == 1

    # Zone de wilaya sans emprise : toute la wilaya, donc toutes ses communes.
    entiere = _zone_wilaya(client, demo, libelle="Crues de la vallée de la Soummam", latitude=None, longitude=None,
                           rayon_m=None, communes=[])
    assert _changer(client, demo, entiere, "surveillee", PC_WILAYA).status_code == 200
    for compte in ("resp.m1.bejaia", "pcf.bejaia", PC, "directeur.m1"):
        assert [n["objet_id"] for n in _notifs(client, demo(compte), "ZONE_ETAT_CHANGE")][0] == entiere, compte
    # Le module 2 n'est prévenu que d'une interdiction.
    assert _notifs(client, demo("resp.m2.bejaia"), "ZONE_ETAT_CHANGE") == []
    with database.new_session() as db:
        service = SurveillanceZoneService(db)
        communes = service.communes_de_la_zone(db.get(ZoneRisque, zid))
        noms = {db.get(Territoire, i).nom for i in communes}
        assert noms == {"El Kseur"}
        toutes = {t.id for t in db.scalars(select(Territoire).where(Territoire.type == "commune",
                                                                     Territoire.parent_id == db.get(ZoneRisque, zid).territoire_id,
                                                                     Territoire.actif.is_(True)))}
        assert service.communes_de_la_zone(db.get(ZoneRisque, entiere)) == toutes


def test_a_watched_zone_cannot_be_moved_or_redrawn_until_it_is_back_to_normal(client, demo):
    zid = _zone(client, demo)["id"]
    sg = auth(demo("sg.wilaya"))
    avant = _zone(client, demo)
    assert _changer(client, demo, zid, "interdite").status_code == 200
    bejaia = territoire_id(client, demo(PC), "Béjaïa")
    for changement in ({"territoire_id": bejaia, "latitude": 36.75, "longitude": 5.06}, {"rayon_m": 800},
                       {"latitude": 36.69, "longitude": 4.86}, {"communes": ["El Kseur", "Oued Ghir"]}):
        res = client.patch(f"{URL}/{zid}", headers=sg, json=changement)
        assert res.status_code == 409 and "Protection civile" in res.json()["detail"], changement
    apres = _zone(client, demo)
    assert {k: apres[k] for k in ("territoire_id", "latitude", "longitude", "rayon_m", "communes")} == \
           {k: avant[k] for k in ("territoire_id", "latitude", "longitude", "rayon_m", "communes")}
    assert [e for e in _journal("ZONE_RISQUE_MODIFIEE") if e.objet_id == zid] == []
    # Le reste (description, niveau…) se corrige toujours.
    res = client.patch(f"{URL}/{zid}", headers=sg, json={"description": "Cité inondée à chaque forte pluie (plan 2024-2025)."})
    assert res.status_code == 200, res.text
    assert client.get(f"{URL}/{zid}/surveillance", headers=auth(demo(PC))).json()["etat"] == "interdite"
    # Remise à l'état normal par la Protection civile : la zone peut être déplacée.
    assert _changer(client, demo, zid, "normale", motif="Décrue constatée sur place.").status_code == 200
    res = client.patch(f"{URL}/{zid}", headers=sg, json={"territoire_id": bejaia, "latitude": 36.75, "longitude": 5.06})
    assert res.status_code == 200, res.text


def test_the_state_guards_are_checked_again_in_the_database(client, demo):
    """Écrans périmés : le secrétaire général a lu une zone « normale » que la Protection civile vient d'interdire, ou le
    PCO une zone que le secrétaire général vient de déplacer. Le second refusé (409), rien n'est écrit."""
    zid = _zone(client, demo)["id"]
    with database.new_session() as db:
        sg = db.scalar(select(User).where(User.email == "sg.elkseur@cadm.dz"))
        service = ZoneRisqueService(db)
        # Zone gardée en mémoire de la session (la référence l'y retient) : la lecture dit « normale », donc le premier
        # refus vient du contrôle refait en base (après lui, l'annulation recharge la zone).
        lue = db.get(ZoneRisque, zid)
        assert lue.etat_surveillance == "normale"
        with database.new_session() as autre:
            autre.execute(update(ZoneRisque).where(ZoneRisque.id == zid).values(etat_surveillance="interdite"))
            autre.commit()
        for appel in (lambda: service.modifier(sg, zid, {"rayon_m": 800}),
                      lambda: service.retirer(sg, zid, "Zone mal placée sur la carte.")):
            try:
                appel()
                raise AssertionError("changement accepté sur une zone interdite")
            except ConflictError as exc:
                assert "interdite" in str(exc)
    with database.new_session() as db:
        zone = db.get(ZoneRisque, zid)
        assert (zone.rayon_m, zone.actif) == (500, True)
        db.execute(update(ZoneRisque).where(ZoneRisque.id == zid).values(etat_surveillance="normale"))
        db.commit()

    bejaia = territoire_id(client, demo(PC), "Béjaïa")
    with database.new_session() as db:
        pco = db.scalar(select(User).where(User.email == "resp.m1.elkseur@cadm.dz"))
        service = SurveillanceZoneService(db)
        # Lue à El Kseur et gardée en mémoire : les droits passent sur cette lecture, le refus vient de la base.
        lue = db.get(ZoneRisque, zid)
        assert lue.territoire_id != bejaia
        with database.new_session() as autre:
            autre.execute(update(ZoneRisque).where(ZoneRisque.id == zid).values(territoire_id=bejaia))
            autre.commit()
        try:
            service.changer_etat(zid, pco, "surveillee", "autre", "Oued en crue : accès dangereux.", "normale")
            raise AssertionError("état changé sur une zone déplacée hors du territoire du PCO")
        except ConflictError:
            pass
        assert list(db.scalars(select(ChangementEtatZone))) == []


def test_the_reference_sync_keeps_a_watched_zone_and_logs_it_once(client, demo):
    with database.new_session() as db:
        kseur = db.scalar(select(Territoire).where(Territoire.type == "commune", Territoire.nom == "El Kseur"))
        commun = dict(territoire_id=kseur.id, type_code="C2", niveau="moyen", description="Zone d'essai des tests.",
                      communes=[], sources=[{"titre": "Essai", "url": ""}], reference=True)
        gardee = ZoneRisque(libelle="Ancienne zone surveillée (essai)", etat_surveillance="interdite", **commun)
        retiree = ZoneRisque(libelle="Ancienne zone normale (essai)", **commun)
        db.add_all([gardee, retiree])
        db.commit()
        ids = gardee.id, retiree.id
    for _ in range(2):  # deux démarrages
        with database.new_session() as db:
            synchroniser_zones(db)
    with database.new_session() as db:
        gardee, retiree = db.get(ZoneRisque, ids[0]), db.get(ZoneRisque, ids[1])
        assert (gardee.actif, gardee.motif_retrait, gardee.etat_surveillance) == (True, None, "interdite")
        assert retiree.actif is False and retiree.motif_retrait
    entrees = [e for e in _journal(RETRAIT_SUSPENDU) if e.objet_id == ids[0]]
    assert len(entrees) == 1 and entrees[0].details["etat"] == "interdite"
    # La Protection civile la remet à l'état normal : le démarrage suivant la retire.
    with database.new_session() as db:
        db.execute(update(ZoneRisque).where(ZoneRisque.id == ids[0]).values(etat_surveillance="normale"))
        db.commit()
        synchroniser_zones(db)
    with database.new_session() as db:
        assert db.get(ZoneRisque, ids[0]).actif is False


# ------------------------------------------------------------------ 9. corrections de la relecture de D29


def test_the_displayed_state_is_required_so_a_stale_screen_cannot_lift_a_ban(client, demo):
    """Le PCO d'El Kseur affiche la zone « surveillée » ; le PCO de la wilaya l'interdit entre-temps. Le clic sur
    « normale » depuis l'écran périmé est refusé (409) ; une demande sans l'état affiché aussi (422)."""
    _pco_secours_wilaya()
    zid = _zone(client, demo)["id"]
    assert _changer(client, demo, zid, "surveillee").status_code == 200
    affiche = client.get(f"{URL}/{zid}/surveillance", headers=auth(demo(PC))).json()["etat"]
    assert affiche == "surveillee"
    res = _changer(client, demo, zid, "interdite", PC_WILAYA, motif="Oued en crue : accès dangereux.")
    assert res.status_code == 200, res.text
    # Sans l'état affiché : refusé avant toute écriture, quel que soit le nouvel état.
    for etat in ("normale", "surveillee"):
        res = _changer(client, demo, zid, etat, motif="Décrue constatée sur place.", etat_actuel=None)
        assert res.status_code == 422, (etat, res.text)
    assert _changer(client, demo, zid, "normale", motif="Décrue constatée sur place.", etat_actuel="fermee").status_code == 422
    # Écran périmé : 409, l'interdiction reste.
    res = _changer(client, demo, zid, "normale", motif="Décrue constatée sur place.", etat_actuel=affiche)
    assert res.status_code == 409 and "interdite" in res.json()["detail"].lower(), res.text
    detail = client.get(f"{URL}/{zid}/surveillance", headers=auth(demo(PC))).json()
    assert detail["etat"] == "interdite"
    assert [(h["ancien_etat"], h["nouvel_etat"]) for h in detail["historique"]] == [
        ("surveillee", "interdite"), ("normale", "surveillee")]
    # Le service exige aussi un état affiché connu.
    with database.new_session() as db:
        pco = db.scalar(select(User).where(User.email == "resp.m1.elkseur@cadm.dz"))
        try:
            SurveillanceZoneService(db).changer_etat(zid, pco, "normale", "autre", "Décrue constatée sur place.", "fermee")
            raise AssertionError("état affiché inconnu accepté")
        except BusinessRuleError:
            pass
    # Une fois l'interdiction vue (écran rechargé), le PCO d'El Kseur peut la lever.
    res = _changer(client, demo, zid, "normale", motif="Décrue constatée sur place.", etat_actuel="interdite")
    assert res.status_code == 200, res.text


AGRIOUN, SOUK = "Oued Agrioun", "Souk El Tenine"


def _compte(email: str, role: str, numero: int, commune: str) -> str:
    """Compte de module d'une commune sans jeu de démonstration (mot de passe de la démo)."""
    with database.new_session() as db:
        territoire = db.scalar(select(Territoire).where(Territoire.type == "commune", Territoire.nom == commune))
        module = db.scalar(select(Module).where(Module.numero == numero))
        db.add(User(nom_complet=f"{email} (test)", email=f"{email}@cadm.dz", mot_de_passe_hash=hash_password(DEMO),
                    role_code=role, module_id=module.id, territoire_id=territoire.id, actif=True))
        db.commit()
    return email


def test_a_commune_zone_alerts_and_is_read_by_the_other_communes_it_cites(client, demo):
    """« Oued Agrioun » (Souk El Tenine) cite Melbou, Darguina et Kherrata : leurs modules sont prévenus quand elle
    change d'état, lisent son état et, la zone étant sans emprise, leurs alertes confirmées y sont comptées. Une commune
    non citée (Akbou) ne la lit pas."""
    pco_souk = _compte("resp.m1.souk", RoleCode.RESPONSABLE_MODULE, 1, SOUK)
    pco_kh = _compte("resp.m1.kherrata", RoleCode.RESPONSABLE_MODULE, 1, "Kherrata")
    pcf_kh = _compte("pcf.m1.kherrata", RoleCode.DIRECTEUR_MODULE, 1, "Kherrata")
    m2_kh = _compte("resp.m2.kherrata", RoleCode.RESPONSABLE_MODULE, 2, "Kherrata")
    m3_kh = _compte("resp.m3.kherrata", RoleCode.RESPONSABLE_MODULE, 3, "Kherrata")
    pco_melbou = _compte("resp.m1.melbou", RoleCode.RESPONSABLE_MODULE, 1, "Melbou")
    pco_akbou = _compte("resp.m1.akbou", RoleCode.RESPONSABLE_MODULE, 1, "Akbou")
    zone = _zone(client, demo, AGRIOUN, SOUK)
    zid = zone["id"]
    assert zone["rayon_m"] is None and "Kherrata" in zone["communes"]
    with database.new_session() as db:
        service = SurveillanceZoneService(db)
        assert {db.get(Territoire, i).nom for i in service.communes_de_la_zone(db.get(ZoneRisque, zid))} == {
            "Melbou", "Darguina", "Kherrata"}

    # Lecture : les communes citées oui (détail, liste des zones), pas Akbou ; la modification reste à Souk El Tenine.
    for compte in (pco_kh, pcf_kh, m2_kh, pco_melbou):
        res = client.get(f"{URL}/{zid}/surveillance", headers=auth(demo(compte)))
        assert res.status_code == 200 and res.json()["etat"] == "normale", (compte, res.text)
        assert res.json()["peut_modifier"] is False, compte
        zones = {z["id"]: z for z in client.get(URL, headers=auth(demo(compte))).json()}
        assert zones[zid]["etat_surveillance"] == "normale", compte
    assert client.get(f"{URL}/{zid}/surveillance", headers=auth(demo(pco_akbou))).status_code == 403
    zones = {z["id"]: z for z in client.get(URL, headers=auth(demo(pco_akbou))).json()}
    assert zones[zid]["etat_surveillance"] is None
    for compte in (pco_kh, pco_melbou, pco_akbou):
        assert _changer(client, demo, zid, "interdite", compte).status_code == 403, compte

    res = _changer(client, demo, zid, "interdite", pco_souk, motif="Lâchers du barrage d'Ighil Emda annoncés.")
    assert res.status_code == 200, res.text
    # Prévenus : modules 1 et 2 des communes citées ; pas le module 3, ni Akbou, ni l'auteur.
    for compte in (pco_kh, pcf_kh, pco_melbou, "directeur.m1", "directeur.m2"):
        notifs = _notifs(client, demo(compte), "ZONE_ETAT_CHANGE")
        assert len(notifs) == 1 and notifs[0]["objet_id"] == zid, compte
    # D30 : le PCO du module 2 de Kherrata (commune citée) reçoit la charge de l'interdiction à la place.
    assert _notifs(client, demo(m2_kh), "ZONE_ETAT_CHANGE") == []
    assert len(_notifs(client, demo(m2_kh), "INTERDICTION_A_FAIRE_RESPECTER")) == 1
    for compte in (m3_kh, pco_akbou, "resp.m2.souk", PC):
        assert _notifs(client, demo(compte), "ZONE_ETAT_CHANGE") == [], compte
    assert len(_notifs(client, demo(pco_souk), "ZONE_ETAT_CHANGE")) == 1
    # Liste des zones interdites : comprise pour Kherrata, pas pour Akbou.
    for compte, attendu in ((pco_kh, True), (m2_kh, True), (pco_akbou, False)):
        rows = client.get(f"{URL}/surveillance", headers=auth(demo(compte)), params={"etat": "interdite"}).json()
        assert (zid in {r["zone_id"] for r in rows}) is attendu, compte

    # Alerte confirmée à Kherrata : dans la zone (sans emprise, commune citée), le PCO de Kherrata est prévenu.
    sid = _signaler_a(client, demo, "citoyen.elkseur", "Kherrata", ("36.4917", "5.2833"))
    _confirmer(client, demo, sid, pco_kh)
    notifs = _notifs(client, demo(pco_kh), "ALERTE_DANS_ZONE")
    assert len(notifs) == 1 and notifs[0]["objet_id"] == sid and AGRIOUN in notifs[0]["message"], notifs
    entree = [e for e in _journal("ALERTE_DANS_ZONE") if e.objet_id == sid]
    assert len(entree) == 1 and zid in entree[0].details["zones"]
    # Les signalements de la zone : Kherrata voit le sien ; Souk El Tenine, qui ne le voit pas ailleurs, non.
    rows = client.get(f"{URL}/{zid}/signalements", headers=auth(demo(pco_kh))).json()
    assert [s["id"] for s in rows["items"]] == [sid], rows
    rows = client.get(f"{URL}/{zid}/signalements", headers=auth(demo(pco_souk))).json()
    assert rows["total"] == 0 and _notifs(client, demo(pco_souk), "ALERTE_DANS_ZONE") == []
    assert client.get(f"{URL}/{zid}/signalements", headers=auth(demo(pco_akbou))).status_code == 403
