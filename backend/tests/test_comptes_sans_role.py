"""Sprint 6 (D9, EQ02-345) : l'administrateur crée le compte de chaque personne sans rôle, avec ses numéros.

- Profil « responsable » (futur directeur ou suppléant, PCO) : un fixe (9 chiffres, indicatif 034 de Béjaïa) et deux
  mobiles (10 chiffres, 05, 06 ou 07) ; profil « agent » : deux mobiles, pas de fixe. Formats vérifiés par le serveur.
- Le compte sans rôle se connecte et lit son profil, rien d'autre (aucune permission, pas même les zones à risque).
- L'administrateur ne crée ces comptes que dans sa wilaya ; l'inscription des citoyens ne change pas.
"""

from sqlalchemy import inspect, select, text

from app.core.access.permissions import RoleCode
from app.modules.auth.models import Role, User
from app.modules.journal.models import Journal
from tests.conftest import ACCORD, EVAC_DECL, auth, commune_inscription, login, register, territoire_id

URL = "/api/utilisateurs"
MOT_DE_PASSE = "Motdepasse1"


def _corps(email="sans.role@test.dz", **extra) -> dict:
    corps = {"nom_complet": "Karim Haddad", "email": email, "mot_de_passe": MOT_DE_PASSE, "role_code": "sans_role",
             "profil": "responsable", "telephone_fixe": "034 12 34 56", "telephone": "0770 12 34 56",
             "telephone2": "0771 12 34 56"}
    corps.update(extra)
    return corps


def _creer(client, admin_token, commune="El Kseur", **extra):
    corps = _corps(**extra)
    if "territoire_id" not in corps:
        corps["territoire_id"] = territoire_id(client, admin_token, commune)
    return client.post(URL, headers=auth(admin_token), json=corps)


def test_wrong_numbers_are_refused_with_a_clear_message(client, admin_token):
    refus = [
        # (champs modifiés, mots attendus dans le message)
        ({"telephone_fixe": "045 12 34 56"}, ["Numéro fixe", "034"]),
        ({"telephone_fixe": "034 12 34 5"}, ["Numéro fixe", "9 chiffres", "8 donnés"]),
        ({"telephone_fixe": "034 12 34 567"}, ["Numéro fixe", "9 chiffres"]),
        ({"telephone_fixe": "034/12/34/56"}, ["Numéro fixe", "seuls les chiffres"]),
        ({"telephone": "0812 34 56 78"}, ["Mobile 1", "05, 06 ou 07"]),
        ({"telephone2": "0412 34 56 78"}, ["Mobile 2", "05, 06 ou 07"]),
        ({"telephone": "0770 12 34 5"}, ["Mobile 1", "10 chiffres", "9 donnés"]),
        ({"telephone2": "07a1 12 34 56"}, ["Mobile 2", "seuls les chiffres"]),
        ({"telephone2": "0770.12.34.56"}, ["deux numéros mobiles doivent être différents"]),
        ({"telephone_fixe": None}, ["Numéro fixe manquant", "responsable"]),
        ({"telephone_fixe": "   "}, ["Numéro fixe manquant"]),
        ({"telephone": None}, ["Mobile 1 manquant"]),
        ({"telephone2": ""}, ["Mobile 2 manquant"]),
        ({"profil": "agent"}, ["agent n'a pas de numéro fixe"]),
        ({"profil": None}, ["profil"]),
        ({"profil": "directeur"}, ["profil"]),
    ]
    for rang, (champs, attendus) in enumerate(refus):
        res = _creer(client, admin_token, email=f"refus{rang}@test.dz", **champs)
        assert res.status_code == 422, (champs, res.text)
        detail = res.json()["detail"]
        assert all(mot in detail for mot in attendus), (champs, detail)
    # Pas de module pour un compte sans rôle : il le reçoit à sa désignation.
    modules = client.get("/api/referentiel", headers=auth(admin_token)).json()["modules"]
    res = _creer(client, admin_token, email="module@test.dz", module_id=modules[0]["id"])
    assert res.status_code == 422 and "pas de module" in res.json()["detail"]
    # Aucun compte n'a été créé.
    assert client.get(URL, headers=auth(admin_token), params={"role": "sans_role"}).json() == []


