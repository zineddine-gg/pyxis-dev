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
- Pages légales (tâche 61) : avant d'ouvrir l'application au public, l'administrateur se connecte et remplit dans
  « Paramètres » le responsable du traitement, le contact pour les données, l'éditeur de l'application, le directeur
  de la publication, l'hébergeur et le numéro de déclaration à l'autorité nationale (loi 25-11 (texte consolidé), art. 12 à 14). Tant
  qu'un de ces champs est vide, les pages « Mentions légales », « Confidentialité », « Conditions d'utilisation » et
  « Cookies » l'affichent « à renseigner par l'administrateur » et `verifier_serveur.py` affiche « ATTENTION Pages
  légales » avec la liste des champs manquants.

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

Ne pas définir non plus `VITE_MODE_DEMO` (ou le laisser à `false`) : l'écran de connexion ne montre alors pas la liste
« Comptes de démonstration ». Elle n'apparaît que sur un poste de démonstration où `VITE_MODE_DEMO=true` (suite 10,
tâche 74).

```bash
sudo cp /opt/cadm/deploiement/nginx-cadm.conf /etc/nginx/sites-available/cadm
sudo ln -s /etc/nginx/sites-available/cadm /etc/nginx/sites-enabled/cadm
sudo nginx -t && sudo systemctl reload nginx
```

nginx sert `frontend/dist` sur le port **8090** et transmet `/api` au serveur Python (`127.0.0.1:8091`). Ports choisis
pour ne gêner aucune autre équipe du serveur partagé (équipe 01 : 5173, 8080 et 8000) ; liste complète dans le fichier DEPLOIEMENT.md à la racine du dépôt. HTTPS : poser le certificat de la
faculté dans ce fichier, puis décommenter la ligne `Strict-Transport-Security` et passer `HSTS=true` dans `.env`.

## 6. L'API

```bash
sudo cp /opt/cadm/deploiement/cadm-api.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now cadm-api
systemctl status cadm-api
journalctl -u cadm-api -f
```

uvicorn écoute sur `127.0.0.1:8091` seulement, derrière nginx, avec 2 processus (`--workers`). Après une mise à jour :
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

### Modèles : PC 6 Go / serveur 24 Go

Le chef de projet choisit et télécharge les modèles ; rien n'est téléchargé par l'application. Les tailles sont celles
des pages de téléchargement (Ollama, Hugging Face), pas des mesures : la mémoire vidéo réelle est un peu plus grande
(contexte, image) et se mesure avec `scripts/mesurer_modeles.py` (ci-dessous). Aucun gain de qualité n'a été mesuré
sur ces modèles plus gros : à vérifier sur le serveur avant de les garder.

| Fonction | Variable | PC 6 Go (actuel) | Serveur 24 Go (proposé) | Taille du téléchargement | Licence | Commande |
|---|---|---|---|---|---|---|
| Conseiller | `CONSEIL_MODEL` (service IA) | `qwen2.5:7b` (4,7 Go) | `qwen2.5:14b` | 9,0 Go | Apache 2.0 | `ollama pull qwen2.5:14b` |
| Assistant | `LLM_MODEL` (service de l'équipe) | `qwen2.5:3b` | `qwen2.5:14b` (le même que le conseiller : un seul modèle en mémoire) | 9,0 Go | Apache 2.0 (le 3B est sous licence Qwen) | même modèle |
| Analyse des photos | `VISION_MODEL` (service IA) | `qwen3-vl:4b-instruct` (≈ 3,3 Go) | `qwen3-vl:8b-instruct` | 6,2 Go | Apache 2.0 | `ollama pull qwen3-vl:8b-instruct` |
| Vecteurs de l'assistant | `EMBED_MODEL`, `EMBED_DIM` (service de l'équipe) | `bge-m3`, 1024 | `bge-m3` inchangé | - | MIT | aucune |
| Dictée : transcription | `DICTEE_MODELE_TURBO_DIR` | `modeles/whisper-large-v3-turbo` | `modeles/whisper-large-v3` | voir la page du modèle | MIT | `.venv/bin/python scripts/telecharger_modele_dictee.py large-v3` |
| Dictée : type de calcul | `DICTEE_TYPE_CALCUL_GPU` | `int8_float16` | `float16` (à essayer) | - | - | aucune |
| Dictée : langue (« Auto ») | `DICTEE_MODELE_PRECIS_DIR` | `modeles/whisper-small` | `whisper-small` inchangé | - | MIT | aucune |
| Traduction | `TRADUCTION_MODELE_DIR`, `TRADUCTION_MATERIEL` | `modeles/nllb-200-600m`, `cpu` | `modeles/nllb-200-3.3b`, `cuda` (ou `nllb-200-distilled-1.3b`) | 3,3 milliards de paramètres | CC-BY-NC 4.0 (non commercial) | `python scripts/preparer_modeles_langues.py traduction --nllb=facebook/nllb-200-3.3B` |
| Dictée kabyle | `DICTEE_MODELE_KAB_DIR` | `modeles/kabyle-nvidia` | inchangé (reste sur le processeur) | - | CC-BY-4.0 | aucune |
| Dictée darija algérienne | `DICTEE_MODELE_DARIJA_DIR` | absent (la darija n'est pas proposée) | `modeles/whisper-darija`, entraîné sur le serveur | environ 1,6 Go (turbo en float16) | MIT pour le modèle de départ ; les données gardent la leur | `scripts/entrainer_darija.py` (ci-dessous) |

Notes :

- `bge-m3` reste le modèle des vecteurs : en changer oblige à changer `EMBED_DIM` et à refaire toute l'indexation des
  documents de l'assistant (dépôt de l'équipe).
