"""Suite 4, tâche 30 : propositions du § 7 de TESTS_DE_CHARGE.md qui ne changent aucune règle de l'application.

- réservoir de connexions réglable (DB_POOL_SIZE, DB_MAX_OVERFLOW, DB_POOL_TIMEOUT) ;
- connexion rendue après le contrôle du compte, avant la route ;
- plusieurs processus : préparation de la base un processus à la fois, tâches de fond dans un seul processus ;
- GET /api/plans/actifs : réglages, services et territoires lus une fois par requête, mêmes réponses.
(La lecture commune des flux temps réel est testée dans test_suite4_flux_commun.py.)
"""

import asyncio
import contextlib
import os
import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

from app import tasks
from app.core import database
from app.core.access.dependencies import get_own_account
from app.core.config import get_settings
from app.core.security import decode_access_token
from app.main import create_app
from app.modules.plans.models import Plan
from app.modules.rapports.service import RapportService
from tests.conftest import auth, plan_sans_evacuation

APC = "apc.elkseur@cadm.dz"


class _Compteur:
    def __init__(self) -> None:
        self.requetes: list[str] = []

    def __enter__(self):
        event.listen(database.get_engine(), "before_cursor_execute", self._vu)
        return self

    def __exit__(self, *_):
        event.remove(database.get_engine(), "before_cursor_execute", self._vu)

    def _vu(self, conn, cursor, statement, params, context, executemany):
        self.requetes.append(statement)

    def depuis(self, table: str) -> int:
        return sum(1 for r in self.requetes if f"FROM {table}" in r)


def _requetes_actifs(client, jeton) -> _Compteur:
    with _Compteur() as compteur:
        res = client.get("/api/plans/actifs", headers=auth(jeton))
    assert res.status_code == 200
    return compteur


# ---------------------------------------------------------------- GET /api/plans/actifs (§ 7, point 5)

def test_plans_actifs_lit_les_reglages_et_les_territoires_une_fois(client, demo):
    jeton = demo("apc.elkseur")
    plan_sans_evacuation(APC, "C4", "Essai de lecture des plans actifs.")
    client.get("/api/plans/actifs", headers=auth(jeton))  # premier passage : données de référence chargées
    un = _requetes_actifs(client, jeton)
    for code in ("C3", "C7"):
        plan_sans_evacuation(APC, code, "Essai de lecture des plans actifs.")
    client.get("/api/plans/actifs", headers=auth(jeton))
    trois = _requetes_actifs(client, jeton)
    assert len(client.get("/api/plans/actifs", headers=auth(jeton)).json()) == 3
    # Réglages et territoires du compte : une fois par requête, quel que soit le nombre de plans.
    assert trois.depuis("parametres") == un.depuis("parametres") == 1
    assert trois.depuis("territoires") == un.depuis("territoires")
    # PCF des modules : seulement leur numéro, une fois par territoire (les plans sont tous à El Kseur).
    assert trois.depuis("utilisateurs") == un.depuis("utilisateurs")
    # Ce qui reste propre à chaque plan : au plus 4 lectures de plus par plan (contre 11 avant la tâche 30).
    assert (len(trois.requetes) - len(un.requetes)) / 2 <= 4


def test_plans_actifs_meme_reponse_que_le_plan_lu_seul(client, demo):
    for code in ("C4", "C3"):
        plan_sans_evacuation(APC, code, "Essai de comparaison.")
    for compte in ("apc.elkseur", "resp.m1.elkseur", "wali"):
        jeton = demo(compte)
        liste = client.get("/api/plans/actifs", headers=auth(jeton)).json()
        assert liste, compte
        for plan in liste:
            seul = client.get(f"/api/plans/{plan['id']}", headers=auth(jeton))
            assert seul.status_code == 200
            assert seul.json() == plan, (compte, plan["id"])


def test_modules_avec_pcf_donne_les_memes_modules_que_les_comptes_pcf(client, demo):
    pid = plan_sans_evacuation(APC, "C4", "Essai des PCF.")
    with database.new_session() as session:
        plan = session.get(Plan, pid)
        service = RapportService(session)
        attendu = {mid for mid in service._pcfs(plan) if mid is not None}
        assert attendu and service._modules_avec_pcf(plan) == attendu
        # Gardé le temps du service : pas de seconde lecture.
        with _Compteur() as compteur:
            service._modules_avec_pcf(plan)
        assert compteur.requetes == []


