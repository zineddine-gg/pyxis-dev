"""Suite 4, tâche 29 : sécurité.

1. Jetons : un changement ou une réinitialisation de mot de passe, et un bannissement, rendent invalides les jetons
   déjà donnés (version de jeton par compte) ; la durée de 8 h est gardée.
2. Traduction et dictée : limite d'usage par compte (réglable), avec réponse 429.
(Les points 3 à 5 sont vérifiés par test_suite4_securite_deploiement.py.)"""

from datetime import UTC, datetime, timedelta

import jwt

from app.core import database
from app.core.config import get_settings
from app.core.securite_http import LimiteUsage, TropDeDemandesError
from app.core.security import create_access_token, decode_access_token
from app.modules.auth.repository import UserRepository
from app.modules.notifications import flux
from tests.conftest import auth, create_signalement, login, register, territoire_id

MDP = "MotDePasse1"
ME = "/api/auth/me"


def _id(email: str) -> int:
    with database.new_session() as session:
        return UserRepository(session).get_by_email(email).id


def test_la_duree_des_jetons_reste_de_8_heures():
    assert get_settings().access_token_minutes == 8 * 60
    payload = decode_access_token(create_access_token(1, "citoyen", 3))
    assert payload["exp"] - payload["iat"] == 8 * 3600 and payload["ver"] == 3


def test_changer_son_mot_de_passe_ferme_les_autres_sessions_et_donne_un_nouveau_jeton(client):
    premier = register(client, "jeton.a@test.dz")
    second = login(client, "jeton.a@test.dz", MDP)  # une autre session (autre appareil)
    res = client.patch("/api/auth/me/mot-de-passe", headers=auth(premier),
                       json={"actuel": MDP, "nouveau": "Nouveau123!"})
    assert res.status_code == 200
    nouveau = res.json()["access_token"]
    for ancien in (premier, second):
        refus = client.get(ME, headers=auth(ancien))
        assert refus.status_code == 401 and "reconnectez-vous" in refus.json()["detail"]
    assert "أعد تسجيل الدخول" in client.get(ME, headers=auth(premier)).json()["detail_ar"]
    assert client.get(ME, headers=auth(nouveau)).status_code == 200
    assert client.get(ME, headers=auth(login(client, "jeton.a@test.dz", "Nouveau123!"))).status_code == 200


def test_un_mot_de_passe_refuse_ne_change_pas_la_version(client):
    jeton = register(client, "jeton.b@test.dz")
    res = client.patch("/api/auth/me/mot-de-passe", headers=auth(jeton),
                       json={"actuel": "faux", "nouveau": "Nouveau123!"})
    assert res.status_code == 422
    assert client.get(ME, headers=auth(jeton)).status_code == 200


def test_la_reinitialisation_par_l_administrateur_invalide_les_jetons(client, admin_token):
    kseur = territoire_id(client, admin_token, "El Kseur")
    jeton = register(client, "jeton.c@test.dz", commune_id=kseur)
    user_id = _id("jeton.c@test.dz")
    # Une autre modification du compte (sans mot de passe) ne ferme pas la session.
    assert client.patch(f"/api/utilisateurs/{user_id}", headers=auth(admin_token),
                        json={"nom_complet": "Jeton C"}).status_code == 200
    assert client.get(ME, headers=auth(jeton)).status_code == 200
    assert client.patch(f"/api/utilisateurs/{user_id}", headers=auth(admin_token),
                        json={"mot_de_passe": "Reinit-2026!"}).status_code == 200
    assert client.get(ME, headers=auth(jeton)).status_code == 401
    assert client.get(ME, headers=auth(login(client, "jeton.c@test.dz", "Reinit-2026!"))).status_code == 200


def test_un_jeton_d_avant_le_bannissement_reste_refuse_apres_la_reactivation(client, admin_token):
    jeton = register(client, "jeton.d@test.dz")
    create_signalement(client, jeton)
    user_id = _id("jeton.d@test.dz")
    url = f"/api/admin/signalements/auteurs/{user_id}"
    assert client.post(f"{url}/bannir", headers=auth(admin_token), json={"motif": "faux_repetes"}).status_code == 200
    assert client.post(f"{url}/reactiver", headers=auth(admin_token)).json()["actif"] is True
    assert client.get(ME, headers=auth(jeton)).status_code == 401
    assert client.get(ME, headers=auth(login(client, "jeton.d@test.dz", MDP))).status_code == 200


