"""Suite 8, tâche 58 : kit d'installation du serveur de la faculté.

- `scripts/verifier_serveur.py` refuse une clé secrète vide, d'exemple ou trop courte, dit « Conforme » sur une base
  prête (tâches 56 et 57) avec les services d'IA éteints, et échoue si le jeu de démonstration est demandé ;
- `.env.serveur.example` ne contient aucun secret, se lit sans erreur et liste chaque réglage de config.py ;
- la documentation ne cite que des variables qui existent vraiment ;
- systemd et nginx : l'API n'écoute que sur 127.0.0.1.
"""

from __future__ import annotations

import importlib.util
import io
import re
import secrets
import sys
from pathlib import Path

import pytest

from app.core.config import Settings
from app.core.securite_http import SECRETS_EXEMPLES

BACKEND = Path(__file__).resolve().parents[1]
DEPOT = BACKEND.parent
SCRIPTS = BACKEND / "scripts"
EXEMPLE = BACKEND / ".env.serveur.example"
DOC = DEPOT / "docs-projet" / "INSTALLATION_SERVEUR_FAC.md"
MDP = "Donnees-Serveur-2026"
# Adresse sur laquelle rien n'écoute (port « discard ») : les services d'IA sont éteints pendant les tests.
ETEINT = "http://127.0.0.1:9"

# Variables lues ailleurs que dans config.py, à vérifier dans leur propre source.
SERVICE_EQUIPE = ("OLLAMA_HOST", "LLM_MODEL", "EMBED_MODEL", "EMBED_DIM", "VISION_MODEL", "CONSEIL_MODEL")


