"""OC-12 C4 (D30, BF44, RG-O45) : zones interdites sur la carte, avertissement du citoyen et module 2 chargé de faire
respecter l'interdiction (choix de l'application : aucun texte ne prévoit d'interdiction d'accès).

- carte publique : route sans compte, en lecture seule, sans donnée personnelle (ni auteur, ni précision dictée) ;
  la position du citoyen n'est jamais envoyée (le calcul se fait dans son navigateur) ;
- module 2 : une charge « Faire respecter l'interdiction d'accès » par territoire concerné, notifiée à ses PCO, prise
  en charge avec des mesures prédéfinies, relancée si personne ne la prend, levée quand la zone n'est plus interdite."""

import importlib.util
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select, update

from app.core import database
from app.core.access.permissions import RoleCode
from app.core.database import Base
from app.core.security import hash_password
from app.modules.auth.models import User
from app.modules.journal.models import Journal
from app.modules.organismes.models import Module
from app.modules.risques.interdiction import InterdictionService
from app.modules.risques.models import ChargeInterdiction, MissionZone
from app.modules.territoires.models import Territoire
from app.seed import WILAYA
from tests.conftest import DEMO, auth, territoire_id

URL = "/api/zones-risque"
PUBLIC = "/api/public/zones-interdites"
PC, PCF_PC, M2, PCF_M2 = "resp.m1.elkseur", "pcf.elkseur", "resp.m2.elkseur", "pcf.m2.elkseur"
BERCHICHE = "Cité des Martyrs (Berchiche)"
AGRIOUN, SOUK = "Oued Agrioun", "Souk El Tenine"
PRECISION = "Berges effondrées près du pont de M. Khaled Amrani."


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


def _etat(client, demo, zid, etat, compte=PC, motif_code="autre", precision=PRECISION):
    actuel = client.get(f"{URL}/{zid}/surveillance", headers=auth(demo("wali"))).json()["etat"]
    data = {"etat": etat, "motif_code": motif_code, "precision": precision, "etat_actuel": actuel}
    if "interdite" in (etat, actuel):
        compte = _m2_de(compte)
        if etat == "interdite":
            data["mesures"] = MESURES
    return client.post(f"{URL}/{zid}/surveillance", headers=auth(demo(compte)), json=data)


def _demander(client, demo, zid, compte=PC, motif_code="autre", precision=PRECISION):
    """La Protection civile demande l'interdiction (retour du test du 06/12) : zone mise sous surveillance d'abord."""
    actuel = client.get(f"{URL}/{zid}/surveillance", headers=auth(demo("wali"))).json()["etat"]
    if actuel == "normale":
        assert _etat(client, demo, zid, "surveillee", compte).status_code == 200
    return client.post(f"{URL}/{zid}/demande-interdiction", headers=auth(demo(compte)), json={
        "motif_code": motif_code, "precision": precision, "etat_actuel": "surveillee",
    })


def _notifs(client, token, evenement) -> list[dict]:
    rows = client.get("/api/notifications", headers=auth(token)).json()
    return [n for n in rows if n["evenement"] == evenement]


def _journal(action: str) -> list[Journal]:
    with database.new_session() as db:
        return list(db.scalars(select(Journal).where(Journal.action == action).order_by(Journal.id)))


def _charges(client, demo, compte=M2, ouvertes=True) -> list[dict]:
    res = client.get(f"{URL}/interdictions", headers=auth(demo(compte)), params={"ouvertes": ouvertes})
    assert res.status_code == 200, (compte, res.text)
    return res.json()


def _prendre(client, demo, cid, compte=M2, mesures=("barrages_acces", "patrouilles"), precision="Deux barrages."):
    return client.post(f"{URL}/interdictions/{cid}/prise", headers=auth(demo(compte)),
                       json={"mesures": list(mesures), "precision": precision})


def _compte(email: str, role: str, numero: int, nom: str, type_: str = "commune") -> str:
    """Compte de module d'un territoire sans jeu de démonstration (mot de passe de la démo)."""
    with database.new_session() as db:
        territoire = db.scalar(select(Territoire).where(Territoire.type == type_, Territoire.nom == nom))
        module = db.scalar(select(Module).where(Module.numero == numero))
        db.add(User(nom_complet=f"{email} (test)", email=f"{email}@cadm.dz", mot_de_passe_hash=hash_password(DEMO),
                    role_code=role, module_id=module.id, territoire_id=territoire.id, actif=True))
        db.commit()
    return email


