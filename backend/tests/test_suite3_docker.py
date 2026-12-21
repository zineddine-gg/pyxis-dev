"""Suite 3, tâche 22 : docker compose, .env.example et essai de restauration dans la CI.

Ces tests lisent les fichiers d'installation sans lancer Docker : la CI (job « docker ») fait l'essai réel.
"""
import re
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml", reason="PyYAML est installé avec faster-whisper dans la CI")

RACINE = Path(__file__).resolve().parents[2]
COMPOSE = RACINE / "docker-compose.yml"
ENV_EXEMPLE = RACINE / ".env.example"
CI = RACINE / ".github" / "workflows" / "ci.yml"

# Suite 12, tâche 94 : données de départ (donnees) et écrans construits (site) par défaut ; l'IA dans le profil « ia »,
# allumé par .env (COMPOSE_PROFILES=ia) et éteint dans la CI.
SERVICES_PAR_DEFAUT = {"db", "redis", "backend", "donnees", "site"}
SERVICES_IA = {"ollama", "modele-textes", "modeles", "ia-textes", "ai-service", "dictee-modeles"}


def _compose() -> dict:
    return yaml.safe_load(COMPOSE.read_text(encoding="utf-8-sig"))


def _env_exemple() -> dict[str, str]:
    valeurs = {}
    for ligne in ENV_EXEMPLE.read_text(encoding="utf-8-sig").splitlines():
        ligne = ligne.strip()
        if not ligne or ligne.startswith("#"):
            continue
        cle, _, valeur = ligne.partition("=")
        valeurs[cle.strip()] = valeur.strip()
    return valeurs


def test_services_par_defaut_sans_profil():
    services = _compose()["services"]
    sans_profil = {nom for nom, s in services.items() if not s.get("profiles")}
    assert sans_profil == SERVICES_PAR_DEFAUT


def test_ia_en_profil_facultatif():
    services = _compose()["services"]
    for nom in SERVICES_IA:
        assert services[nom]["profiles"] == ["ia"], nom
    # Le serveur ne dépend pas de l'IA : il démarre sans elle.
    for nom in SERVICES_PAR_DEFAUT:
        dependances = set(services[nom].get("depends_on") or {})
        assert not dependances & SERVICES_IA, nom


def test_service_de_sauvegarde():
    service = _compose()["services"]["sauvegarde"]
    assert service["profiles"] == ["outils"]
    assert service["build"]["dockerfile"] == "Dockerfile.sauvegarde"
    assert service["environment"]["POSTGRES_HOST"] == "db"
    assert "uploads_data:/uploads" in service["volumes"]
    dockerfile = (RACINE / "Dockerfile.sauvegarde").read_text(encoding="utf-8")
    # Même version majeure que le serveur PostgreSQL (suite 12, tâche 94 : image pgvector/pgvector:pg16).
    assert "postgres:16" in dockerfile
    assert _compose()["services"]["db"]["image"] == "pgvector/pgvector:pg16"
    assert "backend/scripts/sauvegarde.py" in dockerfile


def test_variables_obligatoires_dans_env_exemple():
    texte = COMPOSE.read_text(encoding="utf-8-sig")
    exemple = _env_exemple()
    # ${VAR} ou ${VAR:?message} : sans valeur par défaut, la variable doit figurer dans .env.example.
    obligatoires = set(re.findall(r"\$\{([A-Z_][A-Z0-9_]*)(?:\}|:\?)", texte))
    assert obligatoires, "aucune variable trouvée"
    assert obligatoires <= set(exemple), obligatoires - set(exemple)


def test_aucun_secret_en_clair_dans_compose():
    services = _compose()["services"]
    for nom, service in services.items():
        env = service.get("environment") or {}
        if isinstance(env, list):
            env = dict(item.partition("=")[::2] for item in env)
        for cle, valeur in env.items():
            if re.search(r"PASSWORD|SECRET|TOKEN", cle):
                assert str(valeur).startswith("${"), (nom, cle)


def test_env_exemple_valeurs_fausses():
    exemple = _env_exemple()
    for cle, valeur in exemple.items():
        if re.search(r"PASSWORD|SECRET_KEY", cle):
            assert "changer-moi" in valeur or "remplacer" in valeur, cle
    # Les variables décrites existent dans le serveur (plus de nom ancien ignoré en silence).
    assert "ACCESS_TOKEN_MINUTES" in exemple
    for ancienne in ("ACCESS_TOKEN_EXPIRE_MINUTES", "REFRESH_TOKEN_EXPIRE_DAYS"):
        assert ancienne not in exemple
    # Suite 4, tâche 30 : DB_POOL_SIZE et DB_MAX_OVERFLOW sont de nouveau lus par le serveur.
    from app.core.config import Settings

    for cle in ("DB_POOL_SIZE", "DB_MAX_OVERFLOW", "DB_POOL_TIMEOUT"):
        if cle in exemple:
            assert cle.lower() in Settings.model_fields, cle


def test_access_token_minutes_est_lu_par_le_serveur(monkeypatch):
    from app.core.config import Settings

    monkeypatch.setenv("ACCESS_TOKEN_MINUTES", "60")
    assert Settings().access_token_minutes == 60


def test_sauvegardes_ignorees_par_git():
    lignes = (RACINE / ".gitignore").read_text(encoding="utf-8-sig").splitlines()
    assert "sauvegardes/" in lignes


def test_ci_essai_de_restauration():
    ci = yaml.safe_load(CI.read_text(encoding="utf-8"))
    jobs = ci["jobs"]
    assert jobs["sauvegarde"]["services"]["postgres"]["image"].startswith("postgres:16")
    texte = CI.read_text(encoding="utf-8")
    assert "CADM_ESSAI_POSTGRES_URL" in texte
    etapes = "\n".join(str(e.get("run", "")) for e in jobs["docker"]["steps"])
    assert "docker compose" in etapes
    assert "sauvegarde sauvegarder" in etapes
    assert "restaurer" in etapes and "--oui" in etapes


def test_ci_outils_postgresql_16_sans_paquet_du_systeme():
    """Première CI : le système du runner n'avait pas de paquet postgresql-client-16. Les outils viennent de l'image
    postgres:16, la même version majeure que le serveur."""
    ci = yaml.safe_load(CI.read_text(encoding="utf-8"))
    etapes = "\n".join(str(e.get("run", "")) for e in ci["jobs"]["sauvegarde"]["steps"])
    assert "postgresql-client-16" not in etapes
    for outil in ("pg_dump", "pg_restore", "psql"):
        assert outil in etapes
    assert "postgres:16 $outil" in etapes and "GITHUB_PATH" in etapes
