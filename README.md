# CADM – Central Algerian Disaster Management

Plateforme intelligente de gestion des catastrophes, inspirée du dispositif ORSEC, réalisée par l'équipe N°2
(module Gestion de Projet, 4e année ING GL, Université Abderrahmane Mira de Béjaïa).
Elle fonctionne sur un serveur local, même sans Internet. Son IA locale ne fait que **suggérer** : un humain valide toujours.

## Technologies

| Partie | Choix |
|---|---|
| Front-end | React (Vite), carte Leaflet / OpenStreetMap |
| Back-end | FastAPI (Python), architecture en couches organisée par domaine |
| Base de données | PostgreSQL + PostGIS, migrations Alembic, administration avec pgAdmin |
| IA locale | Modèle local (Ollama) + RAG sur pgvector, microservice séparé |
| Déploiement | Docker Compose |

## Configuration : le fichier `.env`

Le fichier `.env` contient les mots de passe et les clés de **votre** machine. Il n'est jamais dans Git : chacun crée le sien à partir de `.env.example`.

```bash
cp .env.example .env
```

Puis ouvrez `.env` et remplacez les valeurs `changer-moi`.

| Variable | Rôle |
|---|---|
| `POSTGRES_DB`, `POSTGRES_USER` | Nom de la base et de l'utilisateur (gardez `cadm`) |
| `POSTGRES_PASSWORD` | Mot de passe de la base, **à choisir** |
| `POSTGRES_HOST`, `POSTGRES_PORT` | `db` et `5432` (nom du service Docker) |
| `SECRET_KEY` | Clé qui signe les jetons de connexion, **à générer** |
| `PGADMIN_EMAIL`, `PGADMIN_PASSWORD` | Compte pour ouvrir pgAdmin dans le navigateur, **à choisir** |

Générer un mot de passe ou une clé :

```bash
openssl rand -hex 16     # mot de passe
openssl rand -hex 32     # SECRET_KEY
```

### Règles

- **Format `CLE=valeur`**, une variable par ligne, sans espace autour du `=` (et pas `CLE: valeur`, qui est le format de `docker-compose.yml`).
- **Chacun choisit ses propres mots de passe.** La base locale n'existe que sur votre machine, il n'y a donc rien à partager.
- **Ne partagez jamais votre `.env`**, ni dans le groupe, ni dans une issue, ni dans une capture d'écran.
- Aucun mot de passe dans `docker-compose.yml` ni dans le code : tout passe par `.env`. Si vous ajoutez une variable, ajoutez-la aussi à `.env.example` avec une valeur factice.
- Après avoir modifié `.env`, relancez : `docker compose up -d --build --force-recreate`.

### Se connecter à la base avec pgAdmin

1. Lancez pgAdmin (profil facultatif « outils ») : `docker compose --profile outils up -d pgadmin`.
   Ouvrez http://localhost:5054 et connectez-vous avec `PGADMIN_EMAIL` et `PGADMIN_PASSWORD`.
2. Ajoutez un serveur avec : hôte `db`, port `5432`, base `cadm`, utilisateur `cadm`, et le `POSTGRES_PASSWORD` de votre `.env`.

L'hôte est `db` (et non `localhost`) parce que pgAdmin tourne lui aussi dans Docker.

### Problèmes fréquents

| Message ou symptôme | Cause | Solution |
|---|---|---|
| `Database is uninitialized and superuser password is not specified` | `POSTGRES_PASSWORD` manquant ou vide dans `.env` | Renseignez-le, puis relancez |
| `docker compose` s'arrête avec « définir PGADMIN_EMAIL » | Variable manquante | Ajoutez `PGADMIN_EMAIL` et `PGADMIN_PASSWORD` à votre `.env` |
| Rien ne répond sur http://localhost:8001 | Les conteneurs ne tournent pas encore ou le backend a échoué | `docker compose ps`, puis `docker compose logs backend` |
| Le backend lance encore une ancienne commande | Image Docker périmée | `docker compose up -d --build` |
| `password authentication failed for user "cadm"` | Le volume `db_data` a été créé avec un autre `POSTGRES_PASSWORD` : PostgreSQL garde le mot de passe de la première création | `docker compose down -v` (supprime les données locales de test), puis relancez |