def _charger(nom: str):
    if nom in sys.modules:
        return sys.modules[nom]
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(nom, SCRIPTS / f"{nom}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[nom] = module
    spec.loader.exec_module(module)
    return module


vs = _charger("verifier_serveur")


def _champs() -> set[str]:
    return {nom.upper() for nom in Settings.model_fields}


def _cles(texte: str) -> dict[str, str]:
    """Clés du fichier, commentées (« # CLE=… ») ou non, avec leur valeur."""
    cles = {}
    for ligne in texte.splitlines():
        m = re.match(r"^#?\s?([A-Z][A-Z0-9_]+)=(.*)$", ligne)
        if m:
            cles[m.group(1)] = m.group(2).strip()
    return cles


def _env_propre(monkeypatch) -> None:
    """Les variables d'environnement passent avant le fichier : on les retire pour lire le fichier seul."""
    for nom in _champs() | set(SERVICE_EQUIPE) | {"DATABASE_URL", "JWT_SECRET"}:
        monkeypatch.delenv(nom, raising=False)


def _fichier(tmp_path: Path, **valeurs: str) -> Path:
    texte = EXEMPLE.read_text(encoding="utf-8")
    for cle, valeur in valeurs.items():
        texte, n = re.subn(rf"^#?\s?{cle}=.*$", lambda _m, c=cle, v=valeur: f"{c}={v}", texte, flags=re.M)
        if not n:
            texte += f"\n{cle}={valeur}\n"
    chemin = tmp_path / "env-serveur"
    chemin.write_text(texte, encoding="utf-8")
    return chemin


def _verifier(chemin: Path) -> tuple[int, str]:
    sortie = io.StringIO()
    rc = vs.verifier(chemin, sortie=sortie)
    return rc, sortie.getvalue()


# ---------------------------------------------------------------------- clé secrète


@pytest.mark.parametrize("cle", ["", "abc123", *sorted(SECRETS_EXEMPLES)])
def test_verification_refuse_cle_vide_exemple_ou_courte(tmp_path, monkeypatch, cle):
    _env_propre(monkeypatch)
    chemin = _fichier(tmp_path, JWT_SECRET=cle, DATABASE_URL=f"sqlite:///{tmp_path / 'vide.db'}")
    rc, texte = _verifier(chemin)
    assert rc == 2
    assert "Clé secrète" in texte and "ÉCHEC" in texte
    # Rien d'autre n'est contrôlé tant que la clé n'est pas corrigée (et la clé n'est jamais affichée).
    assert "Base de données" not in texte
    if cle:
        assert not re.search(rf"(?<![\w.]){re.escape(cle)}(?!\w)", texte)


def test_fichier_absent(tmp_path, capsys):
    assert vs.main(["--env", str(tmp_path / "absent.env")]) == 1


# ---------------------------------------------------------------------- base prête (tâches 56 et 57)


@pytest.fixture(scope="module")
def base_prete(tmp_path_factory):
    from app.core import database
    from app.core.config import get_settings

    ds = _charger("donnees_serveur")
    ps = _charger("plan_serveur")
    dossier = tmp_path_factory.mktemp("kit")
    url = f"sqlite:///{dossier / 'cadm.db'}"
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("DATABASE_URL", url)
        mp.setenv("DONNEES_MOT_DE_PASSE", MDP)
        mp.setenv("SEED_ADMIN_PASSWORD", "Test-Admin-2026!")
        mp.setenv("UPLOAD_DIR", str(dossier / "uploads"))
        get_settings.cache_clear()
        try:
            assert ds.main(["--csv", str(dossier / "hors-depot" / "comptes.csv")]) == 0
            assert ps.main([]) == 0
            yield {"url": url, "uploads": dossier / "uploads"}
        finally:
            get_settings.cache_clear()
            database.configure(get_settings().database_url)


def _serveur(tmp_path, base_prete, **en_plus) -> Path:
    valeurs = {
        "JWT_SECRET": secrets.token_hex(32),
        "DATABASE_URL": base_prete["url"],
        "UPLOAD_DIR": str(base_prete["uploads"]),
        "CORS_ORIGINS": '["https://cadm.exemple.test"]',
        "SEED_ADMIN_PASSWORD": "Admin-Serveur-2026",
        "AI_SERVICE_URL": ETEINT,
        "OLLAMA_HOST": ETEINT,
        "DICTEE_MODELE_DIR": str(tmp_path / "pas-de-modele"),
        "DICTEE_MODELE_PRECIS_DIR": str(tmp_path / "pas-de-modele"),
        "DICTEE_MODELE_TURBO_DIR": str(tmp_path / "pas-de-modele"),
        "DICTEE_MODELE_KAB_DIR": str(tmp_path / "pas-de-modele"),
        "TRADUCTION_MODELE_DIR": str(tmp_path / "pas-de-modele"),
    }
    valeurs.update(en_plus)
    return _fichier(tmp_path, **valeurs)


def test_serveur_pret_conforme_avec_ia_eteinte(tmp_path, monkeypatch, base_prete):
    _env_propre(monkeypatch)
    rc, texte = _verifier(_serveur(tmp_path, base_prete))
    assert rc == 0, texte
    assert "Conforme." in texte
    assert "ÉCHEC" not in texte
    assert "[OK       ] Comptes : 216 comptes" in texte
    assert "Plan ORSEC commune El Kseur : en vigueur, ORSEC S2 2026" in texte
    assert "Plan ORSEC wilaya Béjaïa : en vigueur, ORSEC S2 2026" in texte
    # Services d'IA absents : « ÉTEINT », sans erreur.
    for sujet in ("Service IA de l'équipe", "Ollama", "Traduction (NLLB-200)", "Analyse des photos", "Conseiller"):
        assert re.search(rf"\[ÉTEINT\s*\] {re.escape(sujet)}", texte), sujet


@pytest.mark.parametrize("cle,sujet", [
    ("SEED_DEMO_DATA", "SEED_DEMO_DATA"),
    ("DEMO_HORLOGE", "DEMO_HORLOGE"),
    ("JWT_SECRET_FAIBLE_AUTORISE", "JWT_SECRET_FAIBLE_AUTORISE"),
])
def test_reglage_de_demonstration_refuse(tmp_path, monkeypatch, base_prete, cle, sujet):
    _env_propre(monkeypatch)
    rc, texte = _verifier(_serveur(tmp_path, base_prete, **{cle: "true"}))
    assert rc == 1
    assert re.search(rf"\[ÉCHEC\s*\] {sujet}", texte)


def test_base_vide_refusee(tmp_path, monkeypatch, base_prete):
    _env_propre(monkeypatch)
    rc, texte = _verifier(_serveur(tmp_path, base_prete, DATABASE_URL=f"sqlite:///{tmp_path / 'vide.db'}"))
    assert rc == 1
    assert "ÉCHEC" in texte


def test_service_allume_est_dit_allume(tmp_path, monkeypatch, base_prete):
    """Un service d'IA qui répond n'est plus « éteint » (serveur local d'essai qui répond à /api/tags)."""
    import http.server
    import json
    import threading

    class Repond(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            corps = json.dumps({"models": [{"name": "modele-essai:1b"}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(corps)

        def log_message(self, *args):
            pass

    serveur = http.server.HTTPServer(("127.0.0.1", 0), Repond)
    fil = threading.Thread(target=serveur.serve_forever, daemon=True)
    fil.start()
    try:
        adresse = f"http://127.0.0.1:{serveur.server_port}"
        _env_propre(monkeypatch)
        rc, texte = _verifier(_serveur(tmp_path, base_prete, OLLAMA_HOST=adresse, AI_SERVICE_URL=adresse))
    finally:
        serveur.shutdown()
    assert rc == 0, texte
    assert not re.search(r"\[ÉTEINT\s*\] Ollama", texte)
    assert "modele-essai:1b" in texte
    assert not re.search(r"\[ÉTEINT\s*\] Service IA de l'équipe", texte)


# ---------------------------------------------------------------------- .env.serveur.example


def test_exemple_sans_aucun_secret():
    cles = _cles(EXEMPLE.read_text(encoding="utf-8"))
    for cle, valeur in cles.items():
        if re.search(r"SECRET$|PASSWORD|MOT_DE_PASSE|TOKEN$", cle):
            assert valeur == "", f"{cle} doit rester vide dans l'exemple"
    assert "A_REMPLIR" in cles["DATABASE_URL"]
    # Aucune longue chaîne aléatoire (clé, jeton) n'a été laissée dans le fichier.
    for cle, valeur in cles.items():
        assert not re.search(r"[A-Za-z0-9+=_-]{24,}", valeur), f"{cle} : valeur qui ressemble à une clé"


def test_exemple_reglages_du_serveur():
    cles = _cles(EXEMPLE.read_text(encoding="utf-8"))
    assert cles["SEED_DEMO_DATA"] == "false"
    assert cles["DEMO_HORLOGE"] == "false"
    assert cles["SMS_GATE_ACTIF"] == "false"
    assert cles["JWT_SECRET_FAIBLE_AUTORISE"] == "false"
    for actif in ("ANALYSE_PHOTO_ACTIVE", "PROPOSITION_IA_ACTIVE", "CONSEIL_IA_ACTIVE"):
        assert cles[actif] == "false"
    assert "127.0.0.1" in cles["AI_SERVICE_URL"]
    # La commande qui génère la clé est donnée à côté de JWT_SECRET.
    assert "secrets.token_hex(32)" in EXEMPLE.read_text(encoding="utf-8")


def test_exemple_liste_chaque_reglage_de_config():
    cles = set(_cles(EXEMPLE.read_text(encoding="utf-8")))
    manquants = _champs() - cles
    assert not manquants, f"absents de .env.serveur.example : {sorted(manquants)}"
    inconnus = cles - _champs() - set(SERVICE_EQUIPE) - {"DONNEES_MOT_DE_PASSE"}
    assert not inconnus, f"inconnus de config.py : {sorted(inconnus)}"


def test_exemple_se_lit_une_fois_la_cle_remplie(tmp_path, monkeypatch):
    _env_propre(monkeypatch)
    chemin = _fichier(tmp_path, JWT_SECRET=secrets.token_hex(32))
    s = Settings(_env_file=chemin)
    assert s.seed_demo_data is False and s.demo_horloge is False
    assert s.database_url.startswith("postgresql+psycopg://")


def test_exemple_garde_dans_git():
    lignes = (DEPOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "!.env.serveur.example" in lignes


# ---------------------------------------------------------------------- documentation


def _sources_hors_config() -> str:
    morceaux = [p.read_text(encoding="utf-8") for p in SCRIPTS.glob("*.py")]
    morceaux += [p.read_text(encoding="utf-8") for p in (DEPOT / "frontend" / "src").rglob("*.ts*")]
    morceaux += [p.read_text(encoding="utf-8") for p in (DEPOT / "ai-service").rglob("*.py")]
    morceaux += [p.read_text(encoding="utf-8") for p in DEPOT.glob("docker-compose*.yml")]
    return "\n".join(morceaux)


def test_doc_ne_cite_que_des_variables_qui_existent():
    doc = DOC.read_text(encoding="utf-8")
    citees = set(re.findall(r"`([A-Z][A-Z0-9_]{2,}(?:\*[A-Z0-9_]*)?)", doc))
    citees |= set(re.findall(r"^([A-Z][A-Z0-9_]{2,})=", doc, flags=re.M))
    citees |= set(re.findall(r"\b([A-Z][A-Z0-9]*_[A-Z0-9_]+)=", doc))
    assert {"JWT_SECRET", "DATABASE_URL", "SEED_DEMO_DATA", "DEMO_HORLOGE", "AI_SERVICE_URL"} <= citees
    champs = _champs()
    ailleurs = _sources_hors_config()
    outils = {"GIT_SSH_COMMAND"}  # variable de git
    inconnues = []
    for nom in sorted(citees - outils):
        if "*" in nom:
            motif = re.compile("^" + nom.replace("*", "[A-Z0-9_]+") + "$")
            if not any(motif.match(c) for c in champs):
                inconnues.append(nom)
        elif nom not in champs and not re.search(rf"\b{nom}\b", ailleurs):
            inconnues.append(nom)
    assert not inconnues, f"variables citées qui n'existent nulle part : {inconnues}"


def test_doc_suit_l_ordre_demande():
    doc = DOC.read_text(encoding="utf-8")
    titres = re.findall(r"^## (\d+)\. ", doc, flags=re.M)
    assert titres == [str(n) for n in range(1, 10)]
    for mot in ("donnees_serveur.py", "--verifier", "verifier_serveur.py", "npm ci", "npm run build", "systemd",
                "uvicorn", "Ollama", "sauvegarde.py", "SMS"):
        assert mot in doc, mot


# ---------------------------------------------------------------------- systemd et nginx


def test_api_n_ecoute_que_sur_la_machine():
    service = (DEPOT / "deploiement" / "cadm-api.service").read_text(encoding="utf-8")
    assert "--host 127.0.0.1" in service and "--port 8091" in service
    assert "0.0.0.0" not in service
    assert "User=cadm" in service
    assert not re.search(r"(SECRET|PASSWORD|MOT_DE_PASSE)=", service)
    nginx = (DEPOT / "deploiement" / "nginx-cadm.conf").read_text(encoding="utf-8")
    assert "proxy_pass http://127.0.0.1:8091" in nginx
    assert "root /opt/cadm/frontend/dist" in nginx


def test_sauvegarde_quotidienne_sans_mot_de_passe_en_clair():
    script = (DEPOT / "deploiement" / "sauvegarde-cadm.sh").read_text(encoding="utf-8")
    assert "scripts/sauvegarde.py sauvegarder" in script
    assert "postgresql" not in script  # l'adresse de la base vient de .env
