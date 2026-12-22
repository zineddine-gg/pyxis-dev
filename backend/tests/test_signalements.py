from tests.conftest import PNG, auth, create_signalement, register, territoire_id


def test_citoyen_creates_signalement_with_photo_and_gps(client):
    token = register(client, "c@test.dz")
    res = create_signalement(
        client,
        token,
        latitude="36.6797",
        longitude="4.8522",
        source_position="gps",
        nombre_personnes="4",
        files={"photo": ("photo.png", PNG, "image/png")},
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["reference"] == "SIG-00001"
    assert body["statut"] == "non_verifie"
    assert body["a_photo"] is True
    assert body["source_position"] == "gps"
    assert body["nombre_personnes"] == 4
    # La commune est déduite de la position, la catégorie du type d'événement.
    assert body["commune"] == "El Kseur" and body["wilaya"] == "Béjaïa"
    assert body["type_code"] == "C2" and body["type_libelle"] == "Inondations"


def test_citoyen_can_choose_the_commune_instead_of_gps(client):
    token = register(client, "c@test.dz")
    akbou = territoire_id(client, token, "Akbou")
    res = create_signalement(client, token, commune_id=str(akbou), categorie="incendie_foret")
    assert res.status_code == 201, res.text
    assert res.json()["commune"] == "Akbou" and res.json()["type_code"] == "C4"


def test_validation_errors(client):
    token = register(client, "c@test.dz")
    assert create_signalement(client, token, categorie="volcan").status_code == 422
    assert create_signalement(client, token, categorie="degats_agricoles").status_code == 422  # plus proposé
    assert client.post(
        "/api/signalements", headers=auth(token), data={"categorie": "seisme", "description": "Les murs tremblent fort.", "latitude": "36.5"}
    ).status_code == 422
    assert create_signalement(client, token, description="court").status_code == 422
    # Ni commune ni position : refusé.
    assert client.post(
        "/api/signalements", headers=auth(token), data={"categorie": "seisme", "description": "Les murs tremblent fort."}
    ).status_code == 422
    bad_photo = create_signalement(client, token, files={"photo": ("x.gif", b"GIF89a", "image/gif")})
    assert bad_photo.status_code == 422


def test_users_only_see_their_own_signalements(client):
    alice = register(client, "alice@test.dz")
    bob = register(client, "bob@test.dz")
    sid = create_signalement(client, alice).json()["id"]
    create_signalement(client, bob)

    mine = client.get("/api/signalements/mes", headers=auth(alice)).json()
    assert [s["id"] for s in mine] == [sid]
    assert client.get(f"/api/signalements/{sid}", headers=auth(alice)).status_code == 200
    assert client.get(f"/api/signalements/{sid}", headers=auth(bob)).status_code == 404
    assert client.get("/api/module/alertes", headers=auth(alice)).status_code == 403


def test_citoyen_cannot_decide(client):
    token = register(client, "c@test.dz")
    sid = create_signalement(client, token).json()["id"]
    res = client.post(f"/api/signalements/{sid}/confirmer", headers=auth(token), json={"gravite": 2})
    assert res.status_code == 403


def test_photo_access_rules(client, demo):
    alice = register(client, "alice@test.dz")
    bob = register(client, "bob@test.dz")
    commune_a = territoire_id(client, alice, "Commune A (test)")
    sid = create_signalement(
        client, alice, commune_id=str(commune_a), files={"photo": ("p.png", PNG, "image/png")}
    ).json()["id"]
    assert client.get(f"/api/signalements/{sid}/photo", headers=auth(alice)).content.startswith(PNG[:8])
    # Le responsable du module alerté voit la photo ; les autres non.
    assert client.get(f"/api/signalements/{sid}/photo", headers=auth(demo("resp.m1.a"))).status_code == 200
    assert client.get(f"/api/signalements/{sid}/photo", headers=auth(demo("resp.m2.a"))).status_code == 404
    assert client.get(f"/api/signalements/{sid}/photo", headers=auth(bob)).status_code == 404