## Démarrage rapide

```bash
cp .env.example .env          # puis remplir les valeurs (ce fichier reste local, ne le partagez jamais)
docker compose up -d --build
docker compose ps             # attendre que db, redis, backend et frontend soient « healthy »
```

> Installation pas à pas, profils facultatifs (IA, outils), sauvegarde et restauration : `docs-projet/INSTALLATION.md`.

> Les comptes de démonstration (un par rôle) ne sont créés que si `DEMO_PASSWORD` est défini dans `.env`.
> L'indexation des documents pour l'IA se fait à la demande : voir « IA locale » ci-dessous.

| Service | Adresse | Remarque |
|---|---|---|
| Front-end | http://localhost:8080 | port changeable avec `FRONTEND_PORT` |
| API (documentation) | http://localhost:8001/docs | port 8001 sur votre machine, 8000 dans le conteneur |
| Vivacité de l'API | http://localhost:8001/api/health | répond `ok` si le processus est actif |
| pgAdmin | http://localhost:5054 | profil « outils », accessible depuis votre machine uniquement |
| PostgreSQL | non publié | joignable depuis les conteneurs, hôte `db` |
| Service IA | http://localhost:8004/docs | profil « ia » (désactivé par défaut), base vectorielle dédiée `ai-db` |

Dans pgAdmin, pour ajouter la base : hôte `db`, port `5432`, base `cadm`, et les identifiants de votre `.env`.

## IA locale (RAG + Ollama)

Le microservice `ai-service` génère des scénarios pédagogiques (`POST /scenarios`) et répond à des questions (`POST /ask`) à partir des documents placés dans `doc-plan-ia/`, indexés dans une base pgvector dédiée (`ai-db`). Il ne décide jamais seul : un scénario est enregistré en `brouillon` et validé par un humain (`PATCH /scenarios/{id}/statut`).

```bash
docker compose --profile ia up -d --build ai-service            # API : http://localhost:8004/docs
docker compose --profile ia-outils run --rm --build ingest     # indexe doc-plan-ia/ (relançable sans doublon)
curl http://localhost:8004/health
```

`doc-plan-ia/` accepte les `.pdf`, `.docx`, `.txt` et `.md`. Relancer l'ingestion après chaque ajout : les documents modifiés sont remplacés et ceux qui ont été retirés du dossier sont supprimés de la base.

Deux façons de faire tourner le modèle :

- **Ollama installé sur la machine** (développement) : `docker-compose.override.yml` pointe vers `host.docker.internal:11434`. Ollama doit écouter sur le réseau et pas seulement sur `localhost` : lancer `OLLAMA_HOST=0.0.0.0 ollama serve`. Vérifier avec `curl http://localhost:11434/api/tags`.
- **Ollama fourni par Docker** (collègues, sans Ollama installé) : `docker compose --profile ia up -d ollama`, puis télécharger les modèles une fois avec `docker compose --profile ia-outils run --rm ollama-pull`. Sans `docker-compose.override.yml`, `ai-service` utilise automatiquement le conteneur `ollama`.

Variables utiles : `EMBED_MODEL` (768 dimensions), `LLM_MODEL`, `AI_DB_NAME`, `LLM_TIMEOUT`, `LLM_CONCURRENCY`, `RETRIEVAL_K`, `MAX_DISTANCE` — voir `ai-service/.env.example`.

Sans Docker (déconseillé) : il faut une base PostgreSQL + PostGIS accessible et `POSTGRES_HOST=localhost` dans `.env`, puis
`cd backend && pip install -r requirements.txt && uvicorn app.main:app --reload` (API sur le port 8000), et `cd frontend && npm install && npm run dev`.

