# Suite 8, tâche 58 : kit d'installation du serveur de la faculté

Branche `suite8-58-kit-serveur` (partie de `suite8-57-plan-s2-2026`).

## Ce qui est fait

| Fichier | Rôle |
|---|---|
| `docs-projet/INSTALLATION_SERVEUR_FAC.md` | Le guide, en 9 étapes dans l'ordre demandé (prérequis, code, `.env`, base et données, écran, API, IA, sauvegarde, à ne pas faire). |
| `backend/.env.serveur.example` | Tous les réglages de `config.py` (et ceux du service d'IA de l'équipe), commentés, sans aucun secret. |
| `deploiement/cadm-api.service` | systemd : uvicorn, 2 processus, sur `127.0.0.1:8000` seulement, utilisateur `cadm`. |
| `deploiement/nginx-cadm.conf` | nginx : sert `frontend/dist`, transmet `/api` à uvicorn sans tampon (flux des notifications). |
| `deploiement/sauvegarde-cadm.sh` | Sauvegarde de nuit (cron) par `scripts/sauvegarde.py`, 30 jours gardés. |
| `backend/scripts/verifier_serveur.py` | Vérification sans rien écrire (ci-dessous). |
| `.gitignore` | `.env.serveur.example` reste suivi par git (les autres `.env.*` sont ignorés). |

### `scripts/verifier_serveur.py`

Lit `backend/.env` (ou `--env CHEMIN`), comme l'API. Code de sortie : 0 « Conforme », 1 si un contrôle échoue, 2 si la
clé secrète est refusée (vide, d'exemple, moins de 32 caractères ; elle n'est jamais affichée).

- **Réglages** : `SEED_DEMO_DATA`, `DEMO_HORLOGE` et `JWT_SECRET_FAIBLE_AUTORISE` à `true` = échec ; origines `localhost`
  ou `A_REMPLIR`, SQLite, administrateur sans mot de passe = attention ; SMS dits allumés ou éteints.
- **Base** : connexion, comptes et désignations comparés au jeu de la tâche 56 (échec le jour de l'installation,
  attention une fois l'application en service), plans ORSEC d'El Kseur et de la wilaya en vigueur pour le semestre.
- **Fichiers déposés** : `UPLOAD_DIR` présent et accessible en écriture.
- **IA** : chaque modèle de dictée et de traduction (dossier présent ou non), le service d'IA de l'équipe, les trois
  fonctions qui s'en servent, Ollama et ses modèles. Un service absent est « ÉTEINT », jamais une erreur.

Essai sur la base de la tâche 57 (`.env.serveur.example` rempli) : clé vide refusée (code 2), puis « Conforme. »
avec tous les services d'IA éteints.

## Tests

`backend/tests/test_suite8_kit_serveur.py` (23 tests) :

- la vérification refuse une clé vide, courte et chacune des clés d'exemple de l'application (code 2, base non lue) ;
- base prête (tâches 56 et 57 sur une base SQLite neuve) : « Conforme », 216 comptes, deux plans en vigueur, IA « ÉTEINT » ;
- `SEED_DEMO_DATA`, `DEMO_HORLOGE` ou `JWT_SECRET_FAIBLE_AUTORISE` à `true` : échec ; base vide : échec ;
- un service qui répond (petit serveur local d'essai) n'est plus dit éteint et ses modèles sont listés ;
- `.env.serveur.example` : aucun secret (clé, mots de passe et jetons vides, aucune valeur qui ressemble à une clé),
  réglages du serveur (`SEED_DEMO_DATA=false`, `DEMO_HORLOGE=false`, SMS et IA éteints), chaque réglage de `config.py`
  présent et aucun inconnu, lecture sans erreur une fois la clé remplie, gardé par git ;
- la doc ne cite que des variables qui existent (dans `config.py`, ou dans les scripts, l'écran, le service d'IA ou
  `docker-compose.yml` pour celles qui ne sont pas des réglages de l'API) ; ses 9 étapes sont dans l'ordre ;
- systemd et nginx : API sur `127.0.0.1:8000` seulement, aucun mot de passe dans le service ni dans le script de
  sauvegarde.

## Points à faire valider

1. **Emplacements** `/opt/cadm`, `/var/lib/cadm/uploads`, `/var/log/cadm`, `/var/backups/cadm`, utilisateur `cadm` :
   choix de l'application, à adapter aux habitudes du service informatique de la faculté.
2. **HTTPS** : le guide dit où poser le certificat de la faculté, sans le faire (on ne connaît ni le nom du serveur ni
   le certificat).
3. **Mots de passe de départ** : les 216 comptes partagent `DONNEES_MOT_DE_PASSE` (tâche 56). Le guide demande à chaque
   titulaire de le changer dans « Mon profil » ; l'application ne l'impose pas à la première connexion.
4. **Cachets du plan S2 2026** : le plan garde les images « SPÉCIMEN » (copies figées au moment de chaque acte). Les
   vrais cachets déposés ensuite servent aux actes suivants. Remplacer ceux d'un plan déjà en vigueur n'est pas prévu :
   à décider (nouveau plan, ou scan du vrai dossier signé).
5. **Service d'IA de l'équipe** : il est dans le dépôt de l'équipe, pas ici. Le guide dit où le brancher
   (`AI_SERVICE_URL=http://127.0.0.1:8004`) mais pas comment l'installer : à compléter avec le guide de ce dépôt.
6. **Ancien guide** `docs-projet/INSTALLATION.md` (Docker) reste valable pour les PC de développement ; il n'est pas
   modifié.