def test_accounts_are_created_with_normalised_numbers_and_logged(client, admin_token, db):
    res = _creer(client, admin_token, telephone_fixe="034.12.34.56", telephone="0770 12-34-56", telephone2="06 61 00 00 01")
    assert res.status_code == 201, res.text
    compte = res.json()
    assert compte["role_code"] == "sans_role" and compte["role_libelle"] == "Compte sans rôle"
    assert compte["role_groupe"] == "En attente de désignation"
    assert compte["profil"] == "responsable" and compte["permissions"] == []
    assert (compte["telephone_fixe"], compte["telephone"], compte["telephone2"]) == ("034123456", "0770123456", "0661000001")
    assert compte["module_id"] is None and compte["territoire_nom"] == "El Kseur"

    # Agent : deux mobiles, pas de fixe ; rattaché ici à la wilaya.
    wilaya = territoire_id(client, admin_token, "Béjaïa", "wilaya")
    agent = _creer(client, admin_token, email="agent.sans.role@test.dz", profil="agent", telephone_fixe=None,
                   telephone="0550 00 00 01", telephone2="0550 00 00 02", territoire_id=wilaya)
    assert agent.status_code == 201, agent.text
    assert agent.json()["telephone_fixe"] is None and agent.json()["territoire_niveau"] == "wilaya"

    # Le journal garde la création (rôle, e-mail, profil), sans les numéros.
    entree = db.scalar(select(Journal).where(Journal.action == "COMPTE_CREE", Journal.objet_id == compte["id"]))
    assert entree is not None and entree.details["role"] == "sans_role" and entree.details["profil"] == "responsable"
    assert "0770123456" not in str(entree.details)

    # Un mobile déjà donné à un autre compte actif est refusé, avec le nom du compte (même wilaya).
    doublon = _creer(client, admin_token, email="doublon@test.dz", telephone="0770123456", telephone2="0772 00 00 00")
    assert doublon.status_code == 409 and "Mobile 1" in doublon.json()["detail"] and "Karim Haddad" in doublon.json()["detail"]
    # Le même e-mail aussi.
    assert _creer(client, admin_token, telephone="0773 00 00 01", telephone2="0773 00 00 02").status_code == 409
    # L'inscription citoyenne de la même personne (même mobile) ne bloque pas son compte de travail.
    register(client, "habitant@test.dz", telephone="0774 12 34 56")
    res = _creer(client, admin_token, email="habitant.agent@test.dz", profil="agent", telephone_fixe=None,
                 telephone="0774 12 34 56", telephone2="0775 12 34 56")
    assert res.status_code == 201, res.text


