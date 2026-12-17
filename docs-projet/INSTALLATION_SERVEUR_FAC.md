# Installation sur le serveur de la faculté (sans Docker)

Suite 8, tâche 58. Serveur Linux de la faculté (carte NVIDIA RTX A5000 24 Go, 512 Go de mémoire). À suivre dans
l'ordre. Au bout : une base propre et complète (216 comptes fictifs, 208 désignations, aucune activité), le plan ORSEC
du S2 2026 de la commune d'El Kseur et de la wilaya de Béjaïa approuvé, visé, signé et en vigueur.

Emplacements retenus (choix de l'application, modifiables) :

| Quoi | Où |
|---|---|
| Code | `/opt/cadm` (utilisateur système `cadm`) |
| Fichiers déposés (photos, scans, cachets) | `/var/lib/cadm/uploads` |
| Journaux d'accès | `/var/log/cadm` |
| Sauvegardes | `/var/backups/cadm` |
| Modèles de dictée et de traduction | `/opt/cadm/backend/modeles` |

## 1. Prérequis

- Python 3.12 (avec `python3.12-venv`), Node 22 ou plus récent (la CI utilise Node 24), git, nginx, PostgreSQL 16
  (avec `pg_dump`, `pg_restore` et `psql` de la même version : la sauvegarde s'en sert).
- Pilote NVIDIA, CUDA 12 et cuDNN 9 seulement pour la dictée sur la carte (`requirements-dictee-gpu.txt`) et pour
  Ollama (§ 7).

```bash
sudo useradd --system --create-home --shell /bin/bash cadm
sudo mkdir -p /opt/cadm /var/lib/cadm/uploads /var/log/cadm/acces /var/backups/cadm
sudo chown -R cadm:cadm /opt/cadm /var/lib/cadm /var/log/cadm /var/backups/cadm
```

## 2. Récupérer le code

Le dépôt est privé. Deux façons, au choix, sous l'utilisateur `cadm` (`sudo -iu cadm`) :

- **Clé de déploiement** (lecture seule, conseillée) : `ssh-keygen -t ed25519 -f ~/.ssh/id_cadm -N ""`, coller
  `~/.ssh/id_cadm.pub` dans GitHub (dépôt, Settings, Deploy keys, sans droit d'écriture), puis
  `GIT_SSH_COMMAND="ssh -i ~/.ssh/id_cadm" git clone git@github.com:zineddine-gg/pyxis-dev.git /opt/cadm`.
- **Jeton personnel** (fine-grained, lecture seule du contenu de ce dépôt) :
  `git clone https://github.com/zineddine-gg/pyxis-dev.git /opt/cadm`, et le jeton comme mot de passe quand git le
  demande. Ne jamais écrire le jeton dans l'adresse ni dans un fichier.

Puis `cd /opt/cadm && git checkout <branche livrée>`. Les §§ 2 à 5 se font sous l'utilisateur `cadm`, sauf les
lignes qui commencent par `sudo`.

```bash
cd /opt/cadm/backend
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/pip install -r requirements-dictee.txt        # dictée et traduction (facultatif, § 7)
.venv/bin/pip install -r requirements-dictee-gpu.txt    # dictée sur la carte NVIDIA (facultatif, § 7)
```

## 3. Le fichier `.env`

```bash
cd /opt/cadm/backend
cp .env.serveur.example .env
chmod 600 .env
python3 -c "import secrets; print(secrets.token_hex(32))"   # à coller dans JWT_SECRET
```

À remplir : `DATABASE_URL` (mot de passe de la base), `JWT_SECRET`, `CORS_ORIGINS` (adresse du serveur, par exemple
`["https://cadm.univ-bejaia.dz"]`), `SEED_ADMIN_PASSWORD` et `DONNEES_MOT_DE_PASSE` (10 caractères au moins). Garder
`SEED_DEMO_DATA=false` et `DEMO_HORLOGE=false`. Chaque variable est commentée dans `.env.serveur.example`.

## 4. La base, puis les données, puis la vérification

```bash
sudo -u postgres createuser --pwprompt cadm
sudo -u postgres createdb --owner cadm cadm
cd /opt/cadm/backend
.venv/bin/python scripts/donnees_serveur.py      # écrit ~/comptes_serveur.csv
.venv/bin/python scripts/plan_serveur.py
.venv/bin/python scripts/donnees_serveur.py --verifier
.venv/bin/python scripts/verifier_serveur.py
```

- `donnees_serveur.py` crée les tables, l'administrateur, les comptes, les désignations et les moyens par l'API de
  l'application. Il refuse une base qui a déjà de l'activité. `comptes_serveur.csv` (adresse, rôle, module,
  territoire, fonction) ne contient aucun mot de passe ; il est écrit dans le dossier personnel de `cadm`, hors du dépôt.
- `plan_serveur.py` porte le plan du semestre jusqu'à « en vigueur » (cachets et signatures fictifs « SPÉCIMEN »).
  Relancé, il ne refait rien. Le plan garde ces images fictives : l'application en fait une copie figée au moment de
  chaque acte. Les vrais cachets et signatures, déposés ensuite par chaque signataire dans « Mon profil », servent aux
  actes suivants.
- `verifier_serveur.py` lit `.env` et répond « Conforme. » ou la liste des échecs. Il refuse une clé secrète d'exemple
  ou trop courte. Un service d'IA absent est affiché « ÉTEINT », sans erreur.

Tous les comptes ont `DONNEES_MOT_DE_PASSE` comme mot de passe de départ : chaque titulaire le change dans « Mon
profil ». Retirer ensuite `DONNEES_MOT_DE_PASSE` de `.env`.

## 5. L'écran

```bash
cd /opt/cadm/frontend
npm ci
npm run build                     # produit frontend/dist
```

`VITE_API_URL` reste vide : l'écran appelle `/api` sur la même adresse. Ne jamais définir `VITE_DEMO_PASSWORD` ni
`VITE_ADMIN_PASSWORD` pour ce serveur (ils seraient écrits dans le code envoyé aux navigateurs).

```bash
sudo cp /opt/cadm/deploiement/nginx-cadm.conf /etc/nginx/sites-available/cadm
sudo ln -s /etc/nginx/sites-available/cadm /etc/nginx/sites-enabled/cadm
sudo nginx -t && sudo systemctl reload nginx
```

nginx sert `frontend/dist` et transmet `/api` au serveur Python (`127.0.0.1:8000`). HTTPS : poser le certificat de la
faculté dans ce fichier, puis décommenter la ligne `Strict-Transport-Security` et passer `HSTS=true` dans `.env`.

## 6. L'API

```bash
sudo cp /opt/cadm/deploiement/cadm-api.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now cadm-api
systemctl status cadm-api
journalctl -u cadm-api -f
```

uvicorn écoute sur `127.0.0.1:8000` seulement, derrière nginx, avec 2 processus (`--workers`). Après une mise à jour :
`git pull`, `pip install -r requirements.txt`, `npm ci && npm run build`, `sudo systemctl restart cadm-api`.

## 7. Services d'IA

L'application marche sans eux : connexion, désignations, rédaction du plan, commission, approbation, signalements,
évacuations, notifications. Sans eux, seules ces fonctions sont absentes : dictée, traduction, analyse des photos,
proposition de moyens, conseiller, assistant, brouillons de rapports.

- **Dans ce dépôt, dans le même processus que l'API** : dictée (Whisper) et traduction (NLLB). Les modèles sont des
  dossiers sous `backend/modeles`, désignés par `DICTEE_MODELE_*_DIR` et `TRADUCTION_MODELE_DIR`. Préparation :
  `scripts/telecharger_modele_dictee.py` et `scripts/preparer_modeles_langues.py`. `DICTEE_MATERIEL=auto` utilise la
  carte NVIDIA si elle marche, sinon le processeur.
- **Service d'IA de l'équipe** (assistant, analyse des photos, conseiller ; dépôt de l'équipe) : il tourne à part,
  sur `127.0.0.1:8004`, et parle à Ollama (`OLLAMA_HOST`, par défaut `http://127.0.0.1:11434`) qui utilise la carte.
  Brancher l'API dessus avec `AI_SERVICE_URL=http://127.0.0.1:8004`, puis passer à `true` ce qui marche :
  `ANALYSE_PHOTO_ACTIVE`, `PROPOSITION_IA_ACTIVE`, `CONSEIL_IA_ACTIVE`.
- **Ollama** : installé et lancé à part (service systemd fourni par Ollama), en écoute sur `127.0.0.1` seulement. Les
  modèles (`LLM_MODEL`, `EMBED_MODEL`, `VISION_MODEL`, `CONSEIL_MODEL`) sont choisis et téléchargés par le chef de
  projet avec `ollama pull`.

Après chaque changement : `sudo systemctl restart cadm-api`, puis `scripts/verifier_serveur.py`.

## 8. Sauvegarde et restauration

```bash
sudo crontab -u cadm -e
# ajouter :
30 2 * * * /opt/cadm/deploiement/sauvegarde-cadm.sh >> /var/log/cadm/sauvegarde.log 2>&1
```

Chaque nuit, `scripts/sauvegarde.py` sauvegarde la base et `/var/lib/cadm/uploads` dans `/var/backups/cadm`. Les
sauvegardes de plus de 30 jours sont supprimées. Copier ce dossier hors du serveur.

Restaurer (API arrêtée) :

```bash
sudo systemctl stop cadm-api
sudo -iu cadm
cd /opt/cadm/backend
export DATABASE_URL="$(grep '^DATABASE_URL=' .env | cut -d= -f2-)"
.venv/bin/python scripts/sauvegarde.py restaurer /var/backups/cadm/cadm-AAAAMMJJ-HHMMSS --oui --fichiers /var/lib/cadm/uploads
.venv/bin/python scripts/verifier_serveur.py
exit
sudo systemctl start cadm-api
```

## 9. À ne pas faire

- Mettre de vraies données personnelles (noms, numéros, adresses) avant l'accord de la faculté : le jeu installé est
  fictif.
- Activer les SMS (`SMS_GATE_ACTIF=true`) sans téléphone passerelle sur le même réseau que le serveur. Ils restent
  éteints par défaut.
- Ouvrir le port 8000 (API) ou 11434 (Ollama) vers l'extérieur : seul nginx (80/443) est ouvert, l'API et Ollama
  écoutent sur `127.0.0.1`.
- Copier `.env` dans le dépôt, un message ou une capture : il contient les mots de passe et la clé.
- Lancer `donnees_serveur.py` sur une base en service : il refuse, et ce refus est voulu.
