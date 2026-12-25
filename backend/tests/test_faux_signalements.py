"""Faux signalements : nature du rejet, alerte de l'administrateur, bannissement, limite d'envoi (25/12)."""

import pytest
from sqlalchemy import select

from app.core import database
from app.modules.auth.bannissement import normaliser_email, normaliser_telephone
from app.modules.auth.models import IdentifiantBanni
from tests.conftest import auth, commune_inscription, create_signalement, register

PC = "resp.m1.elkseur"
LAT, LNG = 36.6833, 4.85


@pytest.fixture
def pc(client, demo):
    return auth(demo(PC))


def _faux(client, pc, token, nature="volontaire", categorie="incendie_foret", km=0.0):
    sid = create_signalement(client, token, categorie=categorie, latitude=str(LAT + km / 111.2), longitude=str(LNG)).json()["id"]
    res = client.post(f"/api/signalements/{sid}/rejeter", headers=pc, json={"motif": "Rien sur place.", "nature": nature})
    assert res.status_code == 200, res.text
    assert res.json()["nature_rejet"] == nature
    return sid


def _alertes(client, admin_token):
    rows = client.get("/api/notifications", headers=auth(admin_token)).json()
    return [n for n in rows if n["evenement"] == "FAUX_SIGNALEMENTS"]


def _a_traiter(client, admin_token):
    return client.get("/api/admin/signalements/a-traiter", headers=auth(admin_token)).json()


def _inscrire(client, email, telephone):
    return client.post("/api/auth/register", json={
        "nom_complet": "Nouveau compte", "email": email, "mot_de_passe": "MotDePasse1", "telephone": telephone,
        "commune_id": commune_inscription(client), "notice_lue": True, "majeur_ou_accord": True})


def test_la_nature_du_rejet_est_exigee(client, demo, pc):
    sid = create_signalement(client, register(client, "a@test.dz")).json()["id"]
    url = f"/api/signalements/{sid}/rejeter"
    assert client.post(url, headers=pc, json={"motif": "Rien sur place."}).status_code == 422
    assert client.post(url, headers=pc, json={"motif": "Rien sur place.", "nature": "peut-être"}).status_code == 422


def test_une_erreur_de_bonne_foi_ne_compte_jamais(client, demo, pc, admin_token):
    token = register(client, "sincere@test.dz")
    for _ in range(3):
        _faux(client, pc, token, nature="bonne_foi")
    assert _alertes(client, admin_token) == [] and _a_traiter(client, admin_token) == []
    messages = [n["message"] for n in client.get("/api/notifications", headers=auth(token)).json()]
    assert messages and not any("banni" in m for m in messages)


def test_l_administrateur_est_prevenu_au_seuil_puis_ignore(client, demo, pc, admin_token):
    token = register(client, "farceur@test.dz")
    _faux(client, pc, token)
    assert _alertes(client, admin_token) == []
    deuxieme = _faux(client, pc, token)
    alertes = _alertes(client, admin_token)
    assert len(alertes) == 1 and "Test farceur@test.dz" in alertes[0]["message"]
    (dossier,) = _a_traiter(client, admin_token)
    assert dossier["auteur"]["volontaires"] == 2 and dossier["preuves"][0]["id"] == deuxieme
    assert dossier["preuves"][0]["motif_decision"] == "Rien sur place."
    auteur = dossier["auteur"]["id"]
    url = f"/api/admin/signalements/auteurs/{auteur}/ignorer"
    assert client.post(url, headers=pc).status_code == 403
    assert client.post(url, headers=auth(admin_token)).status_code == 200
    assert _a_traiter(client, admin_token) == []
    assert client.post(url, headers=auth(admin_token)).status_code == 409
    # Il recommence : l'administrateur est de nouveau prévenu.
    _faux(client, pc, token)
    assert len(_alertes(client, admin_token)) == 2 and len(_a_traiter(client, admin_token)) == 1
    avertis = [n["message"] for n in client.get("/api/notifications", headers=auth(token)).json()]
    assert any("votre compte peut être banni" in m for m in avertis)


