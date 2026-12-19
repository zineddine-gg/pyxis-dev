# Suite 11, tâche 81 : test de sécurité des routes de la zone d'évacuation

Branche `suite11-81-securite-zone`, partie de `suite10-80-integration` à a557a51. `main` n'est pas touché.

## Ce qui est fait
- La correction était déjà poussée sur `suite10-80-integration` (commit 495dde5, fusionné dans a557a51) : les 3 routes
  `GET /api/zone-evacuation/demandes/{demande_id}`, `/plans/{plan_id}` et `/declenchement` sont dans
  `ROUTES_TOUT_COMPTE`, avec leur motif (droits contrôlés dans `ZoneEvacuationService`).
- Rien n'est refait ici : la tâche vérifie seulement que le test passe sur cette base. Toute la suite 11 part de a557a51.

## Tests
- `tests/test_suite3_securite.py` : **33 réussis**.

## Fichiers d'IA modifiés
- Aucun.

## Points à valider
- Aucun.
