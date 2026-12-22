# Installation de CADM avec Docker Compose

Suite 3, tâche 22. Ce document décrit l'installation du serveur local (base PostgreSQL, serveur, écrans), les profils
facultatifs, la sauvegarde et la restauration. Les choix décrits ici sont des **choix de l'application** : aucun texte
réglementaire n'impose une façon d'installer ou de sauvegarder le serveur.

## 1. Ce qu'il faut sur la machine

- Docker Engine avec le greffon `docker compose` (version 2).
- `openssl` (ou tout autre moyen de tirer une clé au hasard).

## 2. Préparer le fichier `.env`

```bash
cp .env.example .env
openssl rand -hex 32     # à copier dans SECRET_KEY
openssl rand -hex 16     # à copier dans POSTGRES_PASSWORD
```

Toutes les valeurs de `.env.example` sont **fausses** : elles montrent seulement le format. Remplacez au moins :

| Variable | À mettre |
|---|---|
| `SECRET_KEY` | une clé d'au moins 32 octets tirée au hasard (signe les jetons de connexion) |
| `POSTGRES_PASSWORD` | un mot de passe tiré au hasard |
| `DEMO_PASSWORD`, `SEED_ADMIN_PASSWORD` | vos propres mots de passe ; sans `DEMO_PASSWORD`, aucun compte de démonstration n'est créé |
| `PGADMIN_EMAIL`, `PGADMIN_PASSWORD` | seulement si vous utilisez pgAdmin (profil « outils ») |

Le fichier `.env` reste sur la machine : il est ignoré par git et ne doit jamais être partagé.

## 3. Démarrer les services par défaut

```bash
docker compose up -d --build --wait
docker compose ps
```

Par défaut, quatre services démarrent :

| Service | Rôle | Adresse sur la machine |
|---|---|---|
| `db` | PostgreSQL 16 avec PostGIS | non publiée (hôte `db` dans le réseau Compose) |
| `redis` | cache et file de messages | non publiée |
| `backend` | serveur (API FastAPI) | http://localhost:8001 (documentation : `/docs`, vivacité : `/api/health`) |
| `frontend` | écrans (Vite) | http://localhost:8080 (port changeable avec `FRONTEND_PORT`) |

Vérification rapide :

```bash
curl -fsS http://localhost:8001/api/health
curl -fsS http://localhost:8080/api/health    # les écrans relaient /api vers le serveur
```

Au premier démarrage, le serveur crée les tables et les données de référence. Il n'y a pas d'Alembic : les colonnes
ajoutées après coup sont créées au démarrage (`_ADDED_COLUMNS` dans `backend/app/core/database.py`), et les colonnes
élargies sont agrandies (`_WIDENED_COLUMNS`, voir § 7).

## 4. Profils facultatifs (désactivés par défaut)

| Profil | Services | Commande |
|---|---|---|
| `ia` | `ollama`, `ai-db`, `ai-service` | `docker compose --profile ia up -d` |
| `ia-outils` | `ingest`, `ollama-pull` (tâches ponctuelles) | `docker compose --profile ia-outils run --rm ingest` |
| `outils` | `pgadmin`, `sauvegarde` | `docker compose --profile outils up -d pgadmin` |
| `production` | `frontend-production` (écrans construits, nginx, HSTS) | voir § 11 |

L'IA n'est ni démarrée ni nécessaire par défaut : le serveur et les écrans fonctionnent sans elle. Ce lot ne modifie
pas l'IA ; le dossier `ai-service/` attendu par le profil `ia` n'est pas dans ce dépôt (voir le rapport de la tâche).

## 5. Sauvegarder

Le script `backend/scripts/sauvegarde.py` sauvegarde la base **et** les fichiers déposés (photos des signalements,
scans signés). Avec Docker, il tourne dans le conteneur `sauvegarde`, qui contient `pg_dump` 16 (même version que
le serveur) :

```bash
docker compose --profile outils run --rm sauvegarde sauvegarder
```

