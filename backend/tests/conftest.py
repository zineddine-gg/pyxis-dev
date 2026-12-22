import os
import tempfile

# Base SQLite en mémoire pour les tests : la configuration doit être posée avant d'importer l'application.
os.environ.update(
    DATABASE_URL="sqlite:///:memory:",
    DATABASE_AUTO_CREATE="false",
    SEED_DEMO_DATA="false",
    SEED_ADMIN_EMAIL="admin@test.dz",
    SEED_ADMIN_PASSWORD="Test-Admin-2026!",
    DEMO_PASSWORD="Test-Demo-2026!",
    TACHES_PERIODIQUES="false",
    DICTEE_MATERIEL="cpu",  # pas d'essai de carte graphique pendant les tests
    BCRYPT_ROUNDS="4",
    JWT_SECRET="secret-de-test-suffisamment-long-pour-hs256",
    UPLOAD_DIR=tempfile.mkdtemp(prefix="cadm-uploads-"),
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core import database  # noqa: E402
from app.main import create_app  # noqa: E402
from app.modules.designations.bascule import CycleService  # noqa: E402
from app.seed import plan_orsec_exemple, seed_demo  # noqa: E402
from tests.jeu_de_test import seed_communes_test  # noqa: E402

DEMO = "Test-Demo-2026!"
# Vraie image d'un pixel, telle que le serveur la réécrit (suite 13, tâche 101).
PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
    b"\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff\xff\x7f\x00\t\xfb\x03\xfd*\x86\xe3\x8a\x00\x00\x00\x00IEND\xaeB`\x82"
)


@pytest.fixture(autouse=True)
def flux_notifications_court(monkeypatch):
    """Suite tâche 7 : un test qui ouvre le flux des notifications (balayage de toutes les routes, par exemple) le lit
    en entier ; il se ferme ici en moins d'une seconde au lieu de 5 minutes."""
    from app.modules.notifications import flux

    monkeypatch.setattr(flux, "INTERVALLE_S", 0.02)
    monkeypatch.setattr(flux, "DUREE_MAX_S", 0.2)


@pytest.fixture
def client():
    engine = database.configure("sqlite:///:memory:")
    with TestClient(create_app()) as c:
        yield c
    engine.dispose()


@pytest.fixture
def db(client):
    with database.new_session() as session:
        yield session


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# L3 (relecture du 12/12) : la zone d'évacuation est obligatoire au déclenchement des plans C1, C2, C4, C5, C6 et C9
# (route du plan et acceptation d'une demande). Cercle d'essai, sans donnée des autorités.
TYPES_EVACUATION_DECLENCHEMENT = ("C1", "C2", "C4", "C5", "C6", "C9")
EVAC_DECL = {"latitude": 36.684, "longitude": 4.852, "rayon_m": 400, "motif_code": "autre",
             "precision": "Zone d'essai évacuée au déclenchement."}


def evac_decl(type_code: str | None) -> dict:
    """Champ `evacuation` à joindre au corps d'un déclenchement : la zone d'essai pour un type « à évacuer », rien
    sinon (la zone est refusée pour les autres types)."""
    return {"evacuation": EVAC_DECL} if type_code in TYPES_EVACUATION_DECLENCHEMENT else {}


def plan_sans_evacuation(email: str, type_code: str, motif: str, exercice: bool = False) -> int:
    """Plan déclenché par le service, SANS la zone d'évacuation exigée par les routes (comme le lancement d'un exercice
    programmé, L6) : pour les tests des évacuations décidées à la main pendant le plan, qui comptent les évacuations."""
    from app.modules.auth.repository import UserRepository
    from app.modules.plans.service import PlanService

    with database.new_session() as session:
        autorite = UserRepository(session).get_by_email(email)
        plan = PlanService(session).declencher(autorite, type_code, motif, exercice)
        session.commit()
        return plan.id


# Suite 4, tâche 27 : cases de l'inscription cochées.
ACCORD = {"notice_lue": True, "majeur_ou_accord": True}


# Suite 11, tâche 83 : commune et téléphone obligatoires à l'inscription. Valeurs d'essai mises par défaut quand un
# test ne les donne pas : Toudja, commune que les tests n'utilisent pas ailleurs, et un mobile au bon format.
COMMUNE_INSCRIPTION_DEFAUT = "Toudja"
TELEPHONE_INSCRIPTION_DEFAUT = "0555 00 00 00"


