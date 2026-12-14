# Suite 4, tâche 28 : textes (fiche 05, guide de l'art. 13, priorités de l'art. 68)

Branche : `suite4-28-textes`, partie de `suite3-24-integration`. Rien n'est poussé sur `main`. L'IA n'est pas
touchée ; les 13 modules et les 2 phases (urgence / relèvement) ne changent pas. Aucune règle de l'application ne
change : la tâche ajoute des textes et un affichage.

## Ce qui est fait

1. **Fiche 05 du document du plan (décret 19-59, art. 17).** Le paragraphe d'introduction de la partie « 5.ب » est
   réécrit, en arabe comme tout le document du plan (`CanevasFeuilles.tsx`, `F05Releve`) :
   « التقييم والمراقبة ليسا مرحلة ثالثة : يتمان طوال المخطط، من التفعيل إلى الرفع، في مرحلتي الطوارئ والتعافي (المادة 17
   من المرسوم التنفيذي رقم 19-59) ». En français : l'évaluation et le contrôle ne sont pas une troisième phase ; ils se
   font pendant tout le plan, du déclenchement à la levée, dans les phases d'urgence et de relèvement. La fiche garde
   ses deux parties (5.أ urgence, 5.ب relèvement), sans « 5.ج ».
2. **Guide de l'art. 13 (`AUDIT_CONFORMITE.md`).** La ligne de l'art. 13 dit maintenant : le canevas ORSEC 2022 tient
   lieu du guide en attendant l'arrêté, **choix de l'application**. La ligne de l'art. 17 renvoie à la fiche 05 et
   passe à « conforme » (pas de troisième phase : choix de l'application, deux phases validées). Les points 1, 2 et 3
   de la liste « à faire valider » sont marqués « [Fait, suite 4, tâche 28] ».
3. **Ordre de priorité de la loi 24-04, art. 68.** Nouveau bloc dépliable « Ordre de priorité des opérations de
   secours (loi 24-04, art. 68) » (`PrioritesSecours.tsx`), en français et en arabe (`suite4Textes.ts`), avec les sept
   segments dans l'ordre de l'article : sauvetage et secours des personnes ; sites d'hébergement provisoires
   sécurisés ; gestion rationnelle des aides ; sécurité des sinistrés et de leurs biens ; santé des sinistrés ; eau
   potable ; énergie. Il est affiché :
   - dans l'aide de la console du plan (`PlanConsolePage.tsx`, page de l'autorité et du PCF) ;
   - dans le tableau de situation (`TableauSituationPage.tsx`, les deux vues).
   Une note dit que l'application ne bloque aucune action selon cet ordre (**choix de l'application**). Le bloc n'a
   aucun bouton et n'appelle aucune route.

## Tests

`backend/tests/test_suite4_textes.py` (3 tests) :
- la fiche 05 cite l'art. 17 du décret 19-59, dit « ليسا مرحلة ثالثة » et « طوال المخطط », et garde deux parties ;
- la ligne de l'art. 13 de l'audit dit que le canevas tient lieu du guide, comme choix de l'application ; les
  points 1 à 3 sont marqués faits ;
- les clés de l'art. 68 existent en français et en arabe, dans l'ordre de l'article (mots comparés au texte de la loi
  dans `references/`), le bloc est affiché dans les deux pages, ne contient ni bouton ni appel à l'API, et le
  dictionnaire est fusionné.

## Vérifications

- `npx tsc -b` : sans erreur ; `npx oxlint` : seulement les 2 avertissements connus de `AssistantPage.tsx` (IA, non
  touchée).
- Tests liés : `test_suite4_textes.py`, `test_traductions_suite5.py`, `test_suite3_conformite.py` : 23 réussis.
- Suite complète (`pytest -n 6`) : 863 réussis, 6 ignorés, 1 échec au premier passage
  (`test_lint_suite11` : oxlint signalait l'export d'une constante à côté du composant `PrioritesSecours`) ; la
  constante n'est plus exportée, et `test_lint_suite11` et `test_suite4_textes` passent ensuite.

## Points à faire valider

1. **Traduction arabe de l'art. 68.** Le texte arabe officiel de la loi 24-04 n'est pas dans `references/`. Le
   français reprend l'article ; l'arabe est une traduction de l'application, proche des mots de la fiche 05 du
   canevas. À remplacer par le texte officiel s'il est fourni.
2. **« Aide du PCF ».** Il n'y a pas de page d'aide séparée pour le PCF : le bloc est placé en haut de la console du
   plan (que le PCF utilise) et du tableau de situation. À confirmer, ou indiquer un autre endroit.
3. **Pas de troisième phase.** La fiche 05 dit que l'évaluation et le contrôle se font pendant tout le plan, ce qui
   suit la décision validée des 2 phases. Le décret 19-59 (art. 15) parle de trois phases : la lecture retenue est
   un choix de l'application, à confirmer par l'autorité si besoin.
4. **Guide de l'art. 13.** Le canevas ORSEC 2022 tient lieu du guide en attendant l'arrêté : à revoir quand l'arrêté
   sera publié.

## CI : déclenchement

La branche partait de `suite3-24-integration`, dont la CI ne suivait pas encore les branches `suite4-*` : le premier
envoi n'a lancé aucun passage. Ajout de `"suite4-*"` aux déclencheurs de `.github/workflows/ci.yml` (même ligne que
les tâches 25 et 26), avec un test (`test_suite4_textes.py::test_la_ci_suit_les_branches_de_la_suite_4`).

## Résultat final

CI au vert sur `875dc86` (exécution 49387220037) : sauvegarde success, docker success, charge success, backend success, frontend success. Branche poussée, pas de push sur `main`.
