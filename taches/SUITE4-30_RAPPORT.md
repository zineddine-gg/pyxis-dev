# Suite 4, tâche 30 : charge

Branche : `suite4-30-charge`, partie de `suite3-24-integration`. Rien n'est poussé sur `main`. L'IA n'est pas
touchée ; les 13 modules, les 2 phases, les droits et les réponses du serveur ne changent pas. Aucune cible n'est
fixée : la tâche mesure la **capacité** (nombre d'utilisateurs simulés avant que le 95e centile dépasse 2 s ou que
les échecs dépassent 1 %). Tous les chiffres sont **mesurés** (détail dans `docs-projet/TESTS_DE_CHARGE.md`, § 8).

## Résultat mesuré

| Série (PostgreSQL 16, même machine) | Capacité |
|---|---:|
| Avant : code de `suite3-24-integration`, 1 processus | 200 utilisateurs |
| Après : cette branche, 1 processus | 300 utilisateurs |
| Après : cette branche, 4 processus (`WEB_CONCURRENCY=4`) | 400 utilisateurs |

À 200 utilisateurs (tenu par les trois séries), le 95e centile de l'ensemble passe de 1 300 ms (avant) à 820 ms
(1 processus) et 630 ms (4 processus) ; celui du premier événement des flux de 1 800 ms à 510 ms et 59 ms ; celui de
`GET /api/plans/actifs` de 1 400 ms à 520 ms et 270 ms.

## Ce qui est fait (propositions du § 7 qui ne changent aucune règle)