# ---------------------------------------------------------------- connexion rendue avant la route (§ 7, point 2)

def test_le_controle_du_compte_rend_la_connexion(client, demo):
    from fastapi.security import HTTPAuthorizationCredentials

    jeton = demo("apc.elkseur")
    with database.new_session() as session:
        user = get_own_account(HTTPAuthorizationCredentials(scheme="Bearer", credentials=jeton), session)
        assert not session.in_transaction()  # plus de transaction ouverte : la connexion est rendue
        assert user.id == int(decode_access_token(jeton)["sub"])
        assert user.email == APC  # le compte reste lisible


# ---------------------------------------------------------------- réservoir de connexions réglable (§ 7, point 1)

def test_reservoir_de_connexions_reglable(monkeypatch):
    vus: dict = {}

    def faux_moteur(url, **options):
        vus.update(options)
        return object()

    monkeypatch.setattr(database, "create_engine", faux_moteur)
    monkeypatch.setattr(database, "sessionmaker", lambda **_: None)
    monkeypatch.setattr(database, "_engine", database._engine)
    monkeypatch.setattr(database, "_session_factory", database._session_factory)
    reglages = get_settings().model_copy(update={"db_pool_size": 7, "db_max_overflow": 3, "db_pool_timeout": 4.5})
    monkeypatch.setattr(database, "get_settings", lambda: reglages)
    database.configure("postgresql+psycopg://u:p@hote/base")
    assert vus["pool_size"] == 7 and vus["max_overflow"] == 3 and vus["pool_timeout"] == 4.5
    assert vus["pool_pre_ping"] is True
    vus.clear()
    database.configure("sqlite:///:memory:")
    assert "pool_size" not in vus  # SQLite garde ses réglages


def test_reservoir_valeurs_par_defaut():
    reglages = get_settings()
    assert (reglages.db_pool_size, reglages.db_max_overflow, reglages.db_pool_timeout) == (10, 10, 10.0)


# ---------------------------------------------------------------- plusieurs processus (§ 7, point 4)

def test_le_demarrage_prepare_la_base_sous_le_verrou(client, monkeypatch):
    etapes: list[str] = []
    init = database.init_db

    @contextlib.contextmanager
    def verrou():
        etapes.append("prendre")
        yield
        etapes.append("rendre")

    monkeypatch.setattr(database, "verrou_demarrage", verrou)
    monkeypatch.setattr(database, "init_db", lambda: (etapes.append("init"), init())[1])
    with TestClient(create_app()):
        pass
    assert etapes == ["prendre", "init", "rendre"]


def test_sans_postgresql_le_verrou_est_toujours_tenu(client):
    with database.verrou_demarrage():
        pass
    verrou = database.VerrouTaches()
    assert verrou.tenir() and verrou.tenir()
    verrou.lacher()


def test_les_taches_de_fond_attendent_le_verrou(monkeypatch):
    tours: list[int] = []
    reponses = iter([False, True, False, True])

    class FauxVerrou:
        lache = False

        def tenir(self):
            return next(reponses)

        def lacher(self):
            FauxVerrou.lache = True

    async def un_tour():
        tours.append(1)

    attentes = {"n": 0}

    async def attente(_):
        attentes["n"] += 1
        if attentes["n"] > 4:
            raise asyncio.CancelledError

    monkeypatch.setattr(database, "VerrouTaches", FauxVerrou)
    monkeypatch.setattr(tasks, "_un_tour_de_taches", un_tour)
    monkeypatch.setattr(tasks.asyncio, "sleep", attente)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(tasks.boucle_taches())
    assert len(tours) == 2  # un tour seulement quand le verrou est tenu
    assert FauxVerrou.lache


def test_compose_et_dockerfile_reglent_les_processus():
    racine = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    with open(os.path.join(racine, "docker-compose.yml"), encoding="utf-8") as f:
        compose = f.read()
    with open(os.path.join(racine, "backend", "Dockerfile"), encoding="utf-8") as f:
        dockerfile = f.read()
    assert "WEB_CONCURRENCY: ${WEB_CONCURRENCY:-1}" in compose
    for nom in ("DB_POOL_SIZE", "DB_MAX_OVERFLOW", "DB_POOL_TIMEOUT"):
        assert f"{nom}: ${{{nom}:-10}}" in compose
    assert "ENV WEB_CONCURRENCY=1" in dockerfile