def _vieillir(cid: int, minutes: int) -> None:
    with database.new_session() as db:
        db.execute(update(ChargeInterdiction).where(ChargeInterdiction.id == cid)
                   .values(cree_le=datetime.now(UTC) - timedelta(minutes=minutes)))
        db.commit()


def _rappeler() -> list[str]:
    with database.new_session() as db:
        return InterdictionService(db).rappeler()


# ------------------------------------------------------------------ 1. carte publique


def test_the_public_map_lists_forbidden_zones_only_without_any_personal_data(client, demo):
    zid = _zone(client, demo)["id"]
    # Sans compte, en lecture seule ; rien au départ.
    assert client.get(PUBLIC).status_code == 200 and client.get(PUBLIC).json() == []
    assert client.post(PUBLIC, json={}).status_code == 405
    # Une zone seulement surveillée n'est pas publique.
    assert _etat(client, demo, zid, "surveillee").status_code == 200
    assert client.get(PUBLIC).json() == []
    assert _etat(client, demo, zid, "interdite", motif_code="danger_immediat").status_code == 200
    rows = client.get(PUBLIC).json()
    assert len(rows) == 1
    zone = rows[0]
    assert (zone["id"], zone["libelle"], zone["territoire"], zone["motif_code"]) == (zid, BERCHICHE, "El Kseur",
                                                                                     "danger_immediat")
    assert zone["rayon_m"] == 500 and zone["latitude"] and zone["longitude"] and zone["depuis"]
    assert zone["communes"] == []
    # Rien de personnel : ni l'auteur, ni la précision dictée (qui cite ici quelqu'un), ni le texte du motif.
    texte = json.dumps(rows, ensure_ascii=False)
    for interdit in ("Khaled", "Amrani", "Berges effondrées", "resp.m1", "auteur", "modifie_par", "precision", "motif\""):
        assert interdit not in texte, interdit
    assert set(zone) == {"id", "libelle", "type_code", "territoire", "territoire_type", "latitude", "longitude",
                         "rayon_m", "territoire_latitude", "territoire_longitude", "communes", "motif_code", "depuis"}
    # Levée : la zone disparaît de la carte publique.
    assert _etat(client, demo, zid, "normale", motif_code="danger_ecarte", precision="").status_code == 200
    assert client.get(PUBLIC).json() == []


def test_a_forbidden_zone_without_area_gives_the_communes_it_covers(client, demo):
    pco_souk = _compte("resp.m1.souk", RoleCode.RESPONSABLE_MODULE, 1, SOUK)
    zone = _zone(client, demo, AGRIOUN, SOUK)
    assert zone["rayon_m"] is None
    assert _etat(client, demo, zone["id"], "interdite", pco_souk).status_code == 200
    (row,) = client.get(PUBLIC).json()
    assert row["latitude"] is None and row["rayon_m"] is None
    assert {c["nom"] for c in row["communes"]} == {SOUK, "Melbou", "Darguina", "Kherrata"}
    assert all(c["latitude"] is not None and c["longitude"] is not None for c in row["communes"])


# ------------------------------------------------------------------ 2. module 2 chargé de l'interdiction


