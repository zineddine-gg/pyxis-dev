# Tâche 100 : ce qui doit être prêt avant de soumettre ou d'approuver le plan

Branche `suite13-100-plan-pret`, partie de `main` (`0d01fb1`). `main` n'est pas touché. Décret 19-59, art. 9 et 10.

## Ce qui change

- **Trois contrôles de plus avant la soumission**, tous bloquants :
  - CC-13 : au moins une zone à risque sur la carte ;
  - CC-14 : l'historique des catastrophes est rempli, ou le SG déclare « aucune catastrophe connue » ;
  - CC-15 : la synthèse de l'analyse des risques est écrite (ou dictée), ou jointe en PDF ou en image.
- **Écran du SG** (page « Plan ORSEC ») : un encadré « Avant de soumettre le plan » dit ce qui est prêt et ce qui manque, avec
  les liens vers la carte et l'historique, le bouton de déclaration, et la synthèse (phrases toutes faites, dictée, fichier).
  L'autorité voit le même encadré, en lecture, avant d'approuver.
- **Plan imprimé** : la synthèse est dans les annexes, sous « الدراسة التحليلية الملخصة للأخطار » (11أ commune, 12أ wilaya),
  sur autant de feuilles qu'il faut. La déclaration « aucune catastrophe connue » s'imprime à la fiche 01. Les deux sont aussi
  dans l'export du serveur.
- **Approbation** : le scan de la délibération est obligatoire, et sa date ne peut pas être avant l'ouverture de cette version
  du plan (jour d'Alger). Le jour même est accepté.
- **Plan déjà approuvé** : pas bloqué. Le visa du wali passe comme avant.
- `scripts/plan_serveur.py` prépare tout cela avec des documents marqués « SPÉCIMEN ».

Les routes sont dans un fichier à part, `redaction/preparation_router.py`, car `redaction/router.py` est réservé à Claude Code.

## Tests

- Nouveau : `tests/test_suite13_plan_pret.py` (16 tests).
- Lancés avec les 19 fichiers voisins : **279 réussis, 0 échec**. `tsc` propre, `lint` : les 3 avertissements déjà là.
  Puis `test_suite4_tests_ecran.py` (11 réussis) : les scripts de `tests-ecran/` préparent maintenant le plan, comme le SG.
- Pas essayé dans un vrai navigateur (aucun ici) : à regarder une fois, l'encadré du SG et la feuille de la synthèse.

## Points à valider

1. **Commune sans zone à elle** : une zone qui couvre toute la wilaya compte aussi, comme sur la carte de la fiche 01.
2. **Nouvelle version du plan** : le texte de la synthèse est repris de la version en vigueur, le SG le corrige. Le document
   joint et la déclaration, eux, sont à refaire.
3. **Plan soumis avant cette règle** : s'il manque quelque chose, l'autorité ne peut plus l'approuver ; elle le renvoie au SG,
   et le message le dit.
4. **Synthèse jointe en PDF** : le navigateur ne peut pas l'imprimer dans le plan. La feuille écrit « الخلاصة مرفقة بالمخطط في
   وثيقة مستقلة » ; il faut l'imprimer à part. Une image, elle, est imprimée.
5. **Longueur de la synthèse** : 30 à 6 000 caractères (choix de l'application).
6. **Les deux arrêtés** (désignation, approbation) restent facultatifs, comme avant.

## Fichiers partagés modifiés

`backend/app/core/database.py`, `backend/app/core/messages_ar.py` (à la fin), `backend/app/main.py`,
`frontend/src/application/i18n/index.ts`, `traductions.ts`, `suite7.ts`, `frontend/src/domain/saisie.ts`,
`frontend/src/data/sprint3Api.ts`, `frontend/src/application/sprint3.ts`.
