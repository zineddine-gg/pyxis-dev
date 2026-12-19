# Suite 11, tâche 87 : rafraîchissement avec le flux ouvert, erreurs empilées (points 7 et 11)

Branche `suite11-87-rafraichissement-erreurs`, partie de `suite11-86-signalement-hors-ligne`. `main` n'est pas touché.

## Point 7 : rafraîchissement quand le flux temps réel est ouvert
- `application/live.ts` : `useRafraichissement` passe à **60 s** quand le flux est ouvert (`intervalleSelonFlux`,
  `INTERVALLE_FLUX_OUVERT_MS`) ; flux coupé, le rythme de chaque écran est gardé (10 à 15 s). Les onglets masqués
  n'interrogent pas (déjà le cas) ; au retour sur l'onglet, l'écran se recharge.
- Les interrogations qui avaient leur propre minuteur passent par la même règle : suivi des renforts (10 s),
  évacuations (30 s), commission en direct, zones interdites publiques, relecture du profil dans l'espace pro (30 s).
  Elles n'interrogeaient pas toutes moins quand l'onglet était masqué : c'est fait aussi.
- Non touchés (ce ne sont pas des interrogations d'écran) : envoi des positions GPS de l'agent, files d'envoi hors
  ligne, minuteurs de la dictée, horloge des pages KPI, compteur des notifications (il s'arrêtait déjà avec le flux).

## Point 11 : erreurs qui s'empilent
- `pro/toast.tsx` : au plus **3 erreurs** affichées ; les plus anciennes se replient en « + N erreurs plus
  anciennes », avec « Voir » (tout déplier, puis « Replier ») et « Tout fermer ». Les erreurs restent jusqu'à leur
  fermeture (suite 10, tâche 73). Textes en français et en arabe.

## Complément de la tâche 86
- Page « Cookies et stockage » : la file des signalements hors ligne (IndexedDB `cadm-signalements`) y est décrite
  (`leg.k.fileSignalements`, FR et AR), comme l'exige `test_pages_legales`.

## Tests
- `test_traductions_suite5`, `test_lint_suite11`, `test_suite2_arabe`, `test_pages_legales` : **34 réussis** (après
  l'ajout de la description du stockage).
- Écran : `tsc -b --noEmit` sans erreur ; `oxlint` : seulement les 2 avertissements déjà présents d'`AssistantPage`.
- Le front n'a pas d'outil de tests unitaires : le rythme de 60 s n'est vérifié que par relecture du code.

## Fichiers d'IA modifiés
- Aucun.

## Points à valider
- Conflit probable avec l'autre fil (loi 25-11) : `application/i18n/pagesLegales.ts` et `PagesLegales.tsx` (une
  ligne ajoutée chacun).