La sauvegarde est écrite dans `./sauvegardes/cadm-AAAAMMJJ-HHMMSS/` :

- `base.dump` : la base (format personnalisé de `pg_dump`, sans propriétaire ni droits) ;
- `fichiers.tar.gz` : le contenu du volume des fichiers déposés ;
- `manifeste.json` : date, type de base, empreinte SHA-256 de chaque fichier et nombre de lignes de chaque table.

Le mot de passe de la base passe par l'environnement (`PGPASSWORD`), jamais par la ligne de commande. Copiez le
dossier `sauvegardes/` hors de la machine : une sauvegarde gardée sur le même disque ne protège pas d'une panne de
ce disque. La fréquence et la durée de conservation sont à décider (voir le rapport).

### Exemple de planification (suite 4, tâche 29)

Rien n'est imposé : l'exemple ci-dessous est un **choix de l'application** (une sauvegarde par jour, conservation
30 jours, copie hors de la machine). Adaptez l'heure, la durée et la destination de la copie. Le dossier du projet
est noté `/opt/cadm` (Linux) ou `C:\cadm` (Windows).

**Linux (cron)** : `crontab -e`, puis une ligne par tâche :

```cron
# 02 h 30 : sauvegarde de la base et des fichiers déposés
30 2 * * * cd /opt/cadm && docker compose --profile outils run --rm sauvegarde sauvegarder >> sauvegardes/journal.txt 2>&1
# 03 h 30 : suppression des sauvegardes de plus de 30 jours (dossiers cadm-AAAAMMJJ-HHMMSS seulement)
30 3 * * * find /opt/cadm/sauvegardes -maxdepth 1 -type d -name 'cadm-*' -mtime +30 -exec rm -rf {} +
# 04 h 00 : copie hors de la machine (ici vers un autre serveur par rsync ; un disque externe ou un partage réseau
# conviennent aussi)
0 4 * * * rsync -a /opt/cadm/sauvegardes/ sauvegarde@autre-serveur:/srv/cadm-sauvegardes/
```

**Windows (Planificateur de tâches)** : un fichier `C:\cadm\sauvegarde-quotidienne.cmd` :

```bat
cd /d C:\cadm
docker compose --profile outils run --rm sauvegarde sauvegarder >> sauvegardes\journal.txt 2>&1
powershell -NoProfile -Command "Get-ChildItem sauvegardes -Directory -Filter 'cadm-*' | Where-Object LastWriteTime -lt (Get-Date).AddDays(-30) | Remove-Item -Recurse -Force"
robocopy sauvegardes \\autre-poste\cadm-sauvegardes /E /R:2 /W:30
```

puis, dans une invite de commandes ouverte en administrateur :

```bat
schtasks /Create /TN "CADM sauvegarde" /TR "C:\cadm\sauvegarde-quotidienne.cmd" /SC DAILY /ST 02:30
```

Vérifiez de temps en temps qu'une sauvegarde récente se restaure (§ 6) : une sauvegarde jamais essayée n'est pas une
garantie. La copie hors de la machine garde les mêmes protections que l'original (accès réservé) : elle contient des
données personnelles.

## 6. Restaurer

La restauration **remplace** la base et les fichiers. Arrêtez d'abord le serveur pour qu'aucune écriture n'arrive
pendant l'opération :

```bash
docker compose stop backend
docker compose --profile outils run --rm sauvegarde restaurer /sauvegardes/cadm-AAAAMMJJ-HHMMSS --oui
docker compose start backend
```

Le script :