def test_forbidding_a_zone_charges_the_module_2_of_its_commune_with_enforcing_it(client, demo):
    zid = _zone(client, demo)["id"]
    assert _demander(client, demo, zid).status_code == 200
    (notif,) = _notifs(client, demo(M2), "INTERDICTION_A_FAIRE_RESPECTER")
    assert notif["objet_type"] == "charge_interdiction" and BERCHICHE in notif["message"]
    assert "demande l'interdiction" in notif["message"] and "Fermez l'accès" in notif["message"]
    # La zone reste surveillée tant que le module 2 n'a pas fermé l'accès ; rien sur la carte publique.
    assert client.get(f"{URL}/{zid}/surveillance", headers=auth(demo(PC))).json()["etat"] == "surveillee"
    assert client.get(PUBLIC).json() == []
    # Le PCF du module 2 et les autres modules ne reçoivent pas la charge (le PCF est prévenu du changement d'état).
    for compte in (PCF_M2, PC, PCF_PC, "resp.m3.elkseur", "resp.m2.bejaia"):
        assert _notifs(client, demo(compte), "INTERDICTION_A_FAIRE_RESPECTER") == [], compte
    (charge,) = _charges(client, demo)
    assert charge["id"] == notif["objet_id"]
    assert (charge["etat"], charge["zone_id"], charge["territoire"], charge["libelle_charge"]) == (
        "a_prendre", zid, "El Kseur", "Faire respecter l'interdiction d'accès")
    assert charge["peut_prendre"] is True and charge["rayon_m"] == 500 and charge["motif_code"] == "autre"
    # Lecture : modules 1 et 2 du territoire ; seul le PCO du module 2 la prend.
    for compte in (PCF_M2, PC, PCF_PC):
        (vue,) = _charges(client, demo, compte)
        assert vue["peut_prendre"] is False, compte
    for compte in ("resp.m3.elkseur", "agent.m2.elkseur", "citoyen.elkseur", "apc.elkseur", "wali", "sg.elkseur"):
        assert client.get(f"{URL}/interdictions", headers=auth(demo(compte))).status_code == 403, compte
        assert client.get(f"{URL}/interdictions/{charge['id']}", headers=auth(demo(compte))).status_code == 403, compte
    # Une autre commune ne la voit pas.
    assert _charges(client, demo, "resp.m2.bejaia") == []
    assert client.get(f"{URL}/interdictions/{charge['id']}", headers=auth(demo("resp.m2.bejaia"))).status_code == 403
    assert client.get(f"{URL}/interdictions/999999", headers=auth(demo(M2))).status_code == 404
    assert client.get(f"{URL}/interdictions").status_code == 401
    assert [e.objet_id for e in _journal("INTERDICTION_DEMANDEE")] == [zid]
    # Une seconde demande est refusée.
    assert _demander(client, demo, zid).status_code == 409


def test_the_module_2_pco_takes_charge_with_predefined_measures(client, demo):
    zid = _zone(client, demo)["id"]
    assert _demander(client, demo, zid).status_code == 200
    (charge,) = _charges(client, demo)
    cid = charge["id"]
    # Droits : ni le PCF, ni la Protection civile, ni le module 2 d'une autre commune, ni un agent.
    for compte in (PCF_M2, PC, "resp.m2.bejaia", "agent.m2.elkseur", "resp.m3.elkseur"):
        assert _prendre(client, demo, cid, compte).status_code == 403, compte
    # Validation : au moins une mesure, mesures de la liste, précision de 1 000 caractères au plus.
    assert _prendre(client, demo, cid, mesures=()).status_code == 422
    assert _prendre(client, demo, cid, mesures=("mur_de_beton",)).status_code == 422
    assert _prendre(client, demo, cid, precision="x" * 1001).status_code == 422
    res = _prendre(client, demo, cid)
    assert res.status_code == 200, res.text
    body = res.json()
    assert (body["etat"], body["mesures"], body["precision"]) == ("prise", ["barrages_acces", "patrouilles"], "Deux barrages.")
    assert body["prise_par"] and body["prise_le"]
    # La Protection civile qui a interdit la zone et le PCF du module 2 sont prévenus.
    for compte in (PC, PCF_M2):
        (n,) = _notifs(client, demo(compte), "INTERDICTION_PRISE_EN_CHARGE")
        assert "Accès fermé" in n["message"] and "Barrages aux accès de la zone" in n["message"], compte
    # Le module 2 a fermé l'accès : la zone devient interdite à ce moment, publique.
    assert client.get(f"{URL}/{zid}/surveillance", headers=auth(demo(PC))).json()["etat"] == "interdite"
    assert [z["id"] for z in client.get(PUBLIC).json()] == [zid]
    assert _notifs(client, demo(M2), "INTERDICTION_PRISE_EN_CHARGE") == []
    # Mise à jour des mesures : la Protection civile seule est prévenue de nouveau.
    res = _prendre(client, demo, cid, mesures=("signalisation",), precision="")
    assert res.status_code == 200 and res.json()["mesures"] == ["signalisation"] and res.json()["precision"] is None
    assert len(_notifs(client, demo(PC), "INTERDICTION_PRISE_EN_CHARGE")) == 2
    assert len(_notifs(client, demo(PCF_M2), "INTERDICTION_PRISE_EN_CHARGE")) == 1
    assert [e.objet_id for e in _journal("INTERDICTION_PRISE")] == [cid]
    assert [e.objet_id for e in _journal("INTERDICTION_MESURES")] == [cid]


