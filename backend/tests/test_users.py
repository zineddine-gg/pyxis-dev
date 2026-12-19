import pytest

from app.core.exceptions import BusinessRuleError
from tests.conftest import ancien_citoyen_sans_commune, auth, login, register, territoire_id


def _user_id(client, token, email):
    users = client.get("/api/utilisateurs", headers=auth(token), params={"q": email}).json()
    return users[0]["id"]


def _module_id(client, token, numero):
    modules = client.get("/api/referentiel", headers=auth(token)).json()["modules"]
    return next(m["id"] for m in modules if m["numero"] == numero)


def _kseur(client, token=None):
    return territoire_id(client, token or "", "El Kseur")


def test_only_admin_can_manage_accounts(client, admin_token):
    citoyen = register(client, "c@test.dz", commune_id=_kseur(client))
    ancien_citoyen_sans_commune(client, "sans.commune@test.dz")
    assert client.get("/api/utilisateurs", headers=auth(citoyen)).status_code == 403
    res = client.get("/api/utilisateurs", headers=auth(admin_token))
    assert res.status_code == 200
    # L'administrateur gère sa wilaya : un citoyen sans commune n'en fait pas partie.
    assert {u["email"] for u in res.json()} == {"admin@test.dz", "c@test.dz"}


def test_rattachement_rules_for_the_eight_roles(client, admin_token, db):
    from app.modules.auth.service import AuthService

    commune = territoire_id(client, admin_token, "El Kseur")
    wilaya = territoire_id(client, admin_token, "Béjaïa", "wilaya")
    module1 = _module_id(client, admin_token, 1)

    def create(role, email, **extra):
        body = {"nom_complet": "Test", "email": email, "mot_de_passe": "Motdepasse1", "role_code": role, **extra}
        return client.post("/api/utilisateurs", headers=auth(admin_token), json=body)

    # OC-10 : l'administrateur ne donne plus les rôles de module (agent, responsable, directeur), même avec un
    # rattachement correct : ils se donnent par désignation (403, message explicite) et aucun compte n'est créé.
    for rang, (role, extra) in enumerate([
        ("agent_module", {"territoire_id": commune}),
        ("agent_module", {"module_id": module1, "territoire_id": commune}),
        ("responsable_module", {"module_id": module1, "territoire_id": commune}),
        ("directeur_module", {"module_id": module1, "territoire_id": wilaya}),
    ]):
        res = create(role, f"module{rang}@t.dz", **extra)
        assert res.status_code == 403 and "par désignation" in res.json()["detail"], res.text
    assert client.get("/api/utilisateurs", headers=auth(admin_token), params={"q": "@t.dz"}).json() == []
    # Les rattachements des rôles de module restent contrôlés (désignation, demandes de comptes) : un agent ou un
    # responsable exige un module et une commune ; le directeur et (OC-10) le suppléant d'un directeur de wilaya
    # peuvent être rattachés à la wilaya.
    regles = AuthService(db)
    with pytest.raises(BusinessRuleError):
        regles.check_rattachement("agent_module", None, commune)
    with pytest.raises(BusinessRuleError):
        regles.check_rattachement("agent_module", module1, wilaya)
    assert regles.check_rattachement("agent_module", module1, commune)[:2] == (module1, commune)
    assert regles.check_rattachement("directeur_module", module1, wilaya)[:2] == (module1, wilaya)
    assert regles.check_rattachement("responsable_module", module1, wilaya)[:2] == (module1, wilaya)
    # Autorités : commune, wilaya, national (attribué d'office au ministre).
    assert create("president_apc", "p1@t.dz", territoire_id=wilaya).status_code == 422
    assert create("president_apc", "p2@t.dz", territoire_id=commune).status_code == 201
    assert create("wali", "w@t.dz", territoire_id=wilaya).status_code == 201
    # Le ministre (niveau national) et les comptes des autres wilayas ne relèvent pas de l'administrateur.
    assert create("ministre", "m@t.dz").status_code == 403
    autre_wilaya = territoire_id(client, admin_token, "Tizi Ouzou", "wilaya")
    assert create("wali", "w15@t.dz", territoire_id=autre_wilaya).status_code == 403
    # Un administrateur ne crée pas d'administrateur.
    assert create("admin", "admin2@t.dz", territoire_id=wilaya).status_code == 403
    # Les anciens rôles ne sont plus attribuables.
    assert create("gestionnaire", "g@t.dz").status_code == 422