def test_the_admin_can_fix_the_numbers_of_an_account_without_role(client, admin_token):
    compte = _creer(client, admin_token).json()
    lien = f"{URL}/{compte['id']}"
    # Mêmes contrôles à la modification.
    assert client.patch(lien, headers=auth(admin_token), json={"telephone_fixe": "044 12 34 56"}).status_code == 422
    # Sans rôle envoyé, la règle du compte sans rôle s'applique aussi (pas de « / » entre les chiffres).
    res = client.patch(lien, headers=auth(admin_token), json={"telephone": "0555/12/34/56"})
    assert res.status_code == 422 and "Mobile 1" in res.json()["detail"] and "seuls les chiffres" in res.json()["detail"]
    res = client.patch(lien, headers=auth(admin_token), json={"profil": "agent"})
    assert res.status_code == 422 and "agent n'a pas de numéro fixe" in res.json()["detail"]
    res = client.patch(lien, headers=auth(admin_token), json={"profil": "agent", "telephone_fixe": ""})
    assert res.status_code == 200, res.text
    assert res.json()["profil"] == "agent" and res.json()["telephone_fixe"] is None
    res = client.patch(lien, headers=auth(admin_token), json={"telephone2": "0699-11-22-33", "nom_complet": "Karim Haddad"})
    assert res.status_code == 200 and res.json()["telephone2"] == "0699112233"
    # Désactiver un compte sans rôle ne revérifie pas ses numéros déjà enregistrés comme des doublons.
    assert client.patch(lien, headers=auth(admin_token), json={"actif": False}).json()["actif"] is False
    # Le profil et le fixe ne se donnent qu'à un compte sans rôle.
    autre = register(client, "citoyen.fixe@test.dz", commune_id=territoire_id(client, admin_token, "El Kseur"))
    assert autre
    uid = client.get(URL, headers=auth(admin_token), params={"q": "citoyen.fixe"}).json()[0]["id"]
    res = client.patch(f"{URL}/{uid}", headers=auth(admin_token), json={"telephone_fixe": "034 12 34 56"})
    assert res.status_code == 422 and "sans rôle" in res.json()["detail"]
    # Autres rôles : le contrôle d'avant, rôle envoyé ou non.
    res = client.patch(f"{URL}/{uid}", headers=auth(admin_token), json={"telephone": "0555/12/34/56"})
    assert res.status_code == 200 and res.json()["telephone"] == "0555123456"
    assert client.patch(f"{URL}/{uid}", headers=auth(admin_token), json={"telephone2": "0812 34 56 78"}).status_code == 422
    res = _creer(client, admin_token, email="agent.fixe@test.dz", role_code="citoyen", profil="agent", telephone_fixe=None,
                 telephone=None, telephone2=None)
    assert res.status_code == 422 and "sans rôle" in res.json()["detail"]


def test_the_admin_only_creates_them_in_his_wilaya(client, admin_token):
    # Une autre wilaya, une commune d'une autre wilaya : refusées (403) ; aucun rattachement ou le niveau national : 422.
    tizi = territoire_id(client, admin_token, "Tizi Ouzou", "wilaya")
    assert _creer(client, admin_token, email="tizi@test.dz", territoire_id=tizi).status_code == 403
    communes = client.get("/api/territoires", headers=auth(admin_token), params={"type": "commune"}).json()
    hors_wilaya = next((c for c in communes if c.get("parent_id") not in (None, territoire_id(client, admin_token, "Béjaïa", "wilaya"))), None)
    if hors_wilaya is not None:
        assert _creer(client, admin_token, email="hors@test.dz", territoire_id=hors_wilaya["id"]).status_code == 403
    assert _creer(client, admin_token, email="sans.rattachement@test.dz", territoire_id=None).status_code == 422
    national = territoire_id(client, admin_token, "Algérie", "national")
    assert _creer(client, admin_token, email="national@test.dz", territoire_id=national).status_code == 422
    # Seul l'administrateur crée des comptes.
    citoyen = register(client, "curieux@test.dz")
    assert client.post(URL, headers=auth(citoyen), json=_corps(email="x@test.dz")).status_code == 403