def test_lifting_the_ban_closes_the_charge_cancels_the_agents_and_warns_module_2(client, demo):
    zid = _zone(client, demo)["id"]
    assert _demander(client, demo, zid).status_code == 200
    (charge,) = _charges(client, demo)
    assert _prendre(client, demo, charge["id"]).status_code == 200
    # Le PCO du module 2 envoie un agent faire respecter l'interdiction (missions de D29).
    agent = client.get("/api/auth/me", headers=auth(demo("agent.m2.elkseur"))).json()["id"]
    res = client.post(f"{URL}/{zid}/missions", headers=auth(demo(M2)),
                      json={"code": "interdire_acces", "agents": [agent], "consigne": "Barrage au pont."})
    assert res.status_code == 201, res.text
    assert _charges(client, demo)[0]["missions_ouvertes"] == 1
    # La zone redevient seulement surveillée : la charge est levée, le module 2 prévenu, la mission annulée.
    assert _etat(client, demo, zid, "surveillee", motif_code="danger_reduit", precision="").status_code == 200
    assert _charges(client, demo) == []
    (levee,) = _charges(client, demo, ouvertes=False)
    assert (levee["etat"], levee["levee_etat"], levee["peut_prendre"]) == ("levee", "surveillee", False)
    assert levee["levee_le"] and levee["motif"] is None
    # Le module 2 a levé ; la Protection civile qui avait demandé est prévenue.
    (n,) = _notifs(client, demo(PC), "INTERDICTION_LEVEE")
    assert n["objet_id"] == charge["id"] and "surveillée" in n["message"]
    assert _notifs(client, demo(M2), "ZONE_ETAT_CHANGE") == []
    with database.new_session() as db:
        assert db.scalar(select(MissionZone.etat).where(MissionZone.zone_id == zid)) == "annulee"
    # Une charge levée ne se reprend plus.
    assert _prendre(client, demo, charge["id"]).status_code == 409
    assert [e.objet_id for e in _journal("INTERDICTION_LEVEE")] == [zid]
    # Interdite de nouveau : une nouvelle charge.
    assert _demander(client, demo, zid).status_code == 200
    (nouvelle,) = _charges(client, demo)
    assert nouvelle["id"] != charge["id"] and nouvelle["etat"] == "a_prendre"
    assert len(_charges(client, demo, ouvertes=False)) == 2


def test_a_zone_citing_several_communes_charges_each_module_2(client, demo):
    pco_souk = _compte("resp.m1.souk", RoleCode.RESPONSABLE_MODULE, 1, SOUK)
    m2_souk = _compte("resp.m2.souk", RoleCode.RESPONSABLE_MODULE, 2, SOUK)
    m2_kh = _compte("resp.m2.kherrata", RoleCode.RESPONSABLE_MODULE, 2, "Kherrata")
    m2_akbou = _compte("resp.m2.akbou", RoleCode.RESPONSABLE_MODULE, 2, "Akbou")
    m2_wilaya = _compte("resp.m2.wilaya", RoleCode.RESPONSABLE_MODULE, 2, WILAYA[1], "wilaya")
    zid = _zone(client, demo, AGRIOUN, SOUK)["id"]
    assert _demander(client, demo, zid, pco_souk).status_code == 200
    for compte in (m2_souk, m2_kh):
        (n,) = _notifs(client, demo(compte), "INTERDICTION_A_FAIRE_RESPECTER")
        assert AGRIOUN in n["message"], compte
    assert _notifs(client, demo(m2_akbou), "INTERDICTION_A_FAIRE_RESPECTER") == []
    # Une charge par commune ; chacune ne voit que la sienne, la wilaya voit tout.
    with database.new_session() as db:
        charges = {c.territoire.nom: c.id for c in db.scalars(select(ChargeInterdiction))}
    assert set(charges) == {SOUK, "Melbou", "Darguina", "Kherrata"}
    assert [c["territoire"] for c in _charges(client, demo, m2_kh)] == ["Kherrata"]
    assert _charges(client, demo, m2_akbou) == []
    assert {c["territoire"] for c in _charges(client, demo, m2_wilaya)} == set(charges)
    # Kherrata prend la sienne, pas celle de Souk El Tenine ; la wilaya peut prendre celle d'une commune sans PCO.
    assert _prendre(client, demo, charges[SOUK], m2_kh).status_code == 403
    assert _prendre(client, demo, charges["Kherrata"], m2_kh).status_code == 200
    assert _prendre(client, demo, charges["Melbou"], m2_wilaya).status_code == 200
    assert _prendre(client, demo, charges["Melbou"], m2_akbou).status_code == 403


