# Tâche 6 de la suite : documentation des lots L1 à L6 (branche `suite-6-documentation`)

## Ce qui est fait

Nouveau fichier `docs-technique/LOTS_L1_L6.md`, pour le front, le back et le pôle IA. Pour chaque lot :
- les modules ajoutés ou touchés ;
- les routes (méthode, chemin, qui peut l'appeler) ;
- les tables, les colonnes ajoutées et les index ;
- les événements de notification ;
- les écrans ;
- les réglages de l'administrateur et les tâches périodiques ;
- les choix de l'application (ce qui ne vient pas du décret 19-59 ni de la loi 24-04).

La doc a été écrite à partir du code de `main` : docstrings des services (où les droits sont contrôlés),
`_ADDED_COLUMNS`, `Evenement`, `permissions.py`, `worker.py`, routes relevées dans l'application elle-même. Les
rapports L3, L5 et L6 ont été relus, puis recoupés avec le code. Sur un point, la doc suit le code plutôt que le
rapport L3 : le PDF d'une alerte (`GET /api/alertes-autorite/{id}/pdf`) est lisible par tous les lecteurs de
l'alerte, pas seulement par le wali.

Aucun code de l'application n'est modifié.

## Test

Nouveau : `backend/tests/test_documentation_lots.py` (6 tests). Il vérifie :
- que chaque route citée dans le document existe dans l'application ;
- que la route retirée par L1 n'existe plus ;
- que toutes les routes des modules ajoutés par un lot sont documentées ;
- que chaque événement de notification cité existe dans `Evenement`, et chaque action du journal citée dans le code ;
- que les tables existent, et que chaque colonne citée est dans `_ADDED_COLUMNS` ;
- que les droits et les tâches périodiques cités existent.

Le test a été vérifié en cassant le document exprès (une route, un événement, une colonne) : il échoue bien.

Résultats :
- ciblés : `test_documentation_lots.py` 6 passed ;
- suite complète : voir la dernière ligne de ce rapport.

## Choix faits

- Le document ne recopie pas les rapports des lots : il dit ce que fait le code aujourd'hui, y compris les corrections
  de la relecture du 12/12 et les choix validés en tête de `taches/SUITE.md`.
- Il décrit `main`. Les changements des branches `suite-1` à `suite-5` (par exemple le wali qui décide sur les plans
  rattachés, tâche 3, ou l'événement `DECISION_AUTORITE_ENGLOBANTE`) n'y sont pas encore : ils seront ajoutés à la
  réunion des branches (tâche 12), et le test le rappellera si une route manque.

## Points à faire valider

1. Le PDF d'une mise en alerte est lisible par tout lecteur de l'alerte (droit `plan:lire`), pas seulement par le wali.
   C'est ce que fait le code. Faut-il le réserver au wali ?
2. La liste « candidats » d'une délégation (L2) propose les rôles SG, directeur de module et responsable de module
   (`ROLES_DELEGUES`). La docstring parle de « suppléant d'un module » pour le responsable : le mot est à confirmer.
3. Le reste de L1 noté dans le rapport L3 est toujours ouvert : un plan d'exercice actif empêche encore de déclencher le
   plan réel du même type sur le territoire (`uq_plan_actif_type`).

## Résultat de la suite complète

`backend`, `pytest -n 4` : **658 passed, 4 skipped** (dont les 6 nouveaux tests). Front : aucun fichier touché.