def test_carte_de_plusieurs_auteurs_seuls_les_coches_comptent(client, demo, pc, admin_token):
    x, y, honnete = (register(client, f"{n}@test.dz") for n in ("x", "y", "honnete"))
    client.patch("/api/admin/parametres", headers=auth(admin_token), json={"seuil_fausses_alertes": 1})
    ids = [create_signalement(client, t, categorie="incendie_foret").json()["id"] for t in (x, y, honnete, x)]
    url = f"/api/signalements/{ids[0]}/rejeter"
    corps = {"motif": "Rien sur place.", "nature": "volontaire"}
    # Sans la version de la carte, le PCO n'a vu qu'un signalement : rien n'est rejeté.
    assert client.post(url, headers=pc, json=corps).status_code == 409
    corps["version"] = client.get(f"/api/signalements/{ids[0]}", headers=pc).json()["groupe"]["version"]
    assert client.post(url, headers=pc, json=corps).status_code == 422  # lesquels ?
    assert client.post(url, headers=pc, json={**corps, "signalements_volontaires": [ids[0], 9999]}).status_code == 422
    res = client.post(url, headers=pc, json={**corps, "signalements_volontaires": [ids[0], ids[1], ids[3]]})
    assert res.status_code == 200, res.text
    natures = {m["id"]: m["nature_rejet"] for m in client.get(f"/api/signalements/{ids[0]}/groupe", headers=pc).json()["signalements"]}
    assert natures == {ids[0]: "volontaire", ids[1]: "volontaire", ids[2]: "bonne_foi", ids[3]: "volontaire"}
    # Une seule notification pour les deux ; deux envois pour la même fausse catastrophe comptent une fois.
    (alerte,) = _alertes(client, admin_token)
    assert "Test x@test.dz, Test y@test.dz" in alerte["message"] and "honnete" not in alerte["message"]
    assert sorted(d["auteur"]["volontaires"] for d in _a_traiter(client, admin_token)) == [1, 1]
    recu = client.get("/api/notifications", headers=auth(honnete)).json()
    assert len(recu) == 1 and "n'a pas été retenu" in recu[0]["message"]


def test_banni_ne_se_reinscrit_pas(client, demo, pc, admin_token):
    token = register(client, "nom.prenom@gmail.com", telephone="0555 12 34 56")
    voisin = register(client, "voisin@test.dz", telephone="0666 11 22 33")
    _faux(client, pc, token)
    _faux(client, pc, token)
    (dossier,) = _a_traiter(client, admin_token)
    assert dossier["comptes_meme_numero"] == 0
    auteur = dossier["auteur"]["id"]
    ban = client.post(f"/api/admin/signalements/auteurs/{auteur}/bannir", headers=auth(admin_token), json={"motif": "malveillant"})
    assert ban.status_code == 200 and _a_traiter(client, admin_token) == []
    assert client.get("/api/auth/me", headers=auth(token)).status_code in (401, 403)
    refus = client.post("/api/auth/login", json={"email": "nom.prenom@gmail.com", "mot_de_passe": "MotDePasse1"})
    assert refus.status_code == 403 and "14" in refus.text and "1021" in refus.text
    # Autre adresse avec le même numéro, même boîte Gmail écrite autrement, numéro mis dans le profil d'un autre.
    memes = [("autre@test.dz", "0555123456"), ("nomprenom+2@gmail.com", "0777 00 00 01"), ("autre@test.dz", "213555123456")]
    for email, telephone in memes:
        res = _inscrire(client, email, telephone)
        assert res.status_code in (403, 422), res.text
        assert res.status_code == 422 or "1021" in res.text
    assert client.patch("/api/auth/me/telephones", headers=auth(voisin),
                        json={"telephone": "0555 12 34 56", "telephone2": None}).status_code == 403
    assert _inscrire(client, "innocent@test.dz", "0777 00 00 01").status_code == 201
    # Aucune valeur en clair en base.
    with database.new_session() as db:
        lignes = db.scalars(select(IdentifiantBanni)).all()
        assert {ligne.type for ligne in lignes} == {"email", "telephone"}
        assert all(len(ligne.empreinte) == 64 for ligne in lignes)
    # Réactivé : tout est effacé.
    assert client.post(f"/api/admin/signalements/auteurs/{auteur}/reactiver", headers=auth(admin_token)).status_code == 200
    assert _inscrire(client, "famille@test.dz", "0555 12 34 56").status_code == 201