# ------------------------------------------------------------------ 3. relance d'une charge non prise


def test_an_untaken_charge_is_reminded_then_reported_once(client, demo):
    zid = _zone(client, demo)["id"]
    assert _demander(client, demo, zid).status_code == 200
    (charge,) = _charges(client, demo)
    cid = charge["id"]
    # Avant le délai (10 min par défaut) : rien.
    assert _rappeler() == []
    _vieillir(cid, 11)
    assert _rappeler() == [f"relance:{cid}"]
    assert len(_notifs(client, demo(M2), "RELANCE_INTERDICTION")) == 1
    assert _rappeler() == []
    # Au double du délai : PCF du module 2 et Protection civile qui a interdit la zone, une fois.
    _vieillir(cid, 21)
    assert _rappeler() == [f"retard:{cid}"]
    for compte in (PCF_M2, PC):
        (n,) = _notifs(client, demo(compte), "INTERDICTION_SANS_REPONSE")
        assert BERCHICHE in n["message"], compte
    assert _notifs(client, demo(M2), "INTERDICTION_SANS_REPONSE") == []
    assert _rappeler() == []
    assert len(_notifs(client, demo(M2), "RELANCE_INTERDICTION")) == 1
    assert [e.objet_id for e in _journal("INTERDICTION_RELANCE")] == [cid]
    assert [e.objet_id for e in _journal("INTERDICTION_SANS_REPONSE")] == [cid]


def test_a_taken_charge_is_not_reminded_and_the_delay_is_a_setting(client, demo, admin_token):
    zid = _zone(client, demo)["id"]
    # Délai réglé à 30 min par l'administrateur (2 à 240).
    for valeur in (1, 241):
        res = client.patch("/api/admin/parametres", headers=auth(admin_token), json={"relance_interdiction_minutes": valeur})
        assert res.status_code == 422, valeur
    res = client.patch("/api/admin/parametres", headers=auth(admin_token), json={"relance_interdiction_minutes": 30})
    assert res.status_code == 200 and res.json()["relance_interdiction_minutes"] == 30
    assert _demander(client, demo, zid).status_code == 200
    (charge,) = _charges(client, demo)
    _vieillir(charge["id"], 20)
    assert _rappeler() == []
    _vieillir(charge["id"], 31)
    assert _prendre(client, demo, charge["id"]).status_code == 200
    assert _rappeler() == []
    assert _notifs(client, demo(M2), "RELANCE_INTERDICTION") == []


# ------------------------------------------------------------------ 3 bis. corrections de la vérification