1. vérifie les empreintes du manifeste ; si un fichier est abîmé ou modifié, rien n'est touché ;
2. refuse si le type de base diffère (sauvegarde PostgreSQL vers une base SQLite, ou l'inverse) ;
3. refuse sans `--oui` ;
4. restaure la base (`pg_restore --clean --if-exists --single-transaction` : tout ou rien) et les fichiers ;
5. recompte les lignes de chaque table et les compare au manifeste : code de sortie 0 si tout concorde, 1 sinon
   (les écarts sont affichés), 2 en cas d'erreur.

## 7. Sans Docker (SQLite ou PostgreSQL local)

Le même script fonctionne sans Docker, avec la bibliothèque standard de Python :

```bash
cd backend
# SQLite (arrêter le serveur avant de restaurer)
python scripts/sauvegarde.py sauvegarder --base sqlite:///./cadm.db --fichiers uploads
python scripts/sauvegarde.py restaurer sauvegardes/cadm-AAAAMMJJ-HHMMSS --oui --base sqlite:///./cadm.db --fichiers uploads

# PostgreSQL : pg_dump, pg_restore et psql de la même version majeure que le serveur
export DATABASE_URL=postgresql+psycopg://cadm:MOT_DE_PASSE@localhost:5432/cadm
python scripts/sauvegarde.py sauvegarder --fichiers uploads
```

Sans `--base`, la base est lue dans `DATABASE_URL`, sinon dans les variables `POSTGRES_*`. Sans `--fichiers`, le
dossier est `UPLOAD_DIR` ; `--fichiers aucun` ne sauvegarde que la base.

## 8. Essais de restauration dans la CI

Deux jobs de `.github/workflows/ci.yml` font l'essai à chaque exécution :

- **sauvegarde** : sur un vrai PostgreSQL 16, crée la base de l'application, la sauvegarde, la modifie, la restaure
  et vérifie qu'elle est revenue à l'identique (et la même chose sur SQLite) ; un essai sauté fait échouer le job ;
- **docker** : `cp .env.example .env` avec des secrets tirés au hasard, `docker compose up --build --wait`,
  vérification du serveur et des écrans, sauvegarde par le conteneur `sauvegarde`, ajout d'une ligne, restauration
  serveur arrêté, vérification que la ligne a disparu et que le serveur redémarre.

L'essai PostgreSQL a trouvé un défaut à l'installation sur une base neuve : le libellé d'une permission (210
caractères) dépassait la colonne `permissions.libelle` (160). La colonne passe à 255 ; sur une base existante, elle
est élargie au démarrage (`_WIDENED_COLUMNS`).

## 9. Problèmes fréquents

| Symptôme | Cause | Solution |
|---|---|---|
| `définir SECRET_KEY dans .env` | variable absente | la renseigner (§ 2) |
| le serveur refuse de démarrer à cause du secret (contrôle ajouté par la tâche 21) | valeur d’exemple ou trop courte | `openssl rand -hex 32` |
| `password authentication failed` | volume `db_data` créé avec un autre mot de passe | remettre l'ancien mot de passe, ou `docker compose down -v` (efface les données) |
| `Sauvegarde abîmée ou modifiée` | un fichier de la sauvegarde ne correspond plus au manifeste | prendre une autre sauvegarde ; rien n'a été restauré |
| `pg_dump: server version mismatch` | outils PostgreSQL d'une autre version | utiliser le conteneur `sauvegarde` |

## 10. Données personnelles (loi 25-11, suite 4, tâche 27)

- **Notice « Confidentialité ».** Le responsable du traitement et le contact se règlent dans l'espace administrateur,
  page **Paramètres** (section « Données personnelles »). Tant qu'ils sont vides, la notice affiche « à renseigner par
  l'administrateur ». À renseigner avant la mise en service.
- **Durées de conservation** (même page ; valeurs par défaut, choix de l'application) : signalements maîtrisés, clos
  ou rejetés 24 mois après la fin de l'intervention (ou après l'envoi s'il n'y en a pas eu), comptes citoyens sans connexion 36 mois, journal des actions 60 mois, adresses IP du journal d'accès
  30 jours. La purge tourne au plus une fois par heure dans la boucle des tâches du serveur (`app/tasks.py`), et
  dans Celery beat si un worker est lancé (`app/worker.py`, tâche `cadm.purger_donnees`). Ce qui sert à un plan ORSEC
  non levé n'est jamais effacé. Pour la lancer à la main : `python -m app.tasks`.
