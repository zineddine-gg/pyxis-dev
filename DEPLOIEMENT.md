# Déploiement de CADM sur le serveur partagé de la faculté

Fiche courte pour l'équipe de l'infrastructure (suite 10, tâche 82). Le guide complet est
`docs-projet/INSTALLATION_SERVEUR_FAC.md`. Aucun mot de passe ici : ils se transmettent à part.

## Ports

| Service | Port | Écoute sur | Ouvert au réseau |
|---|---|---|---|
| Écran (site) | **8090** | 127.0.0.1 (Caddy le sert en HTTPS ; `FRONT_HOST=0.0.0.0` pour l'ouvrir en http) | non |
| API (FastAPI, uvicorn) | **8091** | 127.0.0.1 | non (passe par l'écran) |
| Service d'IA de l'équipe (à part) | 8004 | 127.0.0.1 | non |
| PostgreSQL | 5432 (celui du serveur) | 127.0.0.1 | non |
| Ollama (partagé, déjà installé) | 11434 | 127.0.0.1 | non |

Ports pris par l'équipe 01, à ne pas utiliser : 5173, 8080, 8000 (et MySQL 3306). Avant de lancer : `ss -tlnp`.
Si 8090 ou 8091 est pris : `FRONT_PORT=… API_PORT=… deploiement/demarrer_sans_nginx.sh`, et mettre la même adresse
dans `CORS_ORIGINS`.

## Dépôt et branche

`zineddine-gg/pyxis-dev`, branche livrée : `deploiement-2112` (tout allumé ; ordre des étapes : `DEPLOIEMENT_DEMAIN.md`).

## Dépendances

| Outil | Version | Vérifier |
|---|---|---|
| Python | 3.12, avec `python3.12-venv` | `python3.12 --version` |
| Node.js | 22 ou plus récent | `node -v` |
| PostgreSQL | 16 (serveur et `psql`) | `psql --version` |
| git, curl | — | `git --version` |
| nginx | facultatif (sinon `demarrer_sans_nginx.sh`) | `nginx -v` |

Bibliothèques : `backend/requirements.txt` (pip, dans `backend/.venv`) et `frontend/package-lock.json` (`npm ci`).
Modèles d'IA : facultatifs, éteints par défaut ; l'application marche sans eux (règles à la place, marquées « sans IA »).

## Base de données

Base `cadm`, utilisateur `cadm` (PostgreSQL). Pas de MySQL : CADM ne touche pas au MySQL partagé.

```bash
sudo -u postgres createuser --pwprompt cadm
sudo -u postgres createdb --owner cadm cadm
```

Secours, seulement pour une démonstration, si PostgreSQL manque et qu'on ne peut pas l'installer :
`DATABASE_URL=sqlite:////home/UTILISATEUR/cadm-data/cadm.db` (essayé le 19/12 : données et plans chargés ;
`verifier_serveur.py` l'affiche en « ATTENTION »).

## Réglages à modifier (`backend/.env`, copié de `backend/.env.serveur.example`)

| Variable | Valeur sur le serveur |
|---|---|
| `DATABASE_URL` | `postgresql+psycopg://cadm:MOT_DE_PASSE@127.0.0.1:5432/cadm` |
| `JWT_SECRET` | `python3 -c "import secrets; print(secrets.token_hex(32))"` |
| `CORS_ORIGINS` | `["http://ADRESSE_SERVEUR:8090"]` (sans / à la fin) |
| `SEED_ADMIN_PASSWORD`, `DONNEES_MOT_DE_PASSE` | 10 caractères au moins, transmis à part |
| `UPLOAD_DIR` | un dossier où l'utilisateur du service peut écrire |
| `SEED_DEMO_DATA`, `DEMO_HORLOGE` | `false` |

L'écran : ne définir ni `VITE_DEMO_PASSWORD`, ni `VITE_ADMIN_PASSWORD`, ni `VITE_MODE_DEMO` (liste des comptes de
démonstration cachée). `VITE_API_URL` reste vide.

## Installer et lancer (sans sudo pour le lancement)

```bash
git clone https://github.com/zineddine-gg/pyxis-dev.git ~/cadm && cd ~/cadm && git checkout suite10-80-integration
cd backend && python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.serveur.example .env && chmod 600 .env        # puis remplir comme ci-dessus
.venv/bin/python scripts/donnees_serveur.py           # comptes, désignations, moyens (écrit ~/comptes_serveur.csv)
.venv/bin/python scripts/plan_serveur.py              # plans ORSEC en vigueur
.venv/bin/python scripts/verifier_serveur.py          # doit finir par « Conforme. »
cd ../frontend && npm ci
cd .. && deploiement/demarrer_sans_nginx.sh           # écran sur 8090, API sur 127.0.0.1:8091
```

Arrêter : `deploiement/demarrer_sans_nginx.sh arreter` (n'arrête que CADM). Journaux : `~/cadm-logs/`.
Avec nginx et systemd (plus solide) : `deploiement/nginx-cadm.conf` (port 8090) et `deploiement/cadm-api.service`
(port 8091), guide complet § 5 et § 6.

## Le déploiement est réussi quand

- `ss -tlnp` montre `127.0.0.1:8090` et `127.0.0.1:8091` (le site passe par Caddy, en HTTPS) ;
- `curl https://NOM_DU_SITE/api/health` répond `{"status":"ok"}` depuis une autre machine (et `http://ADRESSE_SERVEUR:8090` ne répond plus) ;
- depuis un autre appareil du réseau : la page s'ouvre, l'administrateur se connecte, un PCO voit ses alertes, un
  citoyen s'inscrit et envoie un signalement ;
- aucun `localhost` dans `CORS_ORIGINS` ; aucun mot de passe sur GitHub.

Essai complet fait le 19/12/2026 sur une machine neuve (PostgreSQL 16, Python 3.12, Node 22) : « Conforme. », site,
connexion, alertes du PCO, inscription et flux temps réel joignables depuis l'adresse réseau, API fermée au réseau.
