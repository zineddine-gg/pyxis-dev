"""Suite 12, tâche 94 : CADM entier par Docker sur un poste neuf (docker-compose.yml, docker-compose.gpu.yml,
cadm-docker.sh, .env.example, données de départ au premier démarrage).

Ces tests lisent les fichiers sans lancer Docker, sauf le remplissage réel d'une base SQLite par
scripts/premier_demarrage.py (le même script que le service « donnees »).
"""

import importlib.util
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from app.core.config import get_settings

yaml = pytest.importorskip("yaml", reason="PyYAML est installé avec faster-whisper dans la CI")

BACKEND = Path(__file__).resolve().parents[1]
RACINE = BACKEND.parent
_spec = importlib.util.spec_from_file_location("premier_demarrage", BACKEND / "scripts" / "premier_demarrage.py")
pd = importlib.util.module_from_spec(_spec)
sys.path.insert(0, str(BACKEND / "scripts"))
_spec.loader.exec_module(pd)


def _compose(nom: str = "docker-compose.yml") -> dict:
    return yaml.safe_load((RACINE / nom).read_text(encoding="utf-8"))


def _env_exemple() -> dict[str, str]:
    valeurs = {}
    for ligne in (RACINE / ".env.example").read_text(encoding="utf-8").splitlines():
        if ligne.strip() and not ligne.lstrip().startswith("#"):
            cle, _, valeur = ligne.partition("=")
            valeurs[cle.strip()] = valeur.strip()
    return valeurs


# ---------------------------------------------------------------------- docker-compose.yml


def test_tout_demarre_avec_le_profil_ia_de_env_exemple():
    assert _env_exemple()["COMPOSE_PROFILES"] == "ia"
    services = _compose()["services"]
    for nom in ("ollama", "modele-textes", "modeles", "ia-textes", "ai-service", "dictee-modeles"):
        assert services[nom]["profiles"] == ["ia"], nom


def test_ordre_de_demarrage():
    services = _compose()["services"]
    # Les comptes et les plans sont créés avant que l'API ne serve.
    assert services["backend"]["depends_on"]["donnees"]["condition"] == "service_completed_successfully"
    assert services["site"]["depends_on"]["backend"]["condition"] == "service_healthy"
    # L'indexation attend le modèle de recherche ; le service d'IA n'attend pas les gros modèles.
    assert services["ia-textes"]["depends_on"]["modele-textes"]["condition"] == "service_completed_successfully"
    assert "modeles" not in services["ai-service"]["depends_on"]
    assert "ia-textes" not in services["ai-service"]["depends_on"]
    for nom in ("donnees", "modele-textes", "modeles", "ia-textes", "dictee-modeles"):
        assert services[nom]["restart"] == "no", nom


def test_seul_le_site_est_ouvert_sur_le_reseau():
    services = _compose()["services"]
    assert services["site"]["ports"] == ["${CADM_PORT:-8090}:80"]
    for nom in ("db", "redis", "backend", "ollama", "ai-service"):
        assert "ports" not in services[nom], nom
    # Ports de l'équipe 01 sur le serveur de la faculté : jamais par défaut.
    assert _env_exemple()["CADM_PORT"] not in {"5173", "8080", "8000", "3306"}


def test_backend_en_service_derriere_nginx():
    env = _compose()["services"]["backend"]["environment"]
    assert env["FORWARDED_ALLOW_IPS"] == "*"
    assert env["SEED_DEMO_DATA"] == "false" and env["DEMO_HORLOGE"] == "false"
    assert env["AI_SERVICE_URL"] == "http://ai-service:8000"
    assert env["DATABASE_URL"].endswith("@db:5432/${POSTGRES_DB:-cadm}")
    # Pas de code monté depuis le PC : l'image construite est celle qui tourne.
    volumes = _compose()["services"]["backend"]["volumes"]
    assert not any(v.startswith("./backend") for v in volumes)


