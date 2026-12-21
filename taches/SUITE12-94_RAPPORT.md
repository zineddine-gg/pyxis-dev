# Suite 12, tâche 94 : CADM entier par Docker sur un poste neuf, en une commande

Branche `suite12-94-docker`, partie de `suite12-93-secours-citoyen` (`f73fe83`, elle-même sur `deploiement-2112`),
avec `suite12-92-outils-serveur` fusionnée dedans (outils du serveur, dont le modèle Caddy cité par la fiche).
`main` et `deploiement-2112` ne sont pas touchés. Rien n'est poussé sur GitHub.

Demande du professeur (21/12) : « la plateforme doit pouvoir être déployée via Docker » (cahier des charges).
Fiche pas à pas pour un poste neuf : **`INSTALLATION_DOCKER.md`**.

## Ce qui bloquait (état de `deploiement-2112`)
| Problème | Effet sur un poste neuf |
|---|---|
| `Dockerfile.db` installait pgvector depuis l'archive des dépôts PostgreSQL de Debian 11 | construction fragile, et pgvector inutile dans cette base |
| IA dans des profils à part, modèles et indexation à lancer à la main | « une commande » impossible ; l'IA n'était jamais prête |
| Le service d'IA montait `./doc-plan-ia`, dossier absent du dépôt | aucun texte de loi à indexer |
| Écrans en mode développement (Vite) par défaut, code du PC monté dans les conteneurs | lent, pas fait pour une démonstration |
| Aucun compte ni plan ORSEC créés | base vide après installation |
| API publiée sur 8001, IA sur 8004 | ports ouverts pour rien ; adresse de chaque visiteur perdue derrière nginx (limite des échecs de connexion par adresse partagée par tous) |
| Ollama sans carte NVIDIA | IA très lente même sur la station |

