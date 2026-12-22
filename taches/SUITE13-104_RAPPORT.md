# Tâche 104 : les mesures du relèvement qui disparaissaient

Branche `suite13-104-releve-mesures`, partie de `main` (`0d01fb1`). `main` n'est pas touché. Décret 19-59, art. 18 ;
loi 24-04, art. 80.

## Ce qui change

- **Les quatre mesures des textes sont toujours affichées.** Si aucun module mobilisé ne peut en suivre une, elle porte
  l'étiquette « Non attribuée ». C'était le cas du soutien psychologique après un feu de forêt.
- **L'autorité qui conduit le plan désigne alors un module déjà mobilisé.** La liste ne propose que ceux-là, et le serveur
  refuse tout autre module. Aucun module n'est ajouté au plan.
- Le module désigné est prévenu. Il suit la mesure comme les autres : son PCF l'engage, puis il la déclare en cours et faite.
- **Le rapport de levée** (écran et PDF) reprend l'état de chaque mesure, y compris « Non attribuée ».

## Tests

- Nouveau : `tests/test_suite13_releve_attribution.py` (7 tests).
- Lancés avec les 11 fichiers voisins : **117 réussis, 0 échec**. `tsc` propre, `lint` : les 3 avertissements déjà là. Pas
  essayé dans un vrai navigateur.
- Deux anciens tests disaient l'inverse (« la mesure n'apparaît pas ») : ils disent maintenant « non attribuée ».

## Points à valider

1. **L'autorité peut changer d'avis** pendant le relèvement. Le module remplacé garde sa ligne s'il avait commencé.
2. **Désignation possible seulement quand la mesure n'a pas son module habituel.** Sinon, rien à désigner.
3. **La levée n'est pas bloquée** par une mesure non attribuée : aucun texte ne le demande.
4. **Main courante** : la désignation est dans le journal, mais pas encore dans la main courante du plan. Il faut une ligne
   dans `plans/main_courante.py`, réservé à Claude Code : `"RELEVE_MODULE_DESIGNE": ("module", "Module chargé d'une mesure
   de relèvement")`.
5. L'avis au module désigné utilise l'événement existant `CHANGEMENT_PHASE`, car `notifications/service.py` est réservé.

## Fichiers partagés modifiés

`backend/app/core/messages_ar.py` (à la fin), `backend/app/modules/rapports/pdf.py`, `frontend/src/application/i18n/index.ts`,
`frontend/src/data/sprint3Api.ts`, `frontend/src/domain/redaction.ts`.
