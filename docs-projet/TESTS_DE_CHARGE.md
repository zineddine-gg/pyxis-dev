# Tests de charge du serveur CADM

Suite 3, tâche 23. Ce document ne donne que des chiffres **mesurés**, avec la machine et les réglages de la mesure.
Aucun texte ne fixe un nombre d'utilisateurs ou un temps de réponse à tenir : le scénario, les paliers et les seuils
de la CI sont des **choix de l'application**, à faire valider (voir `taches/SUITE3-23_RAPPORT.md`).

## 1. Outils

| Fichier | Rôle |
|---|---|
| `backend/charge/scenario.py` | prépare un serveur lancé, uniquement par l'API : plans déclenchés, citoyens d'essai, accord de position des comptes en service ; écrit `essai-charge.json` (sans mot de passe ni jeton) |
| `backend/charge/locustfile.py` | scénario Locust (quatre sortes d'utilisateurs, ci-dessous) |
| `backend/charge/resume.py` | tableau Markdown des mesures Locust, code de sortie 1 au-delà du nombre d'échecs permis |
| `backend/charge/capacite.py` | suite 4, tâche 30 : paliers d'utilisateurs l'un après l'autre et capacité mesurée (§ 8) |
| `backend/requirements-charge.txt` | Locust 2.48.0, hors de l'image du serveur |
| job `charge` de `.github/workflows/ci.yml` | passage court à chaque exécution de la CI (§ 5) |

Lancer un essai :

```bash
cd backend
pip install -r requirements-charge.txt
# Le serveur essayé doit avoir été démarré avec DEMO_PASSWORD (jeu de démonstration).
export CADM_CHARGE_MOT_DE_PASSE='même valeur que DEMO_PASSWORD'
python -m charge.scenario --serveur http://127.0.0.1:8000 --citoyens 60 --sortie essai-charge.json
PYTHONPATH=. CADM_CHARGE_ESSAI=essai-charge.json locust -f charge/locustfile.py --host http://127.0.0.1:8000 \
  --headless -u 100 -r 10 --run-time 180s --csv essai --only-summary
python charge/resume.py essai_stats.csv
```

N'essayez jamais un serveur en service : la préparation déclenche de vrais plans et crée des comptes.

## 2. Scénario

Préparation (identique pour toutes les mesures ci-dessous) :

- 4 plans déclenchés en même temps : El Kseur (C4 avec zone d'évacuation, C3) et Béjaïa (C3, C7) ;
- 60 citoyens d'essai inscrits (30 par commune), adresses `citoyenNNNN@essai-charge.dz` ;
- 28 comptes en service sur ces plans (14 par commune : PCO et PCF des modules mobilisés), avec l'accord de
  position pour envoyer un GPS ; 24 comptes qui lisent la carte du suivi.

Utilisateurs simulés (poids relatif et attente entre deux actions, choix de l'application) :

| Utilisateur | Poids | Attente | Actions |
|---|---:|---|---|
| Citoyen | 6 | 5 à 20 s | signaler (motif du référentiel, position sur la carte) ; relire ses signalements ; relire la situation de sa commune |
| Agent en service | 3 | 5 à 15 s | envoyer une position GPS |
| Poste de commandement | 2 | 10 à 20 s | relire la carte du suivi d'un plan ; relire les plans actifs |
| Écran ouvert | 2 | 1 à 3 s | garder ouvert le flux en temps réel des notifications 20 s, puis le rouvrir ; mesure du délai jusqu'au premier événement |

Chaque utilisateur se connecte une fois au début (`connexion`). Plusieurs utilisateurs simulés partagent un même
compte quand il y a plus d'utilisateurs que de comptes.

## 3. Machine et réglages de la mesure (14 décembre 2026)

| Élément | Valeur |
|---|---|
| Machine | conteneur Linux (noyau 6.18), 4 processeurs virtuels Intel Xeon à 2,30 GHz, 15 Go de mémoire |
| Serveur | un seul processus `uvicorn` (comme la commande de `backend/Dockerfile`), Python 3.13.18, FastAPI 0.168.0, uvicorn 0.56.0, SQLAlchemy 2.1.10, psycopg 3.3.10 |
| Code du serveur | branche `suite3-22-docker` (commit `84b484e`) : la base de la suite 3 plus la correction de la tâche 22, sans laquelle le serveur ne démarre pas sur une base PostgreSQL neuve |
| Base | PostgreSQL 16.15 sur la même machine, sans PostGIS, base neuve au début de la série ; réglages de connexion par défaut de SQLAlchemy (5 connexions + 10 en dépassement, attente 30 s) |
| Redis, IA, dictée | non lancés |
| Générateur | Locust 2.48.0 **sur la même machine** que le serveur et la base (il leur prend du processeur) |
| Montée | 10 utilisateurs de plus par seconde, puis 180 s au palier |
| Ordre | 50, 100, 200, 400, 300 utilisateurs, sur la même base (les signalements et positions s'ajoutent d'un palier à l'autre : 531 signalements et 1 528 positions à la fin) |

Processeur du serveur : somme du temps système et utilisateur du processus `uvicorn`, relevée toutes les 5 s
(100 % = un processeur entier).

## 4. Résultats mesurés

Temps en millisecondes, mesurés par Locust du côté du client.

### 50 utilisateurs : 0 échec

| Requête | Nombre | Échecs | Médiane | 95e centile | Maximum | Requêtes/s |
|---|---:|---:|---:|---:|---:|---:|
| GPS : envoyer une position | 198 | 0 | 49 | 110 | 400 | 1.1 |
| citoyen : mes signalements | 120 | 0 | 46 | 72 | 86 | 0.7 |
| citoyen : signaler | 74 | 0 | 120 | 280 | 602 | 0.4 |
| citoyen : situation | 137 | 0 | 130 | 230 | 445 | 0.8 |
| connexion | 50 | 0 | 720 | 900 | 932 | 0.3 |
| flux : ouverture | 48 | 0 | 11 | 26 | 31 | 0.3 |
| flux : premier événement | 40 | 0 | 22 | 71 | 74 | 0.2 |
| poste : carte du suivi | 76 | 0 | 68 | 130 | 514 | 0.4 |
| poste : plans actifs | 22 | 0 | 250 | 470 | 674 | 0.1 |
| **Ensemble** | 765 | 0 | 60 | 600 | 932 | 4.2 |

Processeur du serveur : 20 % en moyenne, 256 % au plus ; mémoire : 284 Mo au plus.

### 100 utilisateurs : 0 échec

| Requête | Nombre | Échecs | Médiane | 95e centile | Maximum | Requêtes/s |
|---|---:|---:|---:|---:|---:|---:|
| GPS : envoyer une position | 413 | 0 | 49 | 120 | 743 | 2.3 |
| citoyen : mes signalements | 254 | 0 | 53 | 120 | 683 | 1.4 |
| citoyen : signaler | 120 | 0 | 120 | 490 | 822 | 0.7 |
| citoyen : situation | 270 | 0 | 130 | 270 | 787 | 1.5 |
| connexion | 100 | 0 | 760 | 1200 | 1644 | 0.6 |
| flux : ouverture | 92 | 0 | 12 | 51 | 82 | 0.5 |
| flux : premier événement | 80 | 0 | 23 | 120 | 249 | 0.4 |
| poste : carte du suivi | 139 | 0 | 70 | 180 | 518 | 0.8 |
| poste : plans actifs | 42 | 0 | 240 | 780 | 1039 | 0.2 |
| **Ensemble** | 1510 | 0 | 66 | 690 | 1644 | 8.4 |

Processeur du serveur : 39 % en moyenne, 275 % au plus ; mémoire : 288 Mo au plus.

### 200 utilisateurs : 0 échec, temps qui s'allongent

| Requête | Nombre | Échecs | Médiane | 95e centile | Maximum | Requêtes/s |
|---|---:|---:|---:|---:|---:|---:|
| GPS : envoyer une position | 786 | 0 | 67 | 640 | 1957 | 4.4 |
| citoyen : mes signalements | 512 | 0 | 72 | 860 | 2048 | 2.8 |
| citoyen : signaler | 276 | 0 | 170 | 910 | 1805 | 1.5 |
| citoyen : situation | 490 | 0 | 170 | 790 | 2543 | 2.7 |
| connexion | 200 | 0 | 890 | 1600 | 2177 | 1.1 |
| flux : ouverture | 166 | 0 | 18 | 230 | 925 | 0.9 |
| flux : premier événement | 138 | 0 | 38 | 1100 | 2865 | 0.8 |
| poste : carte du suivi | 269 | 0 | 92 | 640 | 1877 | 1.5 |
| poste : plans actifs | 89 | 0 | 330 | 1300 | 1878 | 0.5 |
| **Ensemble** | 2926 | 0 | 120 | 1000 | 2865 | 16.3 |

Processeur du serveur : 78 % en moyenne, 301 % au plus ; mémoire : 295 Mo au plus.

### 300 et 400 utilisateurs : le serveur se bloque

| Palier | Requêtes | Échecs | Médiane | 95e centile | Maximum | Processeur moyen |
|---|---:|---:|---:|---:|---:|---:|
| 400 utilisateurs | 792 | 332 | 920 | 141 000 | 143 138 | 35 % |
| 300 utilisateurs | 800 | 334 | 810 | 142 000 | 143 903 | 35 % |

À ces deux paliers, le serveur traite **moins** de requêtes qu'à 200 utilisateurs et son processeur est **moins**
occupé : il attend. Les échecs sont des erreurs 500 (`QueuePool limit of size 5 overflow 10 reached, connection
timed out`), des connexions coupées (`Connection reset by peer`) et des flux qui n'ont rien reçu en 50 s. Après la
fin de l'essai, le serveur ne répondait plus, même à `/api/health` : après le palier de 400, il a de nouveau répondu
210 s après la fin (le moment exact du retour n'a pas été relevé) ; après le palier de 300, il a répondu de
nouveau 144 s après la fin (relevé toutes les 10 s environ).

## 5. Passage court dans la CI

Suite 4, tâche 30 : le job tourne désormais sur **PostgreSQL 16** (service de la CI) avec **deux processus**
`uvicorn` ; il essaie d'abord les verrous des processus multiples sur cette base. Le texte ci-dessous décrit la
version de la suite 3.

Le job `charge` démarre le serveur sur **SQLite** avec le jeu de démonstration, prépare 20 citoyens et lance 20
utilisateurs pendant 15 s (chaque écran garde son flux ouvert 5 s) ; il échoue s'il y a un seul échec. Il vérifie que le scénario marche de bout en bout, pas
la tenue en charge : ses chiffres (publiés dans le résumé de l'exécution et dans l'artefact `essai-de-charge`) ne
sont pas comparables à ceux du § 4. Sur la machine de travail, ce passage a donné 52 requêtes et 0 échec ; sur la CI, une première version plus longue
(30 utilisateurs, 60 s, exécution 49353433625) a donné 183 requêtes et 0 échec.

SQLite est utilisé parce que, sur cette branche seule, le serveur ne s'installe pas sur une base PostgreSQL neuve
(défaut corrigé par la tâche 22) ; après l'intégration, le job pourra utiliser PostgreSQL.

## 6. Goulets d'étranglement observés

1. **Connexions à la base épuisées, puis blocage (dès 300 utilisateurs).** Le relevé des piles du serveur bloqué
   (py-spy) montre les 40 fils d'exécution de FastAPI tous en attente d'une connexion, pendant que les 15 connexions
   de SQLAlchemy sont « idle in transaction » côté PostgreSQL : elles sont tenues par des requêtes dont la suite
   attend un fil libre. D'après ce relevé, une requête passe deux fois par les fils (contrôle du compte, puis la
   route) et garde sa connexion entre les deux. Au relevé : 26 fils attendaient pour ouvrir un flux temps réel, 10 pour une connexion
   d'utilisateur, 4 pour un contrôle de compte. Le délai d'attente de 30 s fait durer le blocage bien après la fin
   de la charge.
2. **Connexion des utilisateurs.** C'est la requête la plus lente dès 50 utilisateurs (médiane 720 ms, 890 ms à
   200), à cause du calcul du mot de passe haché, fait exprès pour être coûteux ; elle occupe un fil pendant ce temps.
3. **Flux temps réel.** Chaque flux ouvert relit la base toutes les 2 s, sur un fil et une connexion pris à chaque
   fois : à 200 utilisateurs (environ 30 écrans ouverts), le 95e centile du premier événement passe de 71 ms (50
   utilisateurs) à 1 100 ms.
4. **Plans actifs.** `GET /api/plans/actifs` est la lecture la plus lente (médiane 250 ms à 50 utilisateurs, 330 ms
   à 200), alors qu'il n'y a que 4 plans.
5. **Un seul processus.** Le serveur tourne dans un seul processus `uvicorn` ; le processeur moyen reste sous un
   processeur entier même à 200 utilisateurs.

## 7. Propositions (suite 3)

Suite 4, tâche 30 : les points 1 à 5 sont appliqués et mesurés (§ 8) ; le point 6 reste à faire. Texte d'origine :

1. Rendre réglables la taille et l'attente des connexions à la base (variables d'environnement), avec plus de
   connexions que de fils d'exécution, ou moins de fils que de connexions, et une attente courte (quelques
   secondes) pour échouer vite au lieu de bloquer.
2. Ne pas garder la connexion de la base entre le contrôle du compte et la route (contrôle et route dans le même
   passage, ou session fermée après le contrôle).
3. Flux temps réel : une seule lecture de la base par processus toutes les 2 s pour tous les flux ouverts (au lieu
   d'une par flux), ou un avis poussé (PostgreSQL `LISTEN/NOTIFY` ou Redis, déjà présent dans Docker Compose).
4. Plusieurs processus `uvicorn` (par exemple un par processeur). À noter : la limite de flux par compte et la
   limite des connexions ratées (tâche 21) sont comptées par processus.
5. Chercher pourquoi `GET /api/plans/actifs` prend plus de 200 ms pour 4 plans (nombre de requêtes à la base).
6. Mesurer de nouveau avec le générateur sur une autre machine que le serveur, sur une machine proche de celle du
   déploiement, avec PostGIS.


## 8. Suite 4, tâche 30 : capacité mesurée avant et après les propositions 1 à 5

Aucune cible n'est fixée (décision de la suite 4). La **capacité** est le plus grand nombre d'utilisateurs simulés
pour lequel, sur tout le palier, le 95e centile de l'ensemble des requêtes reste à 2 000 ms ou moins et les échecs à
1 % ou moins (`charge/capacite.py`). Tous les chiffres ci-dessous sont mesurés ; aucun n'est estimé.

### 8.1 Ce qui a changé dans le serveur

| Proposition (§ 7) | Ce qui est fait |
|---|---|
| 1. Réservoir de connexions | `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_TIMEOUT` (défauts : 10, 10, 10 s, au lieu de 5, 10, 30 s) |
| 2. Connexion gardée pendant la route | le contrôle du compte termine sa lecture et rend la connexion avant la route |
| 3. Flux temps réel | une seule lecture de la base par tour (2 s) et par processus pour tous les flux ouverts ; une lecture à l'ouverture d'un flux, comme avant, pour que le premier événement parte tout de suite |
| 4. Plusieurs processus | `WEB_CONCURRENCY` (1 par défaut) ; préparation de la base un processus à la fois et tâches de fond dans un seul processus (verrous de PostgreSQL) |
| 5. `GET /api/plans/actifs` | réglages, services et territoires du compte lus une fois par requête au lieu d'une fois par plan : **27 requêtes SQL au lieu de 48** pour 4 plans (compté sur la base des tests) ; mêmes réponses (test qui compare chaque plan de la liste au plan lu seul) |

Aucune règle de l'application ne change : mêmes droits, mêmes réponses, mêmes événements des flux. Avec plusieurs
processus, les limites comptées en mémoire (flux par compte, connexions ratées) sont comptées par processus (point
à faire valider dans `taches/SUITE4-30_RAPPORT.md`).

### 8.2 Machine et réglages (14 décembre 2026)

| Élément | Valeur |
|---|---|
| Machine | la même qu'au § 3 : conteneur Linux, 4 processeurs virtuels, 15 Go de mémoire |
| Logiciels | Python 3.13.18, FastAPI 0.168.0, uvicorn 0.56.0, SQLAlchemy 2.1.10, psycopg 3.3.10, Locust 2.48.0 |
| Base | PostgreSQL 16.15 sur la même machine, sans PostGIS, `max_connections` = 100, **une base neuve par série** |
| Code « avant » | `suite3-24-integration` (commit `0f60e6a`), réglages de connexion de SQLAlchemy (5 + 10, 30 s), 1 processus |
| Code « après » | `suite4-30-charge` (commit `183ee7c`), réglages par défaut (10 + 10, 10 s), 1 puis 4 processus |
| Générateur | Locust **sur la même machine** que le serveur et la base, un seul processus |
| Préparation | `charge/scenario.py --citoyens 60` (même scénario qu'au § 2) |
| Paliers | montée de 10 utilisateurs par seconde, puis 120 s au palier ; paliers l'un après l'autre sur la même base, arrêt au premier palier qui dépasse |

### 8.3 Capacité

| Série | Capacité mesurée | Premier palier dépassé |
|---|---:|---|
| Avant (1 processus) | **200 utilisateurs** | 250 : 26,1 % d'échecs, 95e centile 109 000 ms (serveur bloqué) |
| Après, 1 processus | **300 utilisateurs** | 400 : 18,5 % d'échecs (attente d'une connexion à la base au-delà de 10 s), 95e centile 76 000 ms |
| Après, 4 processus | **400 utilisateurs** | 500 : 95e centile 3 500 ms, 3 échecs sur 6 230 |

Ensemble des requêtes, par palier (temps en millisecondes, mesurés par Locust du côté du client) :

**Avant, 1 processus**

| Utilisateurs | Requêtes | Échecs | Médiane | 95e centile | Maximum | Requêtes/s |
|---:|---:|---:|---:|---:|---:|---:|
| 50 | 558 | 1 (0,2 %) | 54 | 750 | 1 348 | 4,5 |
| 100 | 1 118 | 0 | 57 | 670 | 820 | 8,6 |
| 150 | 1 718 | 0 | 62 | 730 | 1 767 | 12,7 |
| 200 | 2 284 | 0 | 85 | 1 300 | 2 351 | 16,3 |
| 250 | 717 | 187 (26,1 %) | 830 | 109 000 | 120 536 | 5,1 |

À 250 utilisateurs : erreurs 500 à la connexion et sur la carte du suivi, connexions coupées, flux sans réponse ;
le serveur traite moins de requêtes qu'à 200 (même blocage qu'au § 4).

**Après, 1 processus**

| Utilisateurs | Requêtes | Échecs | Médiane | 95e centile | Maximum | Requêtes/s |
|---:|---:|---:|---:|---:|---:|---:|
| 50 | 558 | 0 | 52 | 730 | 1 046 | 4,5 |
| 100 | 1 113 | 0 | 55 | 660 | 820 | 8,6 |
| 150 | 1 713 | 1 (0,1 %) | 63 | 690 | 971 | 12,7 |
| 200 | 2 326 | 3 (0,1 %) | 75 | 820 | 1 578 | 16,6 |
| 250 | 2 949 | 0 | 91 | 1 200 | 3 436 | 20,3 |
| 300 | 3 572 | 3 (0,1 %) | 170 | 1 700 | 4 021 | 23,8 |
| 400 | 1 673 | 310 (18,5 %) | 2 200 | 76 000 | 115 948 | 10,5 |

À 400 utilisateurs : 596 erreurs « QueuePool limit of size 10 overflow 10 reached, connection timed out, timeout
10.00 » dans le journal du serveur ; les connexions d'utilisateurs ratées entraînent ensuite des 401.

**Après, 4 processus**

| Utilisateurs | Requêtes | Échecs | Médiane | 95e centile | Maximum | Requêtes/s |
|---:|---:|---:|---:|---:|---:|---:|
| 50 | 544 | 0 | 51 | 970 | 2 046 | 4,4 |
| 100 | 1 130 | 0 | 52 | 640 | 849 | 8,7 |
| 150 | 1 719 | 0 | 55 | 630 | 934 | 12,7 |
| 200 | 2 340 | 0 | 60 | 630 | 903 | 16,7 |
| 250 | 2 976 | 0 | 61 | 690 | 1 852 | 20,5 |
| 300 | 3 615 | 0 | 59 | 660 | 951 | 24,1 |
| 400 | 4 984 | 0 | 73 | 690 | 2 128 | 31,1 |
| 500 | 6 230 | 3 (0,05 %) | 99 | 3 500 | 9 003 | 36,6 |

Processeur des processus du serveur (somme utilisateur + système, relevée toutes les 5 s, 100 % = un processeur
entier) sur toute la série : avant 45 % en moyenne et 299 % au plus ; après, 1 processus : 68 % et 293 % ; après,
4 processus : 88 % et 320 %. À 500 utilisateurs, le serveur, la base et le générateur se partagent les 4
processeurs de la même machine : ce palier mesure aussi la machine, pas seulement le serveur.

### 8.4 Détail à 200 utilisateurs (palier tenu par les trois séries)

| Requête | Avant : médiane / 95e | Après, 1 processus | Après, 4 processus |
|---|---:|---:|---:|
| GPS : envoyer une position | 58 / 980 | 53 / 320 | 47 / 87 |
| citoyen : mes signalements | 61 / 760 | 61 / 660 | 56 / 100 |
| citoyen : signaler | 65 / 1 000 | 57 / 550 | 48 / 100 |
| citoyen : situation | 150 / 1 200 | 130 / 510 | 130 / 180 |
| connexion | 790 / 1 900 | 730 / 1 300 | 660 / 830 |
| flux : ouverture | 14 / 520 | 12 / 150 | 11 / 28 |
| flux : premier événement | 40 / 1 800 | 26 / 510 | 21 / 59 |
| poste : carte du suivi | 84 / 970 | 75 / 600 | 68 / 120 |
| poste : plans actifs | 270 / 1 400 | 200 / 520 | 200 / 270 |
| **Ensemble** | 85 / 1 300 | 75 / 820 | 60 / 630 |

### 8.5 Limites de ces mesures

- Le générateur tourne sur la même machine que le serveur et la base (point 6 du § 7, toujours à faire).
- Une seule série par réglage : les écarts de quelques dizaines de millisecondes ne sont pas significatifs.
- `GET /api/plans/actifs` reste la lecture la plus lente (médiane 200 ms) malgré moins de requêtes SQL : le reste
  du temps n'a pas été cherché dans cette tâche.
- La connexion reste la requête la plus lente (calcul voulu du mot de passe haché).
