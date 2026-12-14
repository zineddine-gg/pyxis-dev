# Suite 3, tâche 23 : tests de charge

Branche : `suite3-23-charge`, partie de la base de la suite 3 (`suite2-17-documents` + `origin/references-textes`,
commit `04b0f63`). Rien n'est poussé sur `main`. Le code du serveur n'est pas modifié : ce lot ajoute des outils
d'essai, un job de CI, un document et des tests. L'IA n'est pas touchée.

Les mesures et leurs conditions sont dans `docs-projet/TESTS_DE_CHARGE.md`. Tous les chiffres y sont mesurés ;
le scénario, les paliers et le seuil de la CI sont des **choix de l'application** (aucun texte ne les fixe).

## Ce qui est fait

1. **Préparation d'un essai** (`backend/charge/scenario.py`), uniquement par l'API d'un serveur lancé avec le jeu
   de démonstration : 4 plans déclenchés en même temps sur deux communes (El Kseur : C4 avec zone d'évacuation et
   C3 ; Béjaïa : C3 et C7), citoyens d'essai inscrits (`citoyenNNNN@essai-charge.dz`), accord de position des
   comptes en service, recherche des comptes qui lisent la carte du suivi. Relançable sur la même base (plans et
   comptes déjà là repris). Le fichier produit ne contient ni mot de passe ni jeton ; le mot de passe est lu dans
   `CADM_CHARGE_MOT_DE_PASSE`.
2. **Scénario Locust** (`backend/charge/locustfile.py`) : citoyens qui signalent (catégories du référentiel des
   signalements, texte neutre, position sur la carte) et relisent leurs signalements et la situation ; agents en
   service qui envoient leur position GPS sur les plans ; postes de commandement qui relisent la carte du suivi et
   les plans actifs ; écrans qui gardent ouvert le flux temps réel (délai du premier événement mesuré).
3. **Résumé des mesures** (`backend/charge/resume.py`) : tableau Markdown depuis le fichier CSV de Locust, code de
   sortie 1 au-delà du nombre d'échecs permis.
4. **Passage court dans la CI** (job `charge`) : serveur sur SQLite, 20 citoyens, 20 utilisateurs pendant 15 s,
   aucun échec permis ; tableau dans le résumé de l'exécution et artefact `essai-de-charge`.
5. **Mesures** à 50, 100, 200, 300 et 400 utilisateurs (180 s chacun) sur PostgreSQL 16, avec la machine et les
   réglages notés dans le document.
6. `backend/requirements-charge.txt` : Locust 2.48.0, hors de l'image du serveur.

## Ce que montrent les mesures

- 50, 100 et 200 utilisateurs : aucun échec ; à 200, le 95e centile de l'ensemble atteint 1 000 ms.
- 300 et 400 utilisateurs : le serveur se bloque (plus de 40 % d'échecs) et reste sans réponse 144 s (300) et
  jusqu'à 210 s (400) après la fin de l'essai.
- Cause relevée sur le serveur bloqué : les 15 connexions à la base (réglage par défaut de SQLAlchemy) sont tenues
  par des requêtes qui attendent un fil d'exécution, et les 40 fils attendent une connexion.

## Tests ajoutés

`backend/tests/test_suite3_charge.py` (10 tests) : points tirés dans le rayon autour du centre, corps sans texte
libre inventé, catégories présentes dans le référentiel des signalements, adresses d'essai reconnaissables,
préparation complète sur l'application (4 plans, comptes, rien de secret dans le fichier), préparation relancée sur
la même base, corps du scénario acceptés par le serveur (signalement de chaque catégorie, position GPS, carte du
suivi), échec propre sans jeu de démonstration, résumé et seuil d'échecs, présence du job court dans la CI.

## Vérifications

- Premier passage court sur la machine de travail : 2 signalements refusés (422) ; la catégorie
  `point_situation` n'est pas une catégorie de signalement. Corrigé (catégories prises dans le référentiel) et
  vérifié par un test ; passage court suivant sur SQLite : 176 requêtes, 0 échec.
- Passage court raccourci à 15 s (la demande parlait de « quelques secondes ») : 52 requêtes, 0 échec sur la
  machine de travail ; un test vérifie que la durée de la CI reste à 20 s au plus. En 15 s, les écrans ouvrent leur
  flux mais n'en reçoivent pas toujours un premier événement : le passage court vérifie l'ouverture, les mesures du
  § 4 du document couvrent la réception.
- Suite complète sur la machine de travail (SQLite) : 767 réussis, 5 sautés, 0 échec.

## Points à faire valider

1. **Objectif de charge** : aucun nombre d'utilisateurs ni temps de réponse n'est fixé. Il faut une cible (par
   exemple le nombre de citoyens et d'agents attendus sur une commune ou une wilaya pendant un plan) pour juger les
   mesures.
2. **Propositions du § 7 du document** (connexions à la base réglables et attente courte, connexion non gardée
   entre le contrôle du compte et la route, lecture commune des flux temps réel, plusieurs processus, lenteur de
   `GET /api/plans/actifs`) : non appliquées, car elles changent le fonctionnement du serveur. À choisir, puis à
   mesurer avec ces scripts.
3. **Poids et rythmes des utilisateurs simulés** (6 citoyens pour 3 agents, 2 postes, 2 écrans ; une position toutes
   les 5 à 15 s) : choix de l'application, à confronter à l'usage réel.
4. **Code mesuré** : les mesures ont été faites avec le serveur de la branche `suite3-22-docker` (base + correction
   de l'installation sur PostgreSQL neuve), car le serveur de la base seule ne démarre pas sur une base PostgreSQL
   neuve. À refaire sur la branche d'intégration.
5. **Machine de mesure** : générateur, serveur et base sur la même machine de 4 processeurs, sans PostGIS. Une
   mesure sur une machine proche du déploiement, générateur à part, reste à faire.
6. **Job `charge` sur SQLite** : pour cette branche seule ; après l'intégration, il pourra passer sur PostgreSQL.

## Résultat final

- CI de la première version (exécution 49353433625, commit abf849f) : job `charge` au vert (30 utilisateurs,
  60 s, 183 requêtes, 0 échec), `frontend` et `backend` au vert (767 réussis, 5 sautés).
- CI après le raccourcissement : à compléter.
