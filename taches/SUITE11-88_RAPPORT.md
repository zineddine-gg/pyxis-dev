# Suite 11, tâche 88 : chiffres sur les onglets du plan, tableau des modules trié par urgence (P2.1 et P2.3)

Branche `suite11-88-chiffres-tri-modules`, partie de `suite11-87-rafraichissement-erreurs`. `main` n'est pas touché.

## P2.1 : un chiffre sur les onglets et les vues de l'espace du plan
- Nouveau `pro/badgesEspace.tsx` : mêmes données que les compteurs du menu (`MenuBadge`) :
  - vue « Alertes » (PCO) : alertes à vérifier (Protection civile) ou renforts demandés au module (autres modules) ;
  - vue « Interventions » (PCF de la Protection civile) : renforts à valider ;
  - vue « Demandes de la Protection civile » : demandes sur lesquelles le compte peut agir ;
  - vues « Retards » et « Comptes rendus » : comptes rendus en retard du plan ;
  - vue « Évacuations » : évacuations non faites (anomalies) encore à traiter.
- Chaque onglet du menu de l'espace montre la **somme** des chiffres de ses vues (une même liste n'est comptée qu'une
  fois). Chaque chiffre a une phrase lue par les lecteurs d'écran (« 3 comptes rendus en retard »), cachée à l'écran.
- Un compteur n'est chargé que pour une vue que le compte voit ; un refus du serveur n'affiche rien.

## P2.3 : tableau des modules trié par urgence
- Ordre : **hors de contrôle** (une intervention du module l'est), puis **renfort sans réponse depuis plus de 30 min**
  (à valider ou envoyé), puis **point de situation en retard** ; chaque module en haut porte un badge qui dit pourquoi.
- Les modules sans rien à signaler sont **repliés sur une ligne** (« M3 · Santé — rien à signaler »), le détail
  s'ouvre au clic ; les **modules libérés en bas**, repliés aussi.
- Serveur : `point_en_retard` ajouté à chaque module du tableau (`PointSituationService.modules_en_retard`), selon
  les règles du rappel, inchangées : en urgence, seulement la Protection civile du territoire du plan ; en relèvement,
  chaque module mobilisé ; retard = plus d'un intervalle (réglé par l'administrateur) depuis le dernier point ou le
  déclenchement.
- L'heure de référence du tri est celle du serveur (`genere_le`), pas celle du téléphone.

## Tests
- `test_d38_tableau_situation` (1 test ajouté : point en retard pour la Protection civile seulement, puis plus de
  retard après un point), `test_main_courante`, `test_gravite_plusieurs_plans`, `test_deux_phases`,
  `test_traductions_suite5`, `test_lint_suite11`, `test_suite2_arabe`, `test_pages_legales` : **66 réussis**.
- Écran : `tsc -b --noEmit` sans erreur ; `oxlint` : seulement les 2 avertissements déjà présents d'`AssistantPage`.

## Fichiers d'IA modifiés
- Aucun.

## Points à valider
- « Renfort de plus de 30 min » compte les renforts encore sans réponse (à valider par le PCF, ou envoyés au module
  qui doit répondre). Un renfort accepté ou refusé ne compte plus.