def test_un_jeton_sans_version_vaut_la_version_0(client):
    register(client, "jeton.e@test.dz")
    user_id = _id("jeton.e@test.dz")
    settings = get_settings()
    maintenant = datetime.now(UTC)
    contenu = {"sub": str(user_id), "role": "citoyen", "iat": maintenant, "exp": maintenant + timedelta(hours=1)}
    sans_version = jwt.encode(contenu, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    assert client.get(ME, headers=auth(sans_version)).status_code == 200
    with database.new_session() as session:
        UserRepository(session).get(user_id).version_jeton = 1
        session.commit()
    assert client.get(ME, headers=auth(sans_version)).status_code == 401


def test_le_flux_temps_reel_se_ferme_quand_la_version_change(client, monkeypatch):
    monkeypatch.setattr(flux, "INTERVALLE_S", 0.02)
    monkeypatch.setattr(flux, "DUREE_MAX_S", 0.5)
    jeton = register(client, "jeton.f@test.dz")
    user_id = _id("jeton.f@test.dz")
    # Suite 4, tâche 31 : les flux lisent par la lecture commune de la tâche 30 (`etats_des_comptes`, puis la version).
    original = flux.etats_des_comptes
    appels = {"n": 0}

    def etat(user_ids, db=None):
        appels["n"] += 1
        if appels["n"] == 2:
            with database.new_session() as session:
                UserRepository(session).get(user_id).version_jeton = 5
                session.commit()
        return original(user_ids, db)

    monkeypatch.setattr(flux, "etats_des_comptes", etat)
    try:
        texte = client.get("/api/notifications/flux", headers=auth(jeton)).text
    finally:
        flux._ouverts.clear()
    assert texte.rstrip().endswith('data: {"raison": "compte_inactif"}')


# ---------------------------------------------------------------------- 2. limite d'usage


def test_limite_usage_fenetre_glissante_par_compte_et_par_usage():
    temps = {"t": 0.0}
    limite = LimiteUsage({"dictee": 2, "traduction": 0}, 60, horloge=lambda: temps["t"])
    limite.compter("dictee", 1)
    limite.compter("dictee", 1)
    try:
        limite.compter("dictee", 1)
        raise AssertionError("429 attendu")
    except TropDeDemandesError as erreur:
        assert erreur.status_code == 429 and erreur.secondes == 61
    limite.compter("dictee", 2)  # autre compte : sa propre limite
    for _ in range(50):
        limite.compter("traduction", 1)  # 0 : pas de limite
    temps["t"] = 60.5
    limite.compter("dictee", 1)  # la fenêtre a glissé


def test_traduction_au_dela_de_la_limite_du_compte_429(client, monkeypatch):
    monkeypatch.setattr(client.app.state, "limite_usage", LimiteUsage({"traduction": 2, "dictee": 1}, 60))
    from app.modules.traduction import service

    monkeypatch.setattr(service, "traduire",
                        lambda texte, source, cible: {"texte": texte, "source": "fr", "cible": cible})
    a, b = register(client, "usage.a@test.dz"), register(client, "usage.b@test.dz")
    corps = {"texte": "Bonjour", "cible": "ar"}
    codes = [client.post("/api/traduction", headers=auth(a), json=corps).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    refus = client.post("/api/traduction", headers=auth(a), json=corps)
    assert refus.status_code == 429 and "طلبات كثيرة" in refus.json()["detail_ar"]
    assert client.post("/api/traduction", headers=auth(b), json=corps).status_code == 200


def test_dictee_au_dela_de_la_limite_du_compte_429(client, monkeypatch):
    monkeypatch.setattr(client.app.state, "limite_usage", LimiteUsage({"traduction": 0, "dictee": 1}, 60))
    from app.modules.dictee import service

    monkeypatch.setattr(service, "transcrire",
                        lambda contenu, duree, langue, contexte: {"texte": "x", "langue": "fr", "duree": 1.0})
    jeton = register(client, "usage.c@test.dz")
    fichier = {"audio": ("a.wav", b"RIFF", "audio/wav")}
    envoi = lambda: client.post("/api/dictee", headers=auth(jeton), files=fichier)  # noqa: E731
    assert envoi().status_code == 200
    assert envoi().status_code == 429


def test_limites_d_usage_reglables_et_documentees():
    settings = get_settings()
    assert settings.dictee_limite_demandes > 0 and settings.traduction_limite_demandes > 0
    assert settings.usage_fenetre_minutes >= 1
    from pathlib import Path

    exemple = (Path(__file__).resolve().parents[1] / ".env.example").read_text(encoding="utf-8")
    for nom in ("DICTEE_LIMITE_DEMANDES", "TRADUCTION_LIMITE_DEMANDES", "USAGE_FENETRE_MINUTES"):
        assert nom in exemple


def test_la_ci_suit_les_branches_de_la_suite_4():
    """Les branches suite4-* déclenchent la CI (sans cela, la branche de cette tâche n'aurait aucun passage)."""
    from pathlib import Path

    ci = (Path(__file__).resolve().parents[2] / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    declencheurs = ci.split("pull_request:")[0]
    assert '- "suite4-*"' in declencheurs