URL_PG = os.environ.get("CADM_ESSAI_POSTGRES_URL")


@pytest.mark.skipif(not URL_PG, reason="CADM_ESSAI_POSTGRES_URL non défini (base PostgreSQL d'essai)")
def test_verrous_postgresql(monkeypatch):
    from sqlalchemy import create_engine, text

    monkeypatch.setattr(database, "_engine", None)
    monkeypatch.setattr(database, "_session_factory", None)
    database.configure(URL_PG)
    try:
        premier, second = database.VerrouTaches(), database.VerrouTaches()
        assert premier.tenir() is True
        assert second.tenir() is False  # un seul processus fait les tâches de fond
        assert premier.tenir() is True  # le premier le garde
        premier.lacher()
        assert second.tenir() is True  # un autre reprend quand le premier s'arrête
        second.lacher()
        autre = create_engine(URL_PG)
        with database.verrou_demarrage():
            with autre.connect() as conn:
                pris = conn.execute(
                    text("SELECT pg_try_advisory_lock(:c)"), {"c": database.VERROU_DEMARRAGE}
                ).scalar()
                assert pris is False  # un second processus attendrait
        with autre.connect() as conn:
            assert conn.execute(text("SELECT pg_try_advisory_lock(:c)"), {"c": database.VERROU_DEMARRAGE}).scalar()
            conn.execute(text("SELECT pg_advisory_unlock(:c)"), {"c": database.VERROU_DEMARRAGE})
        autre.dispose()
    finally:
        database.get_engine().dispose()


def test_la_ci_suit_les_branches_de_la_suite_4():
    """Les branches suite4-* déclenchent la CI (sans cela, la branche de cette tâche n'aurait aucun passage)."""
    from pathlib import Path

    ci = (Path(__file__).resolve().parents[2] / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    declencheurs = ci.split("pull_request:")[0]
    assert '- "suite4-*"' in declencheurs


def test_le_passage_de_charge_de_la_ci_tourne_sur_postgresql():
    from pathlib import Path

    ci = (Path(__file__).resolve().parents[2] / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    job = ci.split("\n  charge:\n", 1)[1].split("\n  # ", 1)[0]
    # Suite 4, tâche 31 : s'arrêter aussi au job suivant (le job « tests-ecran » de la tâche 25 suit « charge »).
    job = re.split(r"\n  [a-z][a-z0-9-]*:\n", job, maxsplit=1)[0]
    assert "image: postgres:16" in job
    assert 'DATABASE_URL: "postgresql+psycopg://' in job and "sqlite" not in job
    assert 'WEB_CONCURRENCY: "2"' in job
    assert "tests/test_suite4_charge_code.py -k postgresql" in job and "SKIPPED" in job


def test_installation_explique_les_processus_et_les_connexions():
    from pathlib import Path

    doc = (Path(__file__).resolve().parents[2] / "docs-projet" / "INSTALLATION.md").read_text(encoding="utf-8")
    partie = doc.split("Plusieurs processus et connexions à la base (suite 4, tâche 30)", 1)[1]
    for nom in ("WEB_CONCURRENCY", "DB_POOL_SIZE", "DB_MAX_OVERFLOW", "DB_POOL_TIMEOUT", "max_connections"):
        assert nom in partie
    assert "par processus" in partie


def test_tests_de_charge_donne_la_capacite_mesuree_avant_et_apres():
    from pathlib import Path

    doc = (Path(__file__).resolve().parents[2] / "docs-projet" / "TESTS_DE_CHARGE.md").read_text(encoding="utf-8")
    partie = doc.split("## 8. Suite 4, tâche 30", 1)[1]
    assert "95e centile" in partie and "1 %" in partie and "PostgreSQL 16" in partie
    for serie in ("Avant (1 processus)", "Après, 1 processus", "Après, 4 processus"):
        assert serie in partie
    assert "Aucune cible n'est fixée" in partie