def test_an_account_without_role_only_reads_its_own_profile(client, admin_token, demo):
    compte = _creer(client, admin_token).json()
    token = login(client, "sans.role@test.dz", MOT_DE_PASSE)
    moi = client.get("/api/auth/me", headers=auth(token))
    assert moi.status_code == 200 and moi.json()["id"] == compte["id"]
    assert moi.json()["role_code"] == "sans_role" and moi.json()["permissions"] == []

    plan = client.post("/api/plans", headers=auth(demo("apc.elkseur")), json={"evacuation": EVAC_DECL, "type_code": "C2", "motif": "Crue."}).json()["id"]
    refusees = [
        ("GET", "/api/zones-risque"),
        ("GET", "/api/referentiel"), ("GET", "/api/organismes"), ("GET", "/api/situation"), ("GET", "/api/plans"),
        ("GET", f"/api/plans/{plan}"), ("GET", "/api/plans-orsec"), ("GET", "/api/fiches/mon-module"),
        ("GET", "/api/moyens"), ("GET", "/api/interventions"), ("GET", "/api/module/alertes"),
        ("GET", "/api/signalements/mes"), ("GET", "/api/echanges-information"), ("GET", "/api/utilisateurs"),
        ("GET", "/api/roles"), ("GET", "/api/journal"), ("GET", "/api/rapports"), ("GET", "/api/inondation/plans"),
        ("GET", "/api/dictee/etat"), ("GET", "/api/traduction/etat"), ("GET", "/api/agents/moi/appels"),
        ("PATCH", "/api/auth/me/telephones"), ("PATCH", "/api/auth/me/commune"), ("PATCH", "/api/agents/moi/disponibilite"),
        ("POST", "/api/plans"), ("POST", "/api/echanges-information/messages"),
    ]
    for methode, chemin in refusees:
        res = client.request(methode, chemin, headers=auth(token), json={})
        assert res.status_code == 403, (methode, chemin, res.status_code, res.text)
    detail = client.get("/api/plans", headers=auth(token)).json()["detail"]
    assert "Compte sans rôle" in detail and "désigné" in detail
    # Ses propres notifications restent lisibles (OC-10 : celui qui perd son rôle à la bascule lit pourquoi).
    assert client.get("/api/notifications", headers=auth(token)).status_code == 200
    assert client.get("/api/notifications/compteur", headers=auth(token)).json() == {"non_lues": 0}
    # Un signalement non plus (c'est le rôle du citoyen).
    res = client.post("/api/signalements", headers=auth(token), data={"categorie": "inondation", "description": "Essai.",
                                                                       "latitude": "36.68", "longitude": "4.85"})
    assert res.status_code == 403
    # Les pages publiques restent publiques (comme pour un visiteur).
    assert client.get("/api/situation/publique").status_code == 200


def test_citizen_registration_is_unchanged(client):
    res = client.post("/api/auth/register", json={"nom_complet": "Lila Citoyenne", "email": "lila@test.dz",
                                                  "mot_de_passe": "MotDePasse1", **ACCORD, "telephone": "0555 12 34 56",
                                                  "commune_id": commune_inscription(client)})
    assert res.status_code == 201, res.text
    citoyen = res.json()["utilisateur"]
    assert citoyen["role_code"] == "citoyen" and citoyen["telephone"] == "0555123456"
    assert citoyen["profil"] is None and citoyen["telephone_fixe"] is None
    assert "signalement:creer" in citoyen["permissions"]
    # Ancien contrôle du numéro, inchangé ; un visiteur ne s'inscrit pas sans rôle.
    assert client.post("/api/auth/register", json={"nom_complet": "X", "email": "x1@test.dz",
                                                   "mot_de_passe": "MotDePasse1", **ACCORD,
                                                   "telephone": "0812345678"}).status_code == 422
    res = client.post("/api/auth/register", json={"nom_complet": "Sans Role", "email": "x2@test.dz",
                                                  "mot_de_passe": "MotDePasse1", **ACCORD, "role": "sans_role"})
    assert res.status_code in (403, 422)
    # Les autres rôles se créent comme avant (D10/D11 retireront plus tard l'attribution directe).
    assert register(client, "simple@test.dz")


def test_seeding_the_role_and_adding_the_columns_is_idempotent(client, db, tmp_path):
    from app.core import database
    from app.seed import seed

    seed(db)
    seed(db)
    roles = list(db.scalars(select(Role).where(Role.code == RoleCode.SANS_ROLE)))
    assert len(roles) == 1 and roles[0].permissions == [] and roles[0].libelle == "Compte sans rôle"

    # Base d'avant le sprint 6 : la table des comptes sans les deux colonnes ; les données restent.
    from sqlalchemy import create_engine

    moteur = create_engine(f"sqlite:///{tmp_path / 'ancienne.db'}")
    with moteur.begin() as conn:
        conn.execute(text("CREATE TABLE utilisateurs (id INTEGER PRIMARY KEY, nom_complet VARCHAR(120), "
                          "email VARCHAR(254), telephone VARCHAR(20), telephone2 VARCHAR(20))"))
        conn.execute(text("INSERT INTO utilisateurs (nom_complet, email, telephone) VALUES ('Ancien', 'a@b.dz', '0555000000')"))
    database._upgrade_schema(moteur)
    database._upgrade_schema(moteur)
    colonnes = {c["name"] for c in inspect(moteur).get_columns("utilisateurs")}
    assert {"telephone_fixe", "profil"} <= colonnes
    with moteur.connect() as conn:
        assert conn.execute(text("SELECT nom_complet, telephone, telephone_fixe, profil FROM utilisateurs")).all() == [
            ("Ancien", "0555000000", None, None)
        ]
    moteur.dispose()
    assert db.scalar(select(User).where(User.email == "admin@test.dz")).role_code == RoleCode.ADMIN


