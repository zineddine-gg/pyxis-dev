"""OC-10 : cas limites trouvés à la relecture (droits, bascule, données). Chaque test échouait avant sa correction."""

from datetime import date

from sqlalchemy import select

from app.core import database
from app.modules.auth.models import User
from app.modules.organismes.models import Organisme
from tests.conftest import EVAC_DECL, auth, register
from tests.oc10 import Scene, amizour, appliquer


def test_un_refus_ne_nomme_jamais_un_citoyen(client, admin_token, jour):
    s = amizour(client, admin_token)
    register(client, "citoyen.akbou@oc10.dz", commune_id=s.territoire("Akbou"))
    citoyen = client.get("/api/utilisateurs", headers=auth(admin_token), params={"q": "citoyen.akbou"}).json()[0]
    # Décret 19-59, art. 43 : le président de l'APC désigne les directeurs ; le secrétaire général ne désigne plus.
    assert s.designer("sg", "karim", "directeur_module", module=1).status_code == 403
    s.designer_ok("apc", "karim", "directeur_module", module=1)
    res = client.post("/api/designations", headers=s.h("karim"),
                      json={"periode": "en_cours", "role_code": "agent_module", "compte_id": citoyen["id"]})
    assert res.status_code == 404 and res.json()["detail"] == "Compte introuvable."
    assert "citoyen" not in res.text.lower()


def test_un_directeur_non_reconduit_n_exporte_pas_le_plan_du_prochain_semestre(client, admin_token, jour):
    s = amizour(client, admin_token)
    s.designer_ok("apc", "karim", "directeur_module", module=1)
    s.designer_ok("apc", "nadia", "directeur_module", "prochaine", module=3)
    s.designer_ok("nadia", "omar", "responsable_module", "prochaine")
    plan = client.post("/api/plans-orsec", headers=s.h("sg"), json={"periode": "prochaine"})
    assert plan.status_code == 201, plan.text
    plan_id = plan.json()["id"]
    for route in ("export.json", "export.pdf", "controles"):
        assert client.get(f"/api/plans-orsec/{plan_id}/{route}", headers=s.h("karim")).status_code == 404, route
        # Le secrétaire général, lui, exporte et contrôle le plan qu'il prépare.
        assert client.get(f"/api/plans-orsec/{plan_id}/{route}", headers=s.h("sg")).status_code == 200, route


def test_retirer_hors_de_son_territoire_est_introuvable(client, admin_token, jour):
    s = amizour(client, admin_token)
    s.creer("sgak", "SG d'Akbou", "secretaire_general", "Akbou")
    s.creer("apcak", "P/APC d'Akbou", "president_apc", "Akbou")
    s.creer("hakim", "Hakim Taleb", territoire="Akbou")
    assert s.designer("sgak", "hakim", "directeur_module", module=7).status_code == 403
    d = s.designer_ok("apcak", "hakim", "directeur_module", module=7)
    res = client.post(f"/api/designations/{d['id']}/retirer", headers=s.h("apc"), json={"motif": "essai"})
    assert res.status_code == 404 and res.json()["detail"] == "Désignation introuvable."
    assert "Akbou" not in res.text
    # Le secrétaire général ne retire plus de directeur, même dans sa propre commune.
    res = client.post(f"/api/designations/{d['id']}/retirer", headers=s.h("sgak"), json={"motif": "essai"})
    assert res.status_code == 403


def test_l_organisme_d_un_compte_designe_reste_celui_de_son_module(client, admin_token, jour):
    s = amizour(client, admin_token)
    s.designer_ok("apc", "karim", "directeur_module", "prochaine", module=3)
    with database.new_session() as db:
        autre = db.scalar(select(Organisme).where(Organisme.module_id.is_not(None),
                                                  Organisme.module_id != s.module(3)).limit(1))
        autre_id = autre.id
    res = client.patch(f"/api/utilisateurs/{s.id('karim')}", headers=auth(admin_token), json={"organisme_id": autre_id})
    assert res.status_code == 403 and "ne fait pas partie de ce module" in res.json()["detail"]
    jour(date(2027, 1, 1))
    appliquer()
    with database.new_session() as db:
        karim = db.get(User, s.id("karim"))
        assert karim.role_code == "directeur_module" and karim.organisme_id != autre_id


def test_un_agent_de_wilaya_d_une_commune_en_crise_garde_son_role(client, admin_token, jour):
    """Agent de l'équipe de la wilaya, compte à El Kseur, déjà prévu agent d'El Kseur pour S1 2027 ; plan déclenché sur
    El Kseur à l'échéance : il garde son rôle jusqu'à la levée (avant : il passait sans rôle en pleine crise)."""
    s = Scene(client, admin_token)
    s.creer("sgw", "SG de la wilaya", "secretaire_general", "Béjaïa", "wilaya")
    s.creer("wali", "Wali de Béjaïa", "wali", "Béjaïa", "wilaya")
    s.creer("dirw", "Karim Haddad", territoire="Béjaïa", type_="wilaya")
    s.creer("sgk", "SG d'El Kseur", "secretaire_general", "El Kseur")
    s.creer("apck", "P/APC d'El Kseur", "president_apc", "El Kseur")
    s.creer("dirk", "Nadia Ouali", territoire="El Kseur")
    s.creer("x", "Samir Saidi", territoire="El Kseur", profil="agent")
    assert s.designer("sgw", "dirw", "directeur_module", module=1).status_code == 403
    s.designer_ok("wali", "dirw", "directeur_module", module=1)
    s.designer_ok("dirw", "x", "agent_module")
    # Samir, rattaché au module 1 par la wilaya, ne peut être désigné que dans le module 1 (ici celui d'El Kseur).
    s.designer_ok("apck", "dirk", "directeur_module", "prochaine", module=1)
    s.creer("dirk2", "Lila Mansouri", territoire="El Kseur")
    s.designer_ok("apck", "dirk2", "directeur_module", "prochaine", module=2)
    refus = s.designer("dirk2", "x", "agent_module", "prochaine")
    assert refus.status_code == 422 and refus.json()["detail"] == (
        "Samir Saidi est rattaché(e) au module 1 : il ne peut être désigné(e) que dans ce module."), refus.text
    s.designer_ok("dirk", "x", "agent_module", "prochaine")
    assert client.post("/api/plans", headers=s.h("apck"), json={"evacuation": EVAC_DECL, "type_code": "C2", "motif": "Crue."}).status_code == 201
    jour(date(2027, 1, 1))
    rapport = appliquer()
    assert s.moi("x")["role_code"] == "agent_module"
    assert any("Samir Saidi" in m for m in rapport["agents_maintenus"])