- **Journal d'accès (adresses IP).** Par défaut, uvicorn écrit les accès sur la sortie standard : leur durée de
  conservation dépend alors de l'hébergement (journaux Docker). Pour que l'application applique elle-même la durée,
  définir `JOURNAL_ACCES_DOSSIER` (par exemple `/app/journaux`, sur un volume) : un fichier `cadm-acces.log` par jour
  y est écrit et les fichiers plus anciens que la durée réglée sont supprimés. Avec Docker, limiter aussi les journaux
  du conteneur, par exemple dans `docker-compose.yml` :

  ```yaml
  logging:
    driver: json-file
    options: { max-size: "10m", max-file: "3" }
  ```
- **Démarches hors application** (loi 25-11 (texte consolidé), art. 12 à 14 et 39) : déclaration préalable à l'autorité nationale et
  contrat avec l'hébergeur, à faire par le responsable du traitement.
## 11. Production : écrans construits, HTTPS et secrets (suite 4, tâche 29)

### Profil « production »

Le service `frontend` par défaut sert les écrans avec Vite, en mode développement. Pour un serveur en service, le
profil `production` construit les écrans une fois (`npm run build`) et les sert avec nginx
(`frontend/Dockerfile.production`, configuration `frontend/nginx.production.conf`) :

```bash
docker compose --profile production up -d --build db redis backend frontend-production
```

Nommez les services : sinon le `frontend` de développement démarre aussi. Redis reste démarré, comme par défaut.
nginx publie le port 80 (changeable avec `PRODUCTION_HTTP_PORT`), transmet `/api` au serveur sans tampon (flux
temps réel des notifications) et renvoie `index.html` pour les adresses des écrans.

### HTTPS et HSTS

nginx pose l'en-tête `Strict-Transport-Security` (HSTS, un an, sous-domaines compris) sur toutes les réponses. Le
navigateur n'en tient compte qu'en HTTPS : installez le certificat de l'établissement devant ce nginx (répartiteur,
pare-feu) ou dans `nginx.production.conf` (bloc `listen 443 ssl` avec `ssl_certificate` et `ssl_certificate_key`).
Une fois HSTS reçu en HTTPS, le navigateur refuse le HTTP simple pendant un an pour ce nom : ne servez le profil
`production` sous un nom définitif qu'une fois HTTPS en place. Si le serveur Python est publié seul en HTTPS (sans
ce nginx), mettez `HSTS=true` dans `.env`.

### Jetons de connexion

- **`JWT_SECRET` (ou `SECRET_KEY` avec Docker) est obligatoire.** Il signe les jetons de connexion : qui le connaît
  peut fabriquer un jeton pour n'importe quel compte. Le serveur refuse de démarrer avec une valeur d'exemple ou un
  secret de moins de 32 caractères (tâche 21). Changer ce secret déconnecte tout le monde.
- Un jeton dure 8 heures (`ACCESS_TOKEN_MINUTES=480`). Depuis la suite 4, chaque compte a une **version de jeton** :
  un changement de mot de passe par la personne, une réinitialisation par l'administrateur ou un bannissement la font
  monter, et les jetons déjà donnés sont refusés aussitôt (401, « reconnectez-vous »). La personne qui change son
  propre mot de passe reçoit un nouveau jeton et reste connectée sur l'appareil utilisé.

### Limite d'usage de la dictée et de la traduction