def test_the_fixed_line_prefixes_come_from_the_settings(client, admin_token, monkeypatch):
    """L'indicatif du fixe est un réglage (TELEPHONE_FIXE_INDICATIFS) : 034 par défaut, 044 ajoutable sans toucher au
    code ; le formulaire de l'administrateur reçoit la même liste par le référentiel."""
    from types import SimpleNamespace

    from app.core.exceptions import BusinessRuleError
    from app.modules.auth import numeros

    assert client.get("/api/referentiel", headers=auth(admin_token)).json()["indicatifs_fixe"] == ["034"]
    try:
        numeros.verifier_fixe("044 12 34 56")
        raise AssertionError("044 doit être refusé par défaut")
    except BusinessRuleError as exc:
        assert "034" in str(exc)
    monkeypatch.setattr(numeros, "get_settings", lambda: SimpleNamespace(telephone_fixe_indicatifs=["034", "044"]))
    assert numeros.verifier_fixe("044-12-34-56") == "044123456"
    assert client.get("/api/referentiel", headers=auth(admin_token)).json()["indicatifs_fixe"] == ["034", "044"]


def test_every_route_refuses_an_account_without_role_except_its_profile(client, admin_token):
    """Contrôle complet : toutes les routes protégées de l'API (relevées dans le schéma OpenAPI) répondent 403 à un
    compte sans rôle ; seules la lecture de son profil (GET /api/auth/me), de ses désignations et de ses propres
    notifications (OC-10), y compris leur flux en temps réel (suite tâche 7), lui sont ouvertes."""
    import re

    from tests.test_access import PUBLIC

    # Accusés des SMS (ZSMS) : contrôlés par la signature du téléphone, jamais par un compte.
    SIGNEES_PAR_LE_TELEPHONE = {("POST", "/api/sms/etat")}

    _creer(client, admin_token)
    token = login(client, "sans.role@test.dz", MOT_DE_PASSE)
    ouvertes, verifiees = [], 0
    for route, operations in client.app.openapi()["paths"].items():
        url = re.sub(r"\{[^}]+\}", "1", route)
        for methode in operations:
            methode = methode.upper()
            if (methode, route) in PUBLIC:
                continue
            res = client.request(methode, url, headers=auth(token))
            if (methode, route) in SIGNEES_PAR_LE_TELEPHONE:
                # Pas de compte CADM sur cette route : un jeton, quel qu'il soit, n'ouvre rien (401).
                assert res.status_code == 401, (methode, route, res.status_code)
                verifiees += 1
                continue
            if res.status_code != 403:
                ouvertes.append((methode, route, res.status_code))
            verifiees += 1
    propres = {("GET", "/api/auth/me"), ("GET", "/api/designations/moi"), ("GET", "/api/notifications"),
               ("GET", "/api/notifications/compteur"), ("POST", "/api/notifications/lues"),
               ("POST", "/api/notifications/{notification_id}/lu"), ("GET", "/api/notifications/flux"),
               # Suite 4, tâche 27 (loi 25-11) : ses données et ses demandes, comme tout compte.
               ("GET", "/api/moi/donnees"), ("GET", "/api/moi/donnees/export"), ("GET", "/api/moi/demandes"),
               ("POST", "/api/moi/demandes")}
    assert {(m, r) for m, r, _ in ouvertes} == propres, ouvertes
    assert verifiees >= 40
