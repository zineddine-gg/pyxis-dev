from tests.conftest import ACCORD, auth, commune_inscription, login, register


def test_register_citoyen_returns_token_and_permissions(client):
    res = client.post(
        "/api/auth/register",
        json={
            "nom_complet": "Amina B.",
            "email": "Amina@Test.dz",
            "telephone": "0555 12 34 56",
            "mot_de_passe": "MotDePasse1", **ACCORD,
            "role": "citoyen",
            "commune_id": commune_inscription(client),
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert body["access_token"]
    user = body["utilisateur"]
    assert user["email"] == "amina@test.dz"
    assert user["telephone"] == "0555123456"
    assert user["role_code"] == "citoyen"
    assert "signalement:creer" in user["permissions"]
    assert "signalement:valider" not in user["permissions"]


def test_agriculteur_registers_as_citoyen(client):
    # OC-04 : l'« agriculteur » du sprint 1 devient un citoyen.
    token = register(client, "agri@test.dz", role="agriculteur")
    me = client.get("/api/auth/me", headers=auth(token)).json()
    assert me["role_code"] == "citoyen"


def test_register_cannot_choose_privileged_role(client):
    for role in ("admin", "wali", "responsable_module"):
        res = client.post(
            "/api/auth/register",
            json={"nom_complet": "Pirate", "email": f"x{role}@test.dz", "mot_de_passe": "MotDePasse1", **ACCORD, "role": role},
        )
        assert res.status_code == 403


def test_register_duplicate_email_is_rejected(client):
    register(client, "doublon@test.dz")
    res = client.post(
        "/api/auth/register",
        json={"nom_complet": "Autre", "email": "DOUBLON@test.dz", "mot_de_passe": "MotDePasse1", **ACCORD,
              "telephone": "0555 12 34 56", "commune_id": commune_inscription(client)},
    )
    assert res.status_code == 409


def test_inscription_sans_commune_ou_sans_telephone_refusee(client):
    """Suite 11, tâche 83 : commune et téléphone obligatoires côté serveur ; message en français et en arabe."""
    base = {"nom_complet": "Sans", "mot_de_passe": "MotDePasse1", **ACCORD}
    commune = commune_inscription(client)
    res = client.post("/api/auth/register", json={**base, "email": "s1@test.dz", "commune_id": commune})
    assert res.status_code == 422 and "téléphone" in res.json()["detail"] and res.json()["detail_ar"]
    res = client.post("/api/auth/register", json={**base, "email": "s2@test.dz", "telephone": "0555 12 34 56"})
    assert res.status_code == 422 and "commune" in res.json()["detail"] and "بلديت" in res.json()["detail_ar"]
    res = client.post("/api/auth/register", json={**base, "email": "s3@test.dz", "telephone": "0555 12 34 56",
                                                  "commune_id": 999_999})
    assert res.status_code == 422 and res.json()["detail_ar"]
    # Nom, e-mail et mot de passe restent obligatoires.
    for manque in ("nom_complet", "mot_de_passe"):
        corps = {**base, "email": "s4@test.dz", "telephone": "0555 12 34 56", "commune_id": commune}
        corps.pop(manque)
        assert client.post("/api/auth/register", json=corps).status_code == 422
    assert client.post("/api/auth/register", json={**base, "telephone": "0555 12 34 56",
                                                    "commune_id": commune}).status_code == 422
    res = client.post("/api/auth/register", json={**base, "email": "s5@test.dz", "telephone": "0555 12 34 56",
                                                  "commune_id": commune})
    assert res.status_code == 201 and res.json()["utilisateur"]["territoire_id"] == commune


def test_ancien_compte_sans_commune_pas_touche(client):
    """Les comptes déjà créés sans commune ni téléphone restent valides (connexion, profil)."""
    from tests.conftest import ancien_citoyen_sans_commune

    jeton = ancien_citoyen_sans_commune(client, "ancien@test.dz")
    me = client.get("/api/auth/me", headers=auth(jeton)).json()
    assert me["territoire_id"] is None and me["telephone"] is None


def test_register_invalid_phone(client):
    res = client.post(
        "/api/auth/register",
        json={"nom_complet": "Tel", "email": "tel@test.dz", "telephone": "12345", "mot_de_passe": "MotDePasse1", **ACCORD},
    )
    assert res.status_code == 422
    assert "téléphone" in res.json()["detail"]


def test_login_success_and_failures(client):
    register(client, "log@test.dz", password="MotDePasse1")
    assert login(client, "LOG@test.dz", "MotDePasse1")
    bad = client.post("/api/auth/login", json={"email": "log@test.dz", "mot_de_passe": "mauvais"})
    assert bad.status_code == 401
    unknown = client.post("/api/auth/login", json={"email": "inconnu@test.dz", "mot_de_passe": "x"})
    assert unknown.status_code == 401


def test_me_requires_valid_token(client):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers=auth("jeton.invalide")).status_code == 401


def test_citoyen_chooses_commune(client, admin_token):
    token = register(client, "c@test.dz")
    communes = client.get("/api/territoires", headers=auth(token), params={"type": "commune"}).json()
    kseur = next(c["id"] for c in communes if c["nom"] == "El Kseur")
    me = client.patch("/api/auth/me/commune", headers=auth(token), json={"commune_id": kseur}).json()
    assert me["territoire_nom"] == "El Kseur"
    assert client.patch("/api/auth/me/commune", headers=auth(admin_token), json={"commune_id": kseur}).status_code == 403


def test_change_own_password_needs_the_old_one(client):
    token = register(client, "mdp@test.dz")
    ancien = "MotDePasse1"
    url = "/api/auth/me/mot-de-passe"
    essai = lambda mdp: client.post("/api/auth/login", json={"email": "mdp@test.dz", "mot_de_passe": mdp}).status_code  # noqa: E731
    assert essai(ancien) == 200
    assert client.patch(url, json={"actuel": ancien, "nouveau": "Nouveau123!"}).status_code == 401
    assert client.patch(url, headers=auth(token), json={"actuel": "faux", "nouveau": "Nouveau123!"}).status_code == 422
    assert client.patch(url, headers=auth(token), json={"actuel": ancien, "nouveau": "court"}).status_code == 422
    assert client.patch(url, headers=auth(token), json={"actuel": ancien, "nouveau": ancien}).status_code == 422
    assert essai(ancien) == 200
    assert client.patch(url, headers=auth(token), json={"actuel": ancien, "nouveau": "Nouveau123!"}).status_code == 200
    assert essai(ancien) == 401
    assert essai("Nouveau123!") == 200