## Ce qui est fait
- **`docker-compose.yml` réécrit** : `./cadm-docker.sh` ou `docker compose up -d --build` démarre tout.
  - `db` : image `pgvector/pgvector:pg16` (rien à installer), une seule base PostgreSQL 16 pour l'application
    (`cadm`) et l'IA (`cadm_ai`), comme sur la station. `deploiement/docker/initdb/10-base-ia.sh` crée `cadm_ai` et
    ses extensions (vector, pg_trgm) au premier démarrage.
  - `donnees` (une seule fois) : `backend/scripts/premier_demarrage.py` lance `donnees_serveur.py` puis
    `plan_serveur.py` sur une base neuve (217 comptes, désignations, moyens, plans S2 2026 d'El Kseur et de la
    wilaya « en vigueur »). Ensuite il ne fait rien. Il ne bloque jamais le démarrage : résultat dans
    `comptes/etat_donnees.txt`, liste des comptes (sans mot de passe) dans `comptes/comptes_serveur.csv`.
  - `backend` : image construite, sans code monté, jamais publié sur la machine ; `FORWARDED_ALLOW_IPS=*` pour
    garder l'adresse réelle des visiteurs derrière nginx ; jamais de jeu de démonstration ni d'horloge avancée.
  - `site` : écrans construits servis par nginx (l'ancien profil « production » devient le défaut), port 8090.
  - IA (profil `ia`, allumé par `COMPOSE_PROFILES=ia` dans `.env`) : `ollama` (version fixée 0.13.5),
    `modele-textes` (bge-m3), `modeles` (texte et vision), `ia-textes` (indexation des 3 textes officiels, copiés
    dans l'image, une seule fois), `ai-service`, `dictee-modeles` (dictée, `small` par défaut).
  - Profils à la demande : `outils` (pgAdmin, sauvegarde) inchangé, `dev` (Vite à chaud, 127.0.0.1:5185).
- **`docker-compose.gpu.yml`** : Ollama sur la carte NVIDIA. `cadm-docker.sh` l'ajoute tout seul quand Docker sait
  donner la carte (essai `docker run --gpus all`).
- **`cadm-docker.sh`** : crée `.env`, tire au hasard la clé des jetons et le mot de passe de la base, demande les
  deux mots de passe (administrateur, comptes fictifs), choisit carte ou processeur, construit, démarre, attend le
  site, affiche l'adresse et les téléchargements ratés. Aussi `etat`, `journaux`, `arreter`.
- **`.env.example` réécrit** pour Docker : modèles de la station par défaut (qwen2.5:14b, qwen3-vl:8b-instruct,
  bge-m3), replis commentés, toutes les fonctions d'IA allumées, valeurs fausses refusées par le script.
- **`ai-service/scripts/ingest.py --si-vide`** : n'indexe que si aucun texte officiel n'est en base.
- **`frontend/nginx.production.conf`** : adresse du backend relue par le DNS de Docker (sinon 502 après une
  recréation du backend, vu pendant l'essai).
- **`backend/scripts/donnees_serveur.py`** : plus d'avertissement « fichier dans le dépôt » dans l'image Docker.
- CI (job `docker`) : démarrage sans IA, vérification du site, du relais de l'API et des comptes créés.
- `docs-projet/INSTALLATION.md` § 1 à 4 et § 11 renvoient à la fiche ; `Dockerfile.db` supprimé.

## Essayé ici (machine Linux sans carte, 4 cœurs, 15 Go)
- Construction des 3 images : OK (`cadm-backend` 969 Mo avec la dictée, `cadm-ai-service` 470 Mo sans l'OCR,
  `cadm-site` 118 Mo).
- Démarrage complet : base, Redis, comptes et 2 plans ORSEC en vigueur créés en ~2 min, API saine, site 200,
  `/api/health` par le site, connexion `admin@cadm.dz` et d'un compte fictif (wali) OK.
- Redémarrage : « Base déjà prête : rien à faire », aucun doublon.
- Profil IA : Ollama sain, service d'IA sain et joint par l'API (`db: true, ollama: true`), base `cadm_ai` avec
  vector et pg_trgm, 3 textes officiels dans l'image.
- `cadm-docker.sh` : premier lancement, refus sans mot de passe, saisie des mots de passe, affichage des échecs.
- Deux pièges trouvés et corrigés : (1) un téléchargement de modèle raté arrêtait `docker compose up` avant le
  backend (site en 502) ; (2) nginx gardait l'ancienne adresse du backend après sa recréation.

## Pas essayé ici
- **Téléchargement des modèles** (Ollama et dictée) : sites refusés par le réseau de cet environnement. Donc ni
  l'indexation des textes, ni une vraie réponse de l'IA, ni la dictée n'ont tourné ici.
- **Carte NVIDIA** : pas de carte ici. `docker-compose.gpu.yml` suit la forme officielle de Compose.
- **OCR du service d'IA** (tesseract, LibreOffice) : le dépôt Debian est refusé ici ; la couche est inchangée.
- Windows (Docker Desktop + WSL) : non essayé.

## Tests
- Nouveaux : `backend/tests/test_suite12_docker.py` (16 tests, dont un vrai premier démarrage puis un redémarrage
  sur SQLite), `ai-service/tests/test_suite12_ingest_si_vide.py` (3 tests).
- Mis à jour : `test_suite3_docker.py`, `test_suite4_securite_deploiement.py` (services `site`, `donnees`, IA).
- Lancés (tests touchés seulement, moins de 300) : `test_suite12_docker`, `test_suite3_docker`,
  `test_suite4_securite_deploiement`, `test_suite4_charge_code`, `test_suite4_securite`, `test_suite3_securite`,
  `test_suite6_file`, `test_suite6_sms`, `test_suite8_kit_serveur`, `test_suite8_donnees_serveur`,
  `test_suite8_plan_serveur`, `test_dictee_darija`, et côté IA `test_suite12_ingest_si_vide`, `test_ingestion` :
  tous passent, sauf `test_suite6_file.py::test_exercice_et_arabe_dans_la_file`, qui échoue déjà sur
  `suite12-93-secours-citoyen` (sans rapport avec Docker).

## Points à valider
1. **Une seule base PostgreSQL** pour l'application et l'IA (comme la station) au lieu de `db` + `ai-db`. Une
   installation Docker faite avec l'ancien fichier garde ses volumes, mais ils ne sont plus utilisés.
2. **IA allumée par défaut** avec les modèles de la station (~15 Go). Sur un PC sans carte, prendre les replis de
   `.env.example` (tableau de la fiche, étape 5).
3. **Version d'Ollama fixée à 0.13.5** (qwen3-vl demande 0.12.7 au moins). Plus récente : `OLLAMA_VERSION` dans
   `.env`, mais l'image fait alors ~8,6 Go au lieu de ~6 Go.
4. **Dictée sur le processeur** dans Docker (modèle `small`) ; pas de dictée sur la carte dans le conteneur.
5. **Le job `docker` de la CI** démarre sans IA (pas de modèles de plusieurs Go sur GitHub). La CI ne tourne pas
   sur les branches `suite12-*` : la lancer à la main (workflow_dispatch) si besoin.
6. Sur la station (compte « iot » sans sudo), Docker n'est utilisable que si l'administrateur l'installe et ajoute
   le compte au groupe `docker`. Le déploiement sans Docker du 20/12 reste en place.