def test_essayer_un_numero_ne_dit_pas_s_il_est_banni(client, demo, pc, admin_token):
    """Une adresse déjà prise répond pareil, que le numéro donné soit banni ou non ; le refus ne dit pas « banni »."""
    token = register(client, "banni@test.dz", telephone="0555 12 34 56")
    curieux = register(client, "curieux@test.dz", telephone="0666 11 22 33")
    _faux(client, pc, token)
    _faux(client, pc, token)
    auteur = _a_traiter(client, admin_token)[0]["auteur"]["id"]
    client.post(f"/api/admin/signalements/auteurs/{auteur}/bannir", headers=auth(admin_token), json={"motif": "malveillant"})
    reponses = [_inscrire(client, "curieux@test.dz", tel) for tel in ("0555 12 34 56", "0777 00 00 01")]
    assert [r.status_code for r in reponses] == [409, 409] and reponses[0].text == reponses[1].text
    refus = client.patch("/api/auth/me/telephones", headers=auth(curieux),
                         json={"telephone": "0555 12 34 56", "telephone2": None})
    assert refus.status_code == 403 and "banni" not in refus.text and "1021" in refus.text


def test_effacement_apres_la_decision_et_sans_laisser_le_nom(client, demo, pc, admin_token):
    token = register(client, "farceur@test.dz")
    for _ in range(2):
        _faux(client, pc, token)
    # « Mes données » : la décision et le dossier y sont.
    donnees = client.get("/api/moi/donnees", headers=auth(token)).json()
    assert {(s["nature_rejet"], s["motif_decision"]) for s in donnees["signalements"]} == {("volontaire", "Rien sur place.")}
    assert [(d["etat"], d["nombre"]) for d in donnees["fausses_alertes"]] == [("a_traiter", 2)]
    demande = client.post("/api/moi/demandes", headers=auth(token),
                          json={"type": "effacement", "motif": "ne_plus_utiliser"})
    assert demande.status_code == 201, demande.text
    url = f"/api/admin/demandes-droits/{demande.json()['id']}/decision"
    admin = auth(admin_token)
    refus = client.post(url, headers=admin, json={"decision": "faite"})
    assert refus.status_code == 409 and "fausses alertes" in refus.text
    auteur = _a_traiter(client, admin_token)[0]["auteur"]["id"]
    client.post(f"/api/admin/signalements/auteurs/{auteur}/ignorer", headers=admin)
    assert client.post(url, headers=admin, json={"decision": "faite"}).status_code == 200
    (avis,) = _alertes(client, admin_token)
    assert "farceur" not in avis["message"] and "Compte effacé fait de fausses alertes volontaires" in avis["message"]


def test_normalisation():
    assert normaliser_email(" A.B+x@GoogleMail.com ") == "ab@gmail.com"
    assert normaliser_email("a.b@test.dz") == "a.b@test.dz"
    assert normaliser_telephone("+213 555 12 34 56") == normaliser_telephone("0555 12 34 56")


def test_limite_par_heure(client, demo, admin_token):
    token = register(client, "bavard@test.dz")
    client.patch("/api/admin/parametres", headers=auth(admin_token), json={"signalements_max_par_heure": 2})
    assert [create_signalement(client, token).status_code for _ in range(3)] == [201, 201, 429]
    refus = create_signalement(client, token)
    assert "14" in refus.text and "1021" in refus.text
    assert create_signalement(client, register(client, "autre@test.dz")).status_code == 201
    client.patch("/api/admin/parametres", headers=auth(admin_token), json={"signalements_max_par_heure": 0})
    assert create_signalement(client, token).status_code == 201
