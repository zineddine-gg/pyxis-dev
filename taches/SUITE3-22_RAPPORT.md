# Suite 3, tâche 22 : Docker Compose, sauvegarde et restauration

Branche : `suite3-22-docker`, partie de la base de la suite 3 (`suite2-17-documents` + `origin/references-textes`,
commit `04b0f63`). Rien n'est poussé sur `main`. L'IA n'est pas touchée : son code (`assistant_ia`, `rag`,
`AssistantPage`, `ai-service`) est inchangé ; seuls ses services Compose passent dans un profil facultatif. Les 13
modules, les 2 phases et le circuit des renforts sont inchangés.

Aucun texte réglementaire ne fixe la façon d'installer ou de sauvegarder le serveur : tout ce qui suit est un **choix
de l'application**. Le guide d'installation est `docs-projet/INSTALLATION.md`.

## Ce qui est fait

1. **`docker-compose.yml`** : par défaut, quatre services sans profil : `db` (PostgreSQL 16 + PostGIS), `redis`,
   `backend` (serveur) et `frontend` (écrans).
   - **IA en profil facultatif, désactivé par défaut** : `ollama`, `ai-db`, `ai-service` dans le profil `ia` ;
     `ingest` et `ollama-pull` dans `ia-outils` (ancien profil `tools`). Aucun service par défaut ne dépend de l'IA.
   - `pgadmin` et le nouveau service `sauvegarde` dans le profil `outils`.
   - En-tête qui liste les profils et leurs commandes.