def test_admin_changes_role_and_details(client, admin_token):
    register(client, "promu@test.dz", commune_id=_kseur(client))
    uid = _user_id(client, admin_token, "promu@test.dz")
    akbou = territoire_id(client, admin_token, "Akbou")
    # OC-10 : un rôle de module ne se donne plus par l'écran des comptes (403), rien ne change.
    refus = client.patch(f"/api/utilisateurs/{uid}", headers=auth(admin_token), json={
        "role_code": "responsable_module", "module_id": _module_id(client, admin_token, 2), "territoire_id": akbou})
    assert refus.status_code == 403 and "par désignation" in refus.json()["detail"]
    assert client.get(f"/api/utilisateurs/{uid}", headers=auth(admin_token)).json()["role_code"] == "citoyen"
    # Les autres rôles se donnent toujours ici : secrétaire général d'Akbou.
    res = client.patch(
        f"/api/utilisateurs/{uid}",
        headers=auth(admin_token),
        json={"role_code": "secretaire_general", "territoire_id": akbou, "nom_complet": "Promu Secrétaire général"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["role_code"] == "secretaire_general" and body["territoire_nom"] == "Akbou"
    # Décret 19-59, art. 43 : le SG ne désigne plus les directeurs (c'est l'autorité du territoire), il lit l'historique.
    assert "plan_orsec:coordonner" in body["permissions"] and "designation:directeur" not in body["permissions"]
    assert "historique:lire" in body["permissions"] and "kpi:lire" in body["permissions"]
    assert body["nom_complet"] == "Promu Secrétaire général"


def test_email_conflict_on_update(client, admin_token):
    register(client, "a@test.dz", commune_id=_kseur(client))
    register(client, "b@test.dz", commune_id=_kseur(client))
    uid = _user_id(client, admin_token, "b@test.dz")
    res = client.patch(f"/api/utilisateurs/{uid}", headers=auth(admin_token), json={"email": "a@test.dz"})
    assert res.status_code == 409


def test_deactivated_account_is_locked_out(client, admin_token):
    token = register(client, "parti@test.dz", password="MotDePasse1", commune_id=_kseur(client))
    uid = _user_id(client, admin_token, "parti@test.dz")
    res = client.patch(f"/api/utilisateurs/{uid}", headers=auth(admin_token), json={"actif": False})
    assert res.status_code == 200 and res.json()["actif"] is False

    # Le jeton déjà émis ne fonctionne plus, et la connexion est refusée.
    assert client.get("/api/auth/me", headers=auth(token)).status_code == 401
    res = client.post("/api/auth/login", json={"email": "parti@test.dz", "mot_de_passe": "MotDePasse1"})
    assert res.status_code == 403

    client.patch(f"/api/utilisateurs/{uid}", headers=auth(admin_token), json={"actif": True})
    assert login(client, "parti@test.dz", "MotDePasse1")


def test_admin_cannot_deactivate_self_or_remove_last_admin(client, admin_token):
    me = client.get("/api/auth/me", headers=auth(admin_token)).json()
    res = client.patch(f"/api/utilisateurs/{me['id']}", headers=auth(admin_token), json={"actif": False})
    assert res.status_code == 422
    res = client.patch(f"/api/utilisateurs/{me['id']}", headers=auth(admin_token), json={"role_code": "citoyen"})
    assert res.status_code == 422
    assert "administrateur" in res.json()["detail"]


def test_roles_and_permissions_matrix(client, admin_token):
    res = client.get("/api/roles", headers=auth(admin_token))
    assert res.status_code == 200
    roles = {r["code"]: {p["code"] for p in r["permissions"]} for r in res.json()}
    # OC-04 : huit rôles ; sprint 3 : le secrétaire général (rédaction du plan ORSEC) ; sprint 6 (D9) : le compte
    # sans rôle, en attente de désignation ; L6 (décret 19-59, art. 21) : la cellule de veille de la wilaya.
    assert set(roles) == {
        "citoyen", "agent_module", "responsable_module", "directeur_module", "president_apc", "wali", "ministre", "admin",
        "secretaire_general", "sans_role", "veille",
    }
    # Le secrétaire général ne remplit pas les fiches (pas de « fiche:rediger ») ; il tient à jour les zones à risque.
    # Depuis le sprint 6 (D16), ce n'est plus lui qui dit au PCF du module 4 quoi annoncer à la population.
    # OC-10 : il lit l'historique de son territoire ; depuis le 03/12 (décret 19-59, art. 43), il ne désigne plus les
    # directeurs des 13 modules : c'est l'autorité du territoire (P/APC ou wali).
    assert roles["secretaire_general"] == {
        "plan_orsec:coordonner", "fiche:lire", "rapport:lire", "zone_risque:lire", "zone_risque:gerer",
        "assistant:interroger", "assistant:documents_gerer", "historique:lire",
        "kpi:lire",
        # L6 : il lit le programme des exercices, les bulletins de veille et les sites d'hébergement (module 7).
        "exercice:lire", "veille:lire", "hebergement:lire",
    }
    # Tableau de bord KPI (EQ02-104) : autorités, secrétaire général et administrateur ; jamais les modules ni les citoyens.
    assert sorted(c for c, p in roles.items() if "kpi:lire" in p) == ["admin", "ministre", "president_apc", "secretaire_general", "wali"]
    # OC-10 : autorité (P/APC ou wali) → directeur (PCF) → deux suppléants et agents ; historique pour le SG, les
    # autorités communale et de wilaya et l'administrateur ; horloge de démonstration pour l'administrateur seul.
    assert sorted(c for c, p in roles.items() if "designation:directeur" in p) == ["president_apc", "wali"]
    assert sorted(c for c, p in roles.items() if "designation:equipe" in p) == ["directeur_module"]
    assert sorted(c for c, p in roles.items() if "historique:lire" in p) == [
        "admin", "president_apc", "secretaire_general", "wali",
    ]
    assert sorted(c for c, p in roles.items() if "horloge:demo" in p) == ["admin"]
    # Compte sans rôle : aucune permission, pas même la consultation des zones à risque.
    assert roles["sans_role"] == set()
    assert sorted(code for code, perms in roles.items() if "assistant:documents_gerer" in perms) == [
        "admin", "directeur_module", "ministre", "president_apc", "secretaire_general", "wali",
    ]
    # D16 : le président de l'APC (commune) ou le wali (wilaya) échange avec le PCF du module 4 ; pas le ministre.
    assert sorted(code for code, perms in roles.items() if "information:echanger" in perms) == [
        "directeur_module", "president_apc", "wali",
    ]
    assert all("zone_risque:lire" in perms for code, perms in roles.items() if code != "sans_role")
    assert [code for code, perms in roles.items() if "zone_risque:gerer" in perms] == ["secretaire_general"]
    assert "rapport:compte_rendu" in roles["directeur_module"] and "rapport:compte_rendu" not in roles["responsable_module"]
    assert "fiche:rediger" in roles["directeur_module"] and "fiche:rediger" not in roles["responsable_module"]
    assert "plan_orsec:approuver" in roles["president_apc"] and "rapport:lire" in roles["wali"]
    assert "rapport:lire" not in roles["citoyen"] and "rapport:lire" not in roles["responsable_module"]
    # Chaîne agent → PCO → PCF → maire : le PCO traite les alertes et déclare « hors de contrôle »,
    # le PCF demande le plan au président de l'APC.
    assert "intervention:hors_controle" in roles["responsable_module"]
    assert "module:alertes_lire" in roles["responsable_module"]
    assert "module:alertes_lire" not in roles["directeur_module"]
    assert "plan:demander" in roles["directeur_module"] and "plan:demander" not in roles["responsable_module"]
    assert "intervention:hors_controle" not in roles["agent_module"]
    assert "intervention:gerer" not in roles["directeur_module"]
    assert "plan:declencher" in roles["wali"] and "plan:declencher" not in roles["responsable_module"]
    assert "module:alertes_lire" not in roles["president_apc"]
    assert "compte:gerer" in roles["admin"] and "compte:gerer" not in roles["citoyen"]