### Modifier le code sans reconstruire

Le code du frontend et du backend est monté dans les conteneurs (volumes Compose) :

- **Frontend** : Vite recharge automatiquement la page après chaque modification ; pas besoin de rebuild.
- **Backend** : `docker compose restart backend` après une modification Python (uvicorn n'est pas lancé avec `--reload`).
- **Rebuild uniquement** si un `Dockerfile`, `package.json`, `package-lock.json` ou `requirements.txt` change :
  `docker compose up -d --build frontend` (ou `backend`).
- Après un changement de dépendances frontend, mettez à jour le volume des `node_modules` :
  `docker compose exec frontend npm install`.


## Dictée vocale et traduction locale (facultatif)

**Dictée vocale.** Elle n'est pas nécessaire pour le reste de l'appli. Pour l'activer, dans `backend/` :

```bash
pip install -r requirements-dictee.txt
python scripts/telecharger_modele_dictee.py small large-v3-turbo   # recommandé : environ 480 Mo + 1,6 Go, une fois
python scripts/telecharger_modele_dictee.py                        # poste léger : modèle « base » seul, 145 Mo
```

Tout se fait ensuite sur le serveur, sans Internet. Par défaut (« Auto »), la dictée reconnaît seule l'arabe, le
français ou l'anglais ; le bouton à côté de « Dicter » peut imposer une langue (Auto → FR → ع → EN → Kab). Si le téléchargement reste bloqué,
relancer avec `HF_HUB_DISABLE_XET=1` devant la commande.

- **Transcription : Whisper large-v3-turbo** (`modeles/whisper-large-v3-turbo`, licence MIT). Sur des voix réelles
  (jeu public FLEURS, 30 enregistrements par langue), il fait 2 à 3 fois moins d'erreurs que small : erreurs par mot
  arabe 24,9 % → 10,5 %, français 17,0 % → 5,8 %, anglais 6,6 % → 4,8 %. Il est plus lent sur processeur (environ
  1 s de calcul par seconde de parole) et demande environ 2 Go de mémoire.
- **Reconnaissance de la langue : Whisper small** (`modeles/whisper-small`) : aussi exacte que turbo (90 sur 90),
  3 à 5 fois plus rapide (FLEURS : 3,0 s en moyenne au lieu de 10,7 s ; 1,5 à 1,8 s au lieu de 7,3 à 7,7 s pour une
  phrase de 6 s).
- Les deux sont chargés au démarrage de l'API, en arrière-plan. Sans turbo, small transcrit ; sans les deux, le modèle
  « base ». Réglages : `DICTEE_MODELE_TURBO_DIR`, `DICTEE_MODELE_PRECIS_DIR` (ancien nom `DICTEE_MODELE_AR_DIR`,
  encore accepté), `DICTEE_MODELE_DIR` ; les valeurs par défaut conviennent.
- **Dictée en direct (sprint 6)** : le texte s'écrit pendant qu'on parle. Le navigateur coupe l'enregistrement sur les
  silences (12 s au plus par morceau) et envoie chaque morceau dès qu'il est prêt ; après l'arrêt du micro, il ne
  reste que le dernier morceau à transcrire. En « Auto », la langue reconnue sur le premier morceau vaut pour la suite.
  Vitesse : `DICTEE_BEAM_SIZE` (1 par défaut, recherche simple ; 5 = réglage des sprints 4 et 5) et `DICTEE_THREADS`
  (fils du processeur ; par défaut la moitié des cœurs logiques ; 0 = choix de la bibliothèque).

**Facultatif : dictée en kabyle et traduction locale (français / arabe / kabyle).** Deux modèles préparés une seule
fois avec `scripts/preparer_modeles_langues.py` (dans un environnement Python séparé : voir l'en-tête du script) :
`modeles/kabyle-nvidia/` (dictée kabyle : modèle NVIDIA `stt_kab_conformer_transducer_large`, licence CC-BY-4.0,
converti en ONNX) et `modeles/nllb-200-600m/` (traduction, CTranslate2). La plateforme
les lit avec ce qui est déjà dans `backend/.venv` (onnxruntime, ctranslate2, tokenizers), **sans Internet ni API** :
le texte et le son ne quittent jamais le serveur et ne sont pas écrits dans les journaux.

- Dictée : le choix **Kab** (kabyle / taqbaylit) apparaît à côté de Auto, FR, ع et EN quand le modèle est installé. La
  reconnaissance automatique reste arabe/français/anglais : le kabyle se choisit. Après une dictée, « Traduire en français »
  ou « Traduire en arabe » remplace le texte, et « Annuler la traduction » le remet.
- Traduction : sous les textes écrits par d'autres (description d'un signalement, comptes rendus, rapport de levée et
  rapport général, motif d'un plan ou d'une demande, consignes vues par le citoyen), un petit bouton **Traduire**
  (vers la langue de l'interface ; la flèche ▾ propose les autres, kabyle et anglais compris). La traduction s'affiche
  sous le texte avec la mention « Traduction automatique locale ». API : `POST /api/traduction`
  `{texte, source: auto|fr|ar|kab|en, cible: fr|ar|kab|en}`, `GET /api/traduction/etat` (tout compte connecté).
- Sans modèle, rien ne change : le bouton n'apparaît pas et l'API répond 503 avec une explication. Réglages :
  `DICTEE_MODELE_KAB_DIR`, `TRADUCTION_MODELE_DIR`, `TRADUCTION_PRECHAUFFAGE`, `DICTEE_PRECHAUFFAGE`,
  `MODELES_INACTIVITE_MINUTES` (modèles chargés à la demande et libérés après ce délai sans usage ; voir `backend/.env.example`).

## Organisation du dépôt

```
backend/      API FastAPI
  app/bootstrap/  création de l'application, cycle de vie, registre des modèles
  app/api/        assemblage HTTP : versionnement et résolution du porteur du jeton
  app/platform/   socle technique : config, base, sécurité, erreurs, cache, tâches
  app/modules/    un dossier par domaine métier (utilisateur/{auth,users,access,profils}, signalements, ...)
  migrations/     évolutions du schéma de la base
ai-service/   IA locale (RAG, vision), microservice indépendant du backend
frontend/     interface React
  src/features/   un dossier par domaine, comme le backend
  src/shared/     composants et outils communs
database/     init.sql (PostGIS), schéma du Sprint 1 (sprint1_schema.sql) et jeux de données de test
docs/         documentation du projet et de la plateforme
```

> Pour comprendre le fonctionnement interne du backend (trajet d'une requête,
> transactions, authentification, migrations, tests), voir
> [docs/BACKEND.md](docs/BACKEND.md).

## Séparation des responsabilités

Chaque module du backend a les mêmes fichiers, et chacun a **un seul rôle** :

| Fichier | Rôle |
|---|---|
| `router.py` | HTTP uniquement : routes, codes de réponse |
| `service.py` | Règles de gestion, sans HTTP ni SQL |
| `repository.py` | Seul fichier qui parle à la base de données |
| `schemas.py` | Ce que l'API reçoit et renvoie |
| `models.py` | Les tables |
| `contracts.py` | Types métier échangés entre modules, sans fuite de la persistance |
| `public.py` | Interface stable qu'un module expose aux autres |
| `dependencies.py` | Dépendances FastAPI propres au module (autorisation, service) |

Le flux va toujours dans un seul sens : **router → service → repository**.
Les modules ne s'importent jamais entre eux par leurs fichiers internes : ils
passent par `public.py` (ou par les contrats), et les dépendances sont injectées.

## Règles à respecter

1. **Un domaine = un module.** Une nouvelle fonctionnalité crée un module, elle n'agrandit pas les dossiers des autres.
2. **Pas de SQL ni de règle métier dans un router.**
3. **Entre modules, on passe par `public.py` ou les contrats**, jamais par le repository de l'autre.
4. **`platform/` n'importe jamais `modules/`**, et aucun module n'importe `bootstrap/container.py`.
5. **Les droits sont vérifiés dans `modules/utilisateur/access/`** (permission générale ou affectation), pas recopiés dans chaque module.
6. **La base ne change que par une migration**, une seule par pull request.
7. **Le frontend suit la même logique :** une feature n'importe pas une autre feature, elles partagent `shared/`.
8. **L'IA ne décide jamais seule**, et ne lit pas les tables métier.
9. **Aucun secret dans Git** : ni mot de passe, ni clé, ni adresse personnelle dans le code ou dans `docker-compose.yml`. Tout passe par `.env`, et seul `.env.example` (avec des valeurs factices) est versionné.

## Évolutivité

**Code et équipe.** Un nouveau domaine est un nouveau dossier, et les domaines liés peuvent être regroupés dans un paquet commun (ex. `modules/utilisateur/`). Chaque membre travaille dans ses modules, donc peu de conflits Git. Les droits d'accès sont écrits une seule fois dans `modules/utilisateur/access/`, et changer une requête SQL ne touche pas les règles métier.

**Charge.** L'architecture rend les améliorations peu coûteuses, mais ne les garantit pas : ce sont des habitudes à garder en écrivant les modules.
- Backend **sans état** (rien de partagé gardé en mémoire entre deux requêtes), pour pouvoir lancer plusieurs instances.
- **Pagination** sur toutes les listes.
- **Index** sur les colonnes filtrées souvent, et index spatiaux PostGIS pour la carte.
- Connexions à la base **limitées et réutilisées**.
- Tâches longues (ingestion, rapports) **hors du flux principal**.
- Le serveur étant local, on gagne d'abord par l'**efficacité** plus que par l'ajout de machines.

**IA.** Le microservice `ai-service` évolue indépendamment du reste : son propre conteneur, ses ressources et sa base vectorielle dédiée (pgvector, dans un volume).
- Si l'IA est lente ou en panne, la gestion de crise continue : le backend applique un **délai maximum** et répond « assistant indisponible ».
- Le goulot est le **modèle de langage**, pas le code : choisir un modèle adapté à la machine, **limiter les requêtes simultanées** avec une file d'attente, et mettre en cache les réponses fréquentes.
- Ajouter des instances n'apporte de la puissance que si la machine a des ressources libres.

**À mesurer.** Un test de charge sur les endpoints principaux et sur `/ask` donnera des chiffres réels plutôt qu'une supposition.

## Ajouter une fonctionnalité

1. Créer ou compléter le module du domaine dans `backend/app/modules/`.
2. Écrire de bas en haut : `models.py`, `repository.py`, `service.py`, `schemas.py`, puis `router.py`.
3. Ajouter la migration, enregistrer le module dans `app/bootstrap/models.py` et le routeur dans `app/api/v1.py`.
4. Créer la feature correspondante dans `frontend/src/features/`.
5. Écrire les tests, puis ouvrir une pull request vers `Devloppement`.

## Travailler en équipe

- Branches : `main` (stable, une fusion par sprint) et `Devloppement` (intégration).
- Une branche par tâche, créée depuis `Devloppement` : `feature/...`, `fix/...`, `docs/...`.
- Tout passe par une **pull request** relue par au moins une autre personne. Jamais de push direct sur `main` ou `Devloppement`.
- **À l'ouverture d'une pull request, vérifier que la branche de base est `Devloppement`** (GitHub propose `main` par défaut).
- Commits courts et structurés : `feat(signalements): ajouter la création`, `fix(auth): refuser un jeton expiré`.
- Mettre à jour sa branche chaque jour : `git fetch origin && git merge origin/Devloppement`.

## Équipe

Projet de l'équipe 02 (cours de gestion de projet). La liste des membres n'est pas reprise dans cette copie de travail.