- `whisper-small` reste pour reconnaître la langue : sur les mêmes 90 enregistrements, il trouvait la bonne langue
  aussi souvent que turbo, en environ 3 fois moins de temps (mesure faite sur processeur, voir app/modules/dictee/service.py).
- La préparation de NLLB se fait dans un environnement à part (voir l'en-tête de `scripts/preparer_modeles_langues.py`).
- Tout ensemble (14b, vision 8b, bge-m3, Whisper large-v3, NLLB 3.3B) approche les 24 Go : Ollama libère un modèle
  après `CONSEIL_KEEP_ALIVE` et `VISION_KEEP_ALIVE`, l'API après `MODELES_INACTIVITE_MINUTES`. Mesurer avant de
  tout garder.
- Les variables du service de l'équipe et le correctif à y reporter sont dans `taches/patch_modeles_serveur.md`.

Mesure sur le serveur (à lancer par le chef de projet, modèles déjà téléchargés ; un modèle absent est dit « absent ») :

```bash
cd /opt/cadm/backend
.venv/bin/python scripts/mesurer_modeles.py --ollama qwen2.5:7b --ollama qwen2.5:14b \
  --vision qwen3-vl:4b-instruct --vision qwen3-vl:8b-instruct
.venv/bin/python scripts/mesurer_modeles.py --audio /chemin/essai.wav \
  --whisper modeles/whisper-large-v3-turbo --whisper modeles/whisper-large-v3 \
  --nllb modeles/nllb-200-600m --nllb modeles/nllb-200-3.3b --materiel cuda
nvidia-smi    # mémoire de la carte, modèles chargés
```

### Dictée en darija algérienne : entraînement (tâche 62)

La dictée propose « DZ » (darija algérienne) seulement quand `DICTEE_MODELE_DARIJA_DIR` contient un modèle complet
(`model.bin`). Sans lui, rien ne change pour les utilisateurs ; un envoi en darija venu d'un ancien écran est
transcrit comme de l'arabe. « Auto » ne reconnaît jamais la darija seule : l'agent la choisit.

1. **Les données, hors du dépôt.** Des voix sont des données personnelles (loi 25-11) : un consentement écrit de
   chaque personne enregistrée, pour cet usage, avant tout enregistrement ; un code par personne, jamais son nom ; le
   dossier reste sur le serveur, lisible par `cadm` seulement. Le script refuse un dossier placé dans le dépôt.

   ```text
   /srv/cadm-darija/
     transcriptions.csv      fichier,texte,locuteur   (UTF-8 ; colonne « partie » facultative)
     audio/0001.wav ...      30 secondes au plus chacun
   ```

   Le texte est écrit en lettres arabes, comme on le dit (mots français en lettres latines). Le format complet est en
   tête de `backend/scripts/entrainer_darija.py`.

2. **Un environnement à part** (torch et transformers ne vont pas dans celui de l'API) :

   ```bash
   cd /opt/cadm/backend
   python3 -m venv /opt/cadm/venv-darija
   /opt/cadm/venv-darija/bin/pip install -r requirements.txt -r requirements-dictee.txt -r requirements-entrainement-darija.txt
   ```

3. **Contrôler les données** (fichiers, durées, découpage entraînement / évaluation par locuteur) :

   ```bash
   /opt/cadm/venv-darija/bin/python scripts/entrainer_darija.py verifier --donnees /srv/cadm-darija
   ```

4. **Répétition générale** (quelques minutes, vérifie la carte et la conversion ; modèle sans valeur, à ne pas
   installer) :

   ```bash
   /opt/cadm/venv-darija/bin/python scripts/entrainer_darija.py entrainer --donnees /srv/cadm-darija --essai 32 --sortie /tmp/darija-essai
   ```

5. **Entraînement** (plusieurs heures selon le nombre d'heures d'audio ; lancer dans `tmux` pour pouvoir se
   déconnecter). Le WER du modèle de départ et celui du modèle affiné s'affichent à la fin :

   ```bash
   /opt/cadm/venv-darija/bin/python scripts/entrainer_darija.py entrainer --donnees /srv/cadm-darija
   ```

   Manque de mémoire de la carte : `--lot 4 --accumulation 4`, ou `--geler-encodeur`. Arrêter Ollama et l'API pendant
   l'entraînement libère la carte (`sudo systemctl stop cadm-api ollama`).

6. **Installer et mesurer.** Le modèle est écrit dans `backend/modeles/whisper-darija` ; dans `backend/.env` :
   `DICTEE_MODELE_DARIJA_DIR=modeles/whisper-darija`, puis :

   ```bash
   sudo systemctl restart cadm-api
   .venv/bin/python scripts/entrainer_darija.py evaluer --donnees /srv/cadm-darija --modele modeles/whisper-darija
   .venv/bin/python scripts/verifier_serveur.py
   ```

   `evaluer` mesure le modèle comme la dictée l'utilise. Garder le modèle seulement si son WER est nettement plus bas
   que celui du modèle de départ (affiché à l'étape 5). `entrainement_darija.json`, dans le dossier du modèle, garde
   le modèle de départ, les heures d'audio et les deux WER, pour le rapport.

Le script affiche, pour chaque modèle, le temps du premier appel (chargement compris), le temps des appels suivants
et la mémoire de la carte, en tableau Markdown à recopier dans le rapport.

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
- Ouvrir le port 8091 (API) ou 11434 (Ollama) vers l'extérieur : seul nginx (8090) est ouvert, l'API et Ollama
  écoutent sur `127.0.0.1`.
- Copier `.env` dans le dépôt, un message ou une capture : il contient les mots de passe et la clé.
- Lancer `donnees_serveur.py` sur une base en service : il refuse, et ce refus est voulu.