def test_a_wilaya_zone_without_area_gives_one_charge_to_the_wilaya_module_2(client, demo):
    """Zone de wilaya sans tracé : une seule charge (module 2 de la wilaya), pas une par commune de la wilaya ; donc
    une seule relance et un seul retard (choix de l'application)."""
    pc_wilaya = _compte("resp.m1.wilaya", RoleCode.RESPONSABLE_MODULE, 1, WILAYA[1], "wilaya")
    m2_wilaya = _compte("resp.m2.wilaya", RoleCode.RESPONSABLE_MODULE, 2, WILAYA[1], "wilaya")
    sg = demo("sg.wilaya")
    res = client.post(URL, headers=auth(sg), json={
        "territoire_id": territoire_id(client, sg, WILAYA[1], "wilaya"), "type_code": "C2", "niveau": "eleve",
        "libelle": "Crue de toute la wilaya (essai)", "description": "Zone d'essai sans tracé : toute la wilaya.",
        "latitude": None, "longitude": None, "rayon_m": None, "communes": [],
        "sources": [{"titre": "Zone d'essai des tests", "url": ""}],
    })
    assert res.status_code == 201, res.text
    zid = res.json()["id"]
    assert _demander(client, demo, zid, pc_wilaya).status_code == 200
    with database.new_session() as db:
        charges = list(db.scalars(select(ChargeInterdiction).where(ChargeInterdiction.zone_id == zid)))
        assert [c.territoire.type for c in charges] == ["wilaya"]
        cid = charges[0].id
    assert len(_notifs(client, demo(m2_wilaya), "INTERDICTION_A_FAIRE_RESPECTER")) == 1
    assert _notifs(client, demo(M2), "INTERDICTION_A_FAIRE_RESPECTER") == []
    _vieillir(cid, 21)
    assert sorted(_rappeler()) == [f"relance:{cid}", f"retard:{cid}"]
    assert len(_notifs(client, demo(pc_wilaya), "INTERDICTION_SANS_REPONSE")) == 1
    # Le module 2 de la wilaya ferme l'accès : la carte publique garde les communes couvertes.
    assert _prendre(client, demo, cid, m2_wilaya).status_code == 200
    (row,) = [z for z in client.get(PUBLIC).json() if z["id"] == zid]
    assert len(row["communes"]) > 10


def test_the_civil_protection_pco_who_forbade_the_zone_reads_the_charge_of_a_cited_commune(client, demo):
    """Le PCO de la Protection civile qui a interdit la zone est prévenu de la prise en charge par la commune voisine
    citée : il ouvre cette charge (200) et la voit dans sa liste ; il ne la prend pas."""
    pco_souk = _compte("resp.m1.souk", RoleCode.RESPONSABLE_MODULE, 1, SOUK)
    m2_kh = _compte("resp.m2.kherrata", RoleCode.RESPONSABLE_MODULE, 2, "Kherrata")
    zid = _zone(client, demo, AGRIOUN, SOUK)["id"]
    assert _demander(client, demo, zid, pco_souk).status_code == 200
    with database.new_session() as db:
        charges = {c.territoire.nom: c.id for c in db.scalars(select(ChargeInterdiction))}
    assert _prendre(client, demo, charges["Kherrata"], m2_kh).status_code == 200
    (n,) = _notifs(client, demo(pco_souk), "INTERDICTION_PRISE_EN_CHARGE")
    assert n["objet_id"] == charges["Kherrata"]
    res = client.get(f"{URL}/interdictions/{charges['Kherrata']}", headers=auth(demo(pco_souk)))
    assert res.status_code == 200, res.text
    assert res.json()["peut_prendre"] is False
    assert charges["Kherrata"] in {c["id"] for c in _charges(client, demo, pco_souk)}
    assert _prendre(client, demo, charges["Melbou"], pco_souk).status_code == 403
    # Un autre PCO de la Protection civile, d'une commune qui n'est pas citée, ne la lit toujours pas.
    autre = _compte("resp.m1.akbou", RoleCode.RESPONSABLE_MODULE, 1, "Akbou")
    assert client.get(f"{URL}/interdictions/{charges['Kherrata']}", headers=auth(demo(autre))).status_code == 403


# ------------------------------------------------------------------ 4. remise à zéro de la démonstration


def test_the_demo_reset_empties_the_charges():
    chemin = Path(__file__).resolve().parents[1] / "scripts" / "vider_activite.py"
    spec = importlib.util.spec_from_file_location("vider_activite", chemin)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    assert "charges_interdiction" in script.ACTIVITE
    # Vidée avant les changements d'état qu'elle référence ; elle ne référence sinon que des tables gardées.
    assert script.ACTIVITE.index("charges_interdiction") < script.ACTIVITE.index("changements_etat_zone")
    cibles = {fk.column.table.name for fk in Base.metadata.tables["charges_interdiction"].foreign_keys}
    assert cibles == {"zones_risque", "territoires", "modules", "utilisateurs", "changements_etat_zone"}