1. **Réservoir de connexions réglable** : `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_TIMEOUT` (`config.py`,
   `database.configure`), dans `backend/.env.example`, `.env.example` et `docker-compose.yml`. Défauts : 10, 10 et
   10 s (choix de l'application) au lieu de 5, 10 et 30 s : avec une attente courte, une requête sans connexion
   échoue en 10 s au lieu de bloquer le serveur.
2. **Connexion non gardée pendant la route** : `get_own_account` termine sa lecture (`commit`, rien n'est écrit) et
   rend la connexion avant la route. C'était la cause du blocage relevé au § 6 (connexions « idle in transaction »
   tenues pendant que la route attendait un fil).
3. **Lecture commune des flux temps réel** : `LecteurCommun` (`notifications/flux.py`) lit l'état de tous les comptes
   dont un flux est ouvert dans le processus, en une session, une fois par tour (2 s), au lieu d'une lecture par
   flux. À l'ouverture, une lecture pour ce flux seul, comme avant (premier événement immédiat). Une lecture ratée
   ne ferme pas les flux : ils gardent le dernier état et le tour suivant réessaie. Événements inchangés.
4. **Plusieurs processus** : `WEB_CONCURRENCY` (1 par défaut, dans le `Dockerfile` et `docker-compose.yml`). Sur
   PostgreSQL, la préparation de la base au démarrage se fait un processus à la fois (`verrou_demarrage`), et les
   tâches de fond ne tournent que dans le processus qui tient le verrou (`VerrouTaches`, connexion à part, hors du
   réservoir) ; si ce processus s'arrête, un autre reprend au tour suivant. Création de la base tolérante à deux
   processus qui démarrent ensemble. Expliqué dans `docs-projet/INSTALLATION.md`, § 10.
5. **`GET /api/plans/actifs` plus rapide** (et `GET /api/plans`) : réglages, service des rapports, services des
   messages et décisions des PCF et territoires du compte créés ou lus une fois par requête ; les PCF des modules
   lus par leur seul numéro de module, une fois par territoire. 27 requêtes SQL au lieu de 48 pour 4 plans.
6. **Outil de mesure** : `backend/charge/capacite.py` (paliers successifs, arrêt au premier palier dépassé).
7. **CI** : le job `charge` tourne sur un service PostgreSQL 16 avec deux processus `uvicorn`, après un essai des
   verrous sur cette base (échoue si l'essai est sauté). La CI suit les branches `suite4-*` (ligne absente de la base
   `suite3-24-integration`).

## Tests (un par correction ou ajout)

- `tests/test_suite4_charge_code.py` : réglages du réservoir et valeurs par défaut ; connexion rendue après le
  contrôle du compte ; préparation de la base sous le verrou au démarrage ; tâches de fond seulement quand le verrou
  est tenu ; verrous réels sur PostgreSQL (lancé dans le job `charge`, sauté sans base PostgreSQL) ; plans actifs :
  réglages et territoires lus une fois, au plus 4 requêtes de plus par plan, même réponse que le plan lu seul pour
  trois comptes ; PCF par numéro de module ; Compose, Dockerfile, job `charge`, INSTALLATION et TESTS_DE_CHARGE.
- `tests/test_suite4_flux_commun.py` : trois flux ouverts ensemble, une lecture commune par tour ; lecture ratée
  sans coupure ; lecture de plusieurs comptes en une fois.
- `tests/test_suite4_capacite.py` : lecture de la ligne d'ensemble, seuils (2 000 ms, 1 %), arrêt au premier
  palier dépassé, commande Locust.
- Tests mis à jour (même comportement, nouvelle fonction de lecture) : `test_notifications_flux.py`,
  `test_suite2_decisions.py` (flux et positions du suivi).
- `test_suite3_docker.py` : ce test interdisait `DB_POOL_SIZE` et `DB_MAX_OVERFLOW` dans `.env.example`, parce que
  le serveur ne les lisait pas en suite 3. Ils sont de nouveau lus (réservoir réglable) : le test vérifie maintenant
  que chacun correspond à un réglage du serveur.
- Suite complète (SQLite, 6 processus) : 881 réussis, 7 sautés, 1 échec (`test_suite3_docker`, corrigé comme
  ci-dessus) ; après correction, ce fichier et `test_suite4_charge_code.py` : 24 réussis, 1 sauté (essai PostgreSQL,
  lancé dans le job `charge`).

## Points à faire valider

1. **Limites comptées par processus.** Avec plusieurs processus, la limite de 5 flux temps réel par compte et la
   limite des connexions ratées (tâche 21) sont comptées dans chaque processus : avec 4 processus, un compte peut
   ouvrir jusqu'à 20 flux. C'est pourquoi le défaut reste à 1 processus. Faut-il partager ces compteurs (Redis) avant
   de recommander plusieurs processus ?
2. **Valeurs par défaut du réservoir** (10 + 10 connexions, 10 s d'attente) : choix de l'application. Avec 4
   processus : 80 connexions au plus pour `max_connections` = 100 de PostgreSQL.
3. **Ce qui « ne change aucune règle »** : j'ai considéré que les 5 propositions n'en changent aucune (mêmes droits,
   mêmes réponses, mêmes événements). Le passage de 30 s à 10 s d'attente d'une connexion change seulement le moment
   où une requête échoue quand le serveur est saturé.
4. **Mesures sur une seule machine** : le générateur partage les 4 processeurs avec le serveur et la base ; le
   palier de 500 utilisateurs avec 4 processus mesure aussi la machine. Le point 6 du § 7 (générateur sur une autre
   machine, avec PostGIS) reste à faire.
5. **`GET /api/plans/actifs`** garde une médiane de 200 ms malgré moins de requêtes SQL ; la suite de la recherche
   n'a pas été faite dans cette tâche.
6. **Test de la suite 3 modifié** (`test_env_exemple_valeurs_fausses`) : il ne refuse plus `DB_POOL_SIZE` et
   `DB_MAX_OVERFLOW`, puisque le serveur les lit désormais. À confirmer.

## Résultat final

- CI de la branche (exécution 49402052768, commit e441268) : les cinq jobs au vert.
  - `backend` : 882 réussis, 7 sautés.
  - `charge`, sur PostgreSQL 16 avec 2 processus `uvicorn` : essai des verrous sur PostgreSQL, 3 réussis (aucun
    sauté) ; passage court de 20 utilisateurs, 47 requêtes, 0 échec.
  - `frontend`, `sauvegarde`, `docker` : au vert.