La dictée et la traduction calculent sur le serveur (plusieurs secondes par demande). Chaque compte a une limite,
réglable dans `.env` (choix de l'application) : `DICTEE_LIMITE_DEMANDES=40` et `TRADUCTION_LIMITE_DEMANDES=30` par
`USAGE_FENETRE_MINUTES=1` minute ; au-delà, réponse 429 (« Trop de demandes en peu de temps »). `0` enlève la limite.
Les compteurs sont tenus par chaque processus du serveur : avec plusieurs processus, la limite vaut par processus.

### `/metrics`

`/metrics` (mesures du serveur pour Prometheus) reste fermé : il est ouvert à l'administrateur connecté, ou au
collecteur qui présente `METRICS_TOKEN` (`Authorization: Bearer <METRICS_TOKEN>`). Laissez `METRICS_TOKEN` vide si
aucun collecteur n'est installé. Sinon, tirez-le au hasard (`openssl rand -hex 32`) et ne le donnez qu'au collecteur :
les mesures révèlent l'activité du serveur (nombre de demandes, routes appelées).
## 12. Plusieurs processus et connexions à la base (suite 4, tâche 30)

Réglages facultatifs du serveur, dans `.env` (Docker Compose les passe au service `backend`) ; les valeurs par défaut
conviennent à une installation simple. Choix de l'application, mesurés dans `docs-projet/TESTS_DE_CHARGE.md`.

| Variable | Défaut | Rôle |
|---|---:|---|
| `WEB_CONCURRENCY` | 1 | nombre de processus `uvicorn` (par exemple un par processeur) |
| `DB_POOL_SIZE` | 10 | connexions à PostgreSQL gardées par processus |
| `DB_MAX_OVERFLOW` | 10 | connexions de plus en pointe, par processus |
| `DB_POOL_TIMEOUT` | 10 | secondes d'attente au plus pour obtenir une connexion (erreur ensuite, au lieu de bloquer) |

- Garder `WEB_CONCURRENCY × (DB_POOL_SIZE + DB_MAX_OVERFLOW)` sous la limite `max_connections` de PostgreSQL (100
  par défaut), en laissant de la place pour les sauvegardes et pgAdmin.
- Avec plusieurs processus, un seul à la fois prépare la base au démarrage, et les tâches de fond (relances,
  rappels, bascule du semestre) ne tournent que dans un seul processus (verrous de PostgreSQL) ; si ce processus
  s'arrête, un autre les reprend au tour suivant.
- Les limites comptées en mémoire sont comptées **par processus** : flux temps réel ouverts par compte (5) et
  connexions ratées (tâche 21). Avec 4 processus, un compte peut ainsi ouvrir jusqu'à 20 flux. Rester à 1 processus
  si ces limites doivent être exactes.
- Avec SQLite, rester à 1 processus.

## 13. SMS par un téléphone Android en réseau local (SMS Gate, suite 6)

CADM peut doubler deux notifications d'un SMS envoyé par un téléphone Android et sa carte SIM, avec
l'application open source « SMS Gateway for Android » (SMS Gate, https://docs.sms-gate.app/), en mode **serveur
local** : le serveur CADM appelle le téléphone sur le réseau local, aucun message ne passe par un service cloud.
Le SMS passe ensuite par l'opérateur mobile de la carte SIM (Mobilis, Djezzy ou Ooredoo). Désactivé par défaut.

Par défaut, deux cas seulement :
- **le PCF apprend qu'un plan ORSEC est déclenché** (événement `PLAN_DECLENCHE`, rôle `directeur_module`) ;
- **les citoyens du territoire reçoivent les consignes du plan** (événement `CONSIGNES`, rôle `citoyen`) : le texte
  est celui du type de catastrophe, que l'administrateur règle dans Modules > Types. Un exercice n'est jamais envoyé
  aux citoyens.

1. Sur le téléphone : installer l'application, autoriser l'envoi des SMS, activer « Local Server » puis « Start
   Service ». L'application affiche l'adresse du téléphone (port 8080 par défaut), un identifiant et un mot de passe.
   Désactiver l'optimisation de la batterie pour l'application, et donner au téléphone une adresse fixe sur le
   réseau (réservation dans la box ou le routeur).
2. Le serveur CADM et le téléphone doivent être sur le même réseau local.
3. Dans `.env` :

| Variable | Défaut | Rôle |
|---|---|---|
| `SMS_GATE_ACTIF` | false | true pour envoyer les SMS |
| `SMS_GATE_URL` | (vide) | adresse affichée par l'application, par exemple `http://192.168.1.50:8080` |
| `SMS_GATE_UTILISATEUR` | (vide) | identifiant affiché par l'application |
| `SMS_GATE_MOT_DE_PASSE` | (vide) | mot de passe affiché par l'application (jamais dans le code) |
| `SMS_GATE_SIM` | (vide) | carte SIM à utiliser (1 à 3) ; vide : celle de l'application |
| `SMS_GATE_EVENEMENTS` | `["PLAN_DECLENCHE","CONSIGNES"]` | événements doublés d'un SMS, liste JSON ; ajouter `"EVACUATION_CITOYENS"` et `"EVACUATION_CITOYENS_LEVEE"` pour annoncer aussi une évacuation et sa fin aux habitants |
| `SMS_GATE_ROLES` | `["directeur_module","citoyen"]` | rôles des destinataires qui reçoivent le SMS, liste JSON |
| `SMS_GATE_NUMEROS` | `[]` | liste blanche facultative : si elle n'est pas vide, seuls ces numéros reçoivent un SMS, par exemple `'["+213555000000"]'` (conseillé pour une démonstration) |
| `SMS_GATE_ESSAIS_MAX` | 5 | essais au plus (un par tour des tâches de fond, chaque `INTERVALLE_TACHES_SECONDES`) |
| `SMS_GATE_VALIDITE_MINUTES` | 60 | un SMS plus ancien n'est plus envoyé |
| `SMS_GATE_LONGUEUR_MAX` | 459 | caractères au plus (texte coupé avec « … ») |
| `SMS_GATE_DELAI_SECONDES` | 10 | attente au plus d'une réponse du téléphone |
| `SMS_GATE_CLE_SIGNATURE` | (vide) | clé de signature des accusés, affichée par l'application (Webhooks, « Signing key ») ; jamais dans le code |
| `SMS_GATE_URL_RETOUR` | (vide) | adresse de CADM vue depuis le téléphone, par exemple `http://192.168.1.20:8000/api/sms/etat` |
| `SMS_GATE_ECART_ACCUSE_SECONDES` | 300 | écart au plus entre l'heure d'un accusé et celle du serveur (30 à 3600) |

- L'adresse du service cloud de SMS Gate (`*.sms-gate.app`) est refusée : l'envoi reste alors désactivé et le
  serveur l'écrit dans son journal. Aucun proxy n'est utilisé et aucune redirection n'est suivie.
- Les SMS partent avec la tâche de fond (`TACHES_PERIODIQUES=true`, ou le worker Celery) : jusqu'à
  `INTERVALLE_TACHES_SECONDES` (60 s par défaut) après l'action, 50 SMS au plus par tour.
- Seuls les comptes qui ont un numéro de mobile reçoivent le SMS. Les numéros fictifs posés sur les comptes de
  démonstration (0555… et 0661…) ne reçoivent jamais de SMS : ils peuvent appartenir à de vraies personnes. Pour
  une démonstration, mettre un vrai numéro sur le compte (page Profil, ou l'administrateur). Le journal garde l'identifiant du compte et
  l'événement, jamais le numéro ni le texte (`SMS_ENVOYE`, `SMS_ECHEC`, `SMS_ABANDONNE`).
- **Accusés (ZSMS)** : avec `SMS_GATE_CLE_SIGNATURE` et `SMS_GATE_URL_RETOUR`, CADM inscrit lui-même son adresse
  auprès du téléphone, qui lui renvoie l'état de chaque SMS : parti, reçu ou échoué (`SMS_PARTI`, `SMS_RECU`,
  `SMS_ECHOUE` dans le journal, sans numéro ni texte). Chaque accusé est signé avec la clé ; un accusé non signé,
  mal signé ou trop ancien est refusé (`POST /api/sms/etat`, réponse 401). L'application ZSMS (basée sur SMS Gate,
  https://github.com/zineddine-gg/zsms) accepte une adresse http du réseau local ; SMS Gate n'accepte que https.
  Sans ces deux réglages, rien ne change : CADM n'attend aucun accusé.
- Avec Docker, le service `backend` lit `.env` : le téléphone doit être joignable depuis le conteneur (même réseau
  local que la machine).