def commune_inscription(client, nom: str = COMMUNE_INSCRIPTION_DEFAUT) -> int:
    rows = client.get("/api/territoires", params={"type": "commune"}).json()
    return next(t["id"] for t in rows if t["nom"] == nom)


def register(client, email: str, role: str = "citoyen", password: str = "MotDePasse1", **extra) -> str:
    # Suite 11, tâche 83 : commune et téléphone par défaut (obligatoires à l'inscription).
    if "commune_id" not in extra:
        extra["commune_id"] = commune_inscription(client)
    extra.setdefault("telephone", TELEPHONE_INSCRIPTION_DEFAUT)
    res = client.post(
        "/api/auth/register",
        # Suite 4, tâche 27 : les deux cases de l'inscription (loi 25-11), cochées sauf avis contraire.
        json={"nom_complet": f"Test {email}", "email": email, "mot_de_passe": password, "role": role,
              "notice_lue": True, "majeur_ou_accord": True, **extra},
    )
    assert res.status_code == 201, res.text
    return res.json()["access_token"]


def ancien_citoyen_sans_commune(client, email: str, password: str = "MotDePasse1") -> str:
    """Suite 11, tâche 83 : compte de citoyen créé AVANT que la commune soit obligatoire (sans commune ni téléphone).
    Ces comptes existent encore et ne sont pas touchés ; on ne peut plus en créer par l'inscription."""
    from app.modules.auth.service import AuthService

    with database.new_session() as session:
        AuthService(session).create_account(f"Test {email}", email, None, password, "citoyen")
        session.commit()
    return login(client, email, password)


def login(client, email: str, password: str = DEMO) -> str:
    res = client.post("/api/auth/login", json={"email": email, "mot_de_passe": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


@pytest.fixture
def admin_token(client) -> str:
    return login(client, "admin@test.dz", "Test-Admin-2026!")


@pytest.fixture
def demo(client):
    """Jeu de démonstration (El Kseur, Béjaïa) et communes de test A à E des tests, un compte par rôle.

    Renvoie une fonction qui donne le jeton d'un compte de démonstration (ex. demo("resp.m1.a")).
    """
    with database.new_session() as session:
        seed_demo(session, DEMO)
        seed_communes_test(session, DEMO)
        # OC-10 : les comptes des communes de test (créés après seed_demo) reçoivent aussi leur désignation.
        CycleService(session).reprendre(demarrage=True)
        # Plan ORSEC d'El Kseur déjà rédigé (v1 en vigueur, v2 en cours) : jeu d'essai des tests seulement.
        from app.modules.territoires.repository import TerritoireRepository

        plan_orsec_exemple(session, TerritoireRepository(session).find("El Kseur", "commune"))
    tokens: dict[str, str] = {}

    def token(name: str) -> str:
        email = name if "@" in name else f"{name}@cadm.dz"
        if email not in tokens:
            tokens[email] = login(client, email)
        return tokens[email]

    return token


def territoire_id(client, token: str, nom: str, type_: str = "commune") -> int:
    rows = client.get("/api/territoires", headers=auth(token), params={"type": type_}).json()
    return next(t["id"] for t in rows if t["nom"] == nom)


def create_signalement(client, token: str, **overrides):
    data = {
        "categorie": "inondation",
        "description": "L'eau monte dans la rue principale.",
    }
    data.update(overrides)
    if "commune_id" not in data and "latitude" not in data:
        data["latitude"], data["longitude"] = "36.6833", "4.85"  # El Kseur
    files = data.pop("files", None)
    return client.post("/api/signalements", headers=auth(token), data=data, files=files)


@pytest.fixture
def jour(monkeypatch):
    """OC-10 : date du jour fixée (29/11/2026 par défaut) ; renvoie une fonction pour la changer, ex. jour(date(2027, 1, 1)).
    Les tests du cycle semestriel la fixent toujours : leur résultat ne dépend pas du jour où la suite est lancée."""
    from datetime import date

    from app.modules.designations import horloge

    etat = {"date": date(2026, 11, 29)}
    monkeypatch.setattr(horloge, "date_reelle", lambda: etat["date"])

    def fixer(nouvelle: date) -> date:
        etat["date"] = nouvelle
        return nouvelle

    return fixer
