"""Suite 4, tâche 29, points 3 à 5 : profil Docker « production » (écrans construits servis par nginx, HSTS, Redis
gardé par défaut), exemple de sauvegarde quotidienne, explications de JWT_SECRET et de METRICS_TOKEN ; et, côté
écrans, le nouveau jeton gardé après un changement de mot de passe (point 1)."""

import re
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]


def _lire(chemin: str) -> str:
    return (RACINE / chemin).read_text(encoding="utf-8-sig")


def _service(compose: str, nom: str) -> str:
    """Bloc d'un service de docker-compose.yml (lignes indentées sous « nom: »), sans dépendre de PyYAML."""
    debut = compose.index(f"\n  {nom}:\n")
    suite = re.search(r"\n  [a-z][\w-]*:\n|\nvolumes:", compose[debut + 1:])
    return compose[debut: debut + 1 + (suite.start() if suite else len(compose))]


def test_profil_production_ecrans_construits_servis_par_nginx():
    compose = _lire("docker-compose.yml")
    # Suite 12, tâche 94 : écrans construits servis par nginx par défaut (service « site », plus de profil).
    prod = _service(compose, "site")
    assert "profiles:" not in prod and "dockerfile: Dockerfile.production" in prod
    assert "condition: service_healthy" in prod
    # Redis et le serveur restent des services par défaut (aucun profil).
    for nom in ("redis", "backend", "db"):
        assert "profiles:" not in _service(compose, nom)
    docker = _lire("frontend/Dockerfile.production")
    assert "RUN npm run build" in docker and re.search(r"^FROM nginx:", docker, re.M)
    assert "COPY nginx.production.conf /etc/nginx/conf.d/default.conf" in docker and "/app/dist" in docker


def test_nginx_pose_hsts_et_relaie_l_api_sans_tampon():
    conf = _lire("frontend/nginx.production.conf")
    hsts = 'add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;'
    # nginx n'hérite pas des add_header du bloc server dans un bloc location qui en pose : chacun répète HSTS.
    blocs = re.findall(r"location [^{]+\{([^}]*)\}", conf)
    assert hsts in conf.split("location")[0]
    assert all(hsts in bloc for bloc in blocs if "add_header" in bloc)
    # Suite 12, tâche 94 : adresse du backend dans une variable, relue par le DNS de Docker.
    assert "set $backend http://backend:8000;" in conf and "resolver 127.0.0.11" in conf
    api = next(bloc for bloc in blocs if "proxy_pass $backend;" in bloc)
    assert "proxy_buffering off;" in api
    assert "try_files $uri $uri/ /index.html;" in conf


def test_installation_sauvegarde_quotidienne_30_jours_copie_hors_machine():
    doc = _lire("docs-projet/INSTALLATION.md")
    partie = doc[doc.index("### Exemple de planification"): doc.index("## 6. Restaurer")]
    assert "choix de l'application" in partie and "Rien n'est imposé" in partie
    assert "30 2 * * *" in partie and "-mtime +30" in partie and "AddDays(-30)" in partie
    assert "rsync" in partie and "robocopy" in partie and "schtasks /Create" in partie and "/SC DAILY" in partie


def test_installation_explique_jwt_secret_hsts_limites_et_metrics_token():
    doc = _lire("docs-projet/INSTALLATION.md")
    partie = doc[doc.index(". Production : écrans construits"):]
    for attendu in ("c'est le service `site`",
                    "Strict-Transport-Security",
                    "est obligatoire", "version de jeton", "8 heures", "DICTEE_LIMITE_DEMANDES",
                    "TRADUCTION_LIMITE_DEMANDES", "METRICS_TOKEN", "429"):
        assert attendu in partie, attendu
    # Gardés tels quels : le secret reste obligatoire et /metrics fermé.
    config = _lire("backend/app/core/config.py")
    assert "metrics_token: str = \"\"" in config and "access_token_minutes: int = 8 * 60" in config


def test_ecrans_gardent_le_nouveau_jeton_apres_un_changement_de_mot_de_passe():
    api = _lire("frontend/src/data/sprint3Api.ts")
    bloc = api[api.index("motDePasse:"): api.index("telephones:")]
    assert "tokenStore.remplacer(access_token)" in bloc
    http = _lire("frontend/src/data/http.ts")
    assert "remplacer: (token: string) => tokenStore.set(token, storage.get(TOKEN_KEY) !== null)" in http