def test_une_seule_base_postgresql_avec_pgvector():
    services = _compose()["services"]
    assert services["db"]["image"] == "pgvector/pgvector:pg16"
    assert "ai-db" not in services
    assert "./deploiement/docker/initdb:/docker-entrypoint-initdb.d:ro" in services["db"]["volumes"]
    script = (RACINE / "deploiement" / "docker" / "initdb" / "10-base-ia.sh").read_text(encoding="utf-8")
    assert "CREATE EXTENSION IF NOT EXISTS vector" in script and "CREATE EXTENSION IF NOT EXISTS pg_trgm" in script
    assert os.access(RACINE / "deploiement" / "docker" / "initdb" / "10-base-ia.sh", os.X_OK)
    assert services["ai-service"]["environment"]["DATABASE_URL"].endswith("@db:5432/${AI_DB_NAME:-cadm_ai}")


def test_textes_officiels_dans_l_image_du_service_ia():
    dockerfile = (RACINE / "ai-service" / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY corpus/ corpus/" in dockerfile and "CORPUS_DIR=/app/corpus" in dockerfile
    assert "corpus" not in (RACINE / "ai-service" / ".dockerignore").read_text(encoding="utf-8")
    textes = {p.name for p in (RACINE / "ai-service" / "corpus").glob("*.txt")}
    assert {"Loi_24-04.txt", "Decret_19-59.txt", "Loi_25-11.txt"} <= textes
    commande = " ".join(_compose()["services"]["ia-textes"]["command"])
    assert "python -m scripts.ingest --si-vide" in commande
    # Un échec (modèle absent) ne doit pas bloquer le démarrage du reste : sortie normale avec un message.
    assert "|| echo 'ÉCHEC" in commande


def test_un_telechargement_rate_ne_bloque_pas_le_demarrage():
    """Essai du 21/12 : un service « une seule fois » qui sort en erreur arrête « docker compose up » avant le backend."""
    services = _compose()["services"]
    for nom in ("modele-textes", "modeles"):
        assert "|| echo" in services[nom]["entrypoint"][2] and "exit 1" not in services[nom]["entrypoint"][2], nom
    script = (BACKEND / "scripts" / "docker" / "modeles_dictee.sh").read_text(encoding="utf-8")
    assert script.rstrip().endswith("exit 0")
    conf = (RACINE / "frontend" / "nginx.production.conf").read_text(encoding="utf-8")
    # nginx relit l'adresse du backend : pas de 502 après une recréation du conteneur.
    assert "resolver 127.0.0.11" in conf and "proxy_pass $backend;" in conf


def test_carte_nvidia_par_fichier_a_part():
    gpu = _compose("docker-compose.gpu.yml")["services"]["ollama"]
    device = gpu["deploy"]["resources"]["reservations"]["devices"][0]
    assert device["driver"] == "nvidia" and device["capabilities"] == ["gpu"]
    # Sans carte, le fichier principal reste valable : aucune demande de carte dedans.
    assert "nvidia" not in (RACINE / "docker-compose.yml").read_text(encoding="utf-8").split("services:", 1)[1]


def test_modeles_du_serveur_par_defaut_et_replis_documentes():
    exemple = _env_exemple()
    assert exemple["LLM_MODEL"] == "qwen2.5:14b" and exemple["VISION_MODEL"] == "qwen3-vl:8b-instruct"
    assert exemple["EMBED_MODEL"] == "bge-m3"
    texte = (RACINE / ".env.example").read_text(encoding="utf-8")
    assert "# LLM_MODEL=qwen2.5:7b" in texte and "# VISION_MODEL=qwen3-vl:4b-instruct" in texte
    for cle in ("ANALYSE_PHOTO_ACTIVE", "PROPOSITION_IA_ACTIVE", "CONSEIL_IA_ACTIVE", "ZONE_IA_ACTIVE"):
        assert exemple[cle] == "true", cle


def test_reglages_ia_de_env_exemple_lus_par_l_api():
    from app.core.config import Settings

    exemple = _env_exemple()
    for cle in ("ANALYSE_PHOTO_ACTIVE", "PROPOSITION_IA_ACTIVE", "CONSEIL_IA_ACTIVE", "ZONE_IA_ACTIVE",
                "ANALYSE_PHOTO_TIMEOUT_SECONDES", "PROPOSITION_IA_DELAI_SECONDES", "ZONE_IA_DELAI_SECONDES",
                "CONSEIL_IA_DELAI_SECONDES", "DICTEE_MATERIEL", "TRADUCTION_MATERIEL", "HSTS", "SEED_ADMIN_EMAIL"):
        assert cle in exemple and cle.lower() in Settings.model_fields, cle


def test_comptes_crees_ignores_par_git():
    assert "comptes/" in (RACINE / ".gitignore").read_text(encoding="utf-8").splitlines()


# ---------------------------------------------------------------------- cadm-docker.sh


def test_script_de_lancement():
    script = RACINE / "cadm-docker.sh"
    assert os.access(script, os.X_OK)
    if shutil.which("bash"):
        subprocess.run(["bash", "-n", str(script)], check=True)
    texte = script.read_text(encoding="utf-8")
    # Secrets tirés au hasard, mots de passe demandés, jamais affichés.
    assert "remplacer SECRET_KEY" in texte and "remplacer POSTGRES_PASSWORD" in texte
    assert "read -r -s" in texte
    assert "docker-compose.gpu.yml" in texte and "--gpus all" in texte


# ---------------------------------------------------------------------- premier_demarrage.py


def test_decider():
    vide = {"en_vigueur": 0, "plans": 0, "activite": 0}
    assert pd.decider(vide, "Mot-de-passe-2026") is None
    assert "déjà prête" in pd.decider({**vide, "en_vigueur": 2}, "Mot-de-passe-2026")
    assert "déjà servi" in pd.decider({**vide, "activite": 3}, "Mot-de-passe-2026")
    assert "interrompu" in pd.decider({**vide, "plans": 1}, "Mot-de-passe-2026")
    assert "DONNEES_MOT_DE_PASSE est vide" in pd.decider(vide, "")


@pytest.fixture
def base_neuve(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'docker.db'}")
    monkeypatch.setenv("SEED_ADMIN_PASSWORD", "Test-Admin-2026!")
    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


def test_sans_mot_de_passe_des_comptes_rien_n_est_cree(base_neuve, monkeypatch):
    monkeypatch.setenv("DONNEES_MOT_DE_PASSE", "")
    csv = base_neuve / "comptes" / "comptes_serveur.csv"
    assert pd.main(["--csv", str(csv)]) == 0
    assert not csv.exists()
    assert "DONNEES_MOT_DE_PASSE est vide" in (csv.parent / "etat_donnees.txt").read_text(encoding="utf-8")


def test_premier_demarrage_puis_redemarrage(base_neuve, monkeypatch):
    monkeypatch.setenv("DONNEES_MOT_DE_PASSE", "Donnees-Docker-2026")
    csv = base_neuve / "comptes" / "comptes_serveur.csv"
    assert pd.main(["--csv", str(csv)]) == 0
    etat = (csv.parent / "etat_donnees.txt").read_text(encoding="utf-8")
    assert "Données de départ créées" in etat, etat
    assert pd.etat_base(os.environ["DATABASE_URL"])["en_vigueur"] == 2
    lignes = csv.read_text(encoding="utf-8").splitlines()
    assert len(lignes) > 50 and "mot" not in lignes[0].lower()
    # Deuxième démarrage : rien n'est refait.
    assert pd.main(["--csv", str(csv)]) == 0
    assert "déjà prête" in (csv.parent / "etat_donnees.txt").read_text(encoding="utf-8")
    assert len(csv.read_text(encoding="utf-8").splitlines()) == len(lignes)


def test_aucune_mention_de_l_ancienne_loi():
    for chemin in ("docker-compose.yml", "docker-compose.gpu.yml", ".env.example", "cadm-docker.sh",
                   "INSTALLATION_DOCKER.md", "backend/scripts/premier_demarrage.py"):
        assert not re.search(r"18-07|18‑07", (RACINE / chemin).read_text(encoding="utf-8")), chemin