2. **`.env.example`** (racine) : valeurs toutes fausses, annoncées comme telles. Retrait des variables qu'aucun code
   ne lit (`DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `REFRESH_TOKEN_EXPIRE_DAYS`) ;
   `ACCESS_TOKEN_MINUTES=480`, le nom réellement lu par le serveur ; la section IA précise le profil `ia`.
3. **Script de sauvegarde et de restauration** `backend/scripts/sauvegarde.py` (bibliothèque standard seulement) :
   - PostgreSQL (`pg_dump` format personnalisé, `pg_restore --clean --if-exists --single-transaction`) et SQLite
     (API de sauvegarde de sqlite3) ;
   - base + fichiers déposés (`fichiers.tar.gz`) + `manifeste.json` (empreintes SHA-256, lignes par table) ;
   - restauration : empreintes vérifiées d'abord (sauvegarde abîmée : rien n'est touché), type de base vérifié,
     `--oui` obligatoire, archive contrôlée (pas de chemin absolu, de `..` ni de lien), puis recomptage des lignes
     comparé au manifeste ;
   - mot de passe par `PGPASSWORD`, jamais en argument.
4. **Conteneur `sauvegarde`** (`Dockerfile.sauvegarde`, image `postgres:16`) : outils PostgreSQL de la même version
   que le serveur ; sauvegardes dans `./sauvegardes` (ignoré par git).
5. **Essais de restauration dans la CI** (`.github/workflows/ci.yml`) :
   - job `sauvegarde` : PostgreSQL 16 réel + SQLite ; sauvegarde, modification, restauration, comparaison ; un essai
     sauté fait échouer le job ;
   - job `docker` : `.env` tiré de `.env.example` avec des secrets au hasard, `docker compose up --build --wait`,
     serveur et écrans vérifiés, IA absente, sauvegarde, ajout d'une ligne, restauration serveur arrêté, ligne
     disparue, redémarrage du serveur ;
   - la CI tourne aussi sur les branches `suite3-*`.
6. **Défaut trouvé par l'essai PostgreSQL et corrigé** : sur une base PostgreSQL neuve, l'installation échouait au
   remplissage des données de référence, car le libellé de la permission `exercice:avis` (210 caractères) dépassait
   `permissions.libelle` (`VARCHAR(160)`). La colonne passe à 255 ; sur une base existante, elle est élargie au
   démarrage (`_WIDENED_COLUMNS` et `_widen_columns` dans `backend/app/core/database.py`, sans Alembic). SQLite
   n'impose pas la longueur, d'où l'absence de signal dans la suite de tests.
7. **Documentation** : `docs-projet/INSTALLATION.md` ; `README.md` mis à jour (ports réels 8080, 5054 et 8004,
   commandes avec `--profile`).

## Tests ajoutés

- `backend/tests/test_suite3_sauvegarde.py` : essai complet SQLite (vraie base de l'application), ligne de commande,
  sauvegarde abîmée, absence de `--oui`, type de base différent, 4 archives piégées, mot de passe hors des arguments,
  base par défaut depuis les variables Docker, essai complet PostgreSQL, données de référence qui tiennent dans
  leurs colonnes, élargissement de colonne sur une base existante (PostgreSQL).
- `backend/tests/test_suite3_docker.py` : services par défaut sans profil, IA en profil et sans dépendance du
  serveur, service `sauvegarde` et version de PostgreSQL, variables obligatoires présentes dans `.env.example`,
  aucun secret en clair dans le compose, valeurs fausses et noms de variables réellement lus, `.gitignore`, jobs
  de la CI.

## Vérifications

- Les 14 tests de sauvegarde passent sur un PostgreSQL 16 local (sans PostGIS) ; sur SQLite seul, 12 passent et 2
  sont sautés (ils demandent PostgreSQL).
- Le serveur démarre sur une base PostgreSQL neuve avec les comptes de démonstration (santé OK, connexion de
  l'administrateur 200), ce qui échouait avant la correction du point 6.
- `docker compose config -q` passe avec `.env.example`. Les images n'ont pas pu être téléchargées sur la machine de
  travail (limite de Docker Hub) : l'essai réel avec Docker est fait par le job `docker` de la CI.
- Suite complète sur la machine de travail (SQLite) : 778 réussis, 7 sautés, 0 échec.

## Points à faire valider

1. **Écrans en mode développement** : le service `frontend` lance Vite (`npm run dev`), avec le code monté. Pour un
   serveur de production, une image construite (`npm run build`) servie par nginx reste à décider.
2. **Redis** est gardé parmi les services par défaut, comme avant ; à confirmer s'il doit devenir facultatif.
3. **Restauration serveur arrêté** : la procédure demande d'arrêter `backend` avant de restaurer. À confirmer comme
   consigne d'exploitation.
4. **Fréquence et conservation des sauvegardes**, copie hors de la machine : non fixées (aucune planification
   ajoutée). À décider par l'exploitant.
5. **Colonne `permissions.libelle` élargie à 255** : choix de l'application ; l'autre option était de raccourcir le
   libellé de `exercice:avis`.
6. **Dossier `ai-service/` absent du dépôt** : le profil `ia` y fait référence. Ce lot ne touche pas à l'IA ; le
   profil ne peut donc pas être construit tant que ce dossier n'est pas fourni. Avant ce lot, un simple
   `docker compose up` échouait pour cette raison.
7. **Noms des profils** (`ia`, `ia-outils`, `outils`) : le profil `tools` est renommé `ia-outils`.
8. **`SECRET_KEY` d'exemple** : la tâche 21 fait refuser au serveur les secrets d'exemple ; la valeur de
   `.env.example` doit donc toujours être remplacée (la CI en tire une au hasard).

## Résultat final

- Première CI (exécution 49344250446, commit 84b484e) : `docker`, `backend` et `frontend` au vert ; `sauvegarde` en
  échec avant les essais : le système des exécuteurs GitHub (Ubuntu 26.04) n'a pas de paquet `postgresql-client-16`.
  Correction : `pg_dump`, `pg_restore` et `psql` sont pris dans l'image `postgres:16` (même version que le serveur)
  par de petits lanceurs ; un test vérifie l'étape.
- CI après correction (exécution 49353878181, commit 4e31771) : les quatre jobs au vert ; `backend` : 779 réussis,
  7 sautés ; `sauvegarde` : essais SQLite et PostgreSQL passés, aucun sauté ; `docker` : installation, sauvegarde,
  restauration et vérification passées.
