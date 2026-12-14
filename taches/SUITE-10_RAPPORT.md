# Suite, tâche 10 : tableau de bord KPI rafraîchi pendant une crise

Branche : `suite-10-kpi` (partie de `main`).

## Ce qui a été fait

- Le tableau de bord KPI dit maintenant s'il y a une crise en cours dans le périmètre du compte : nombre de plans réels
  déclenchés et nombre d'exercices déclenchés, comptés à part (jamais mélangés), avec l'intervalle de rafraîchissement.
  Les filtres de l'écran ne cachent pas une crise du périmètre.
- Chaque réponse porte l'heure de calcul (`lu_le`). Rien n'est mis en cache côté serveur : chaque lecture recalcule.
- L'écran KPI se recharge de lui-même toutes les 30 s tant qu'un plan (réel ou exercice) est déclenché dans le
  périmètre, et s'arrête quand tous sont levés. Onglet masqué : aucune requête ; au retour, mise à jour immédiate
  (même mécanisme que la carte et les tableaux du plan, D44).
- Il se recharge aussi après une action faite dans l'application (même principe que les autres écrans en direct).
- Pendant une actualisation, les chiffres et les courbes restent affichés (plus d'écran « Chargement » qui clignote) ;
  le message « Chargement des indicateurs » n'apparaît qu'au premier chargement.
- Bandeau d'état : « Crise en cours (plans déclenchés : n) : les indicateurs se mettent à jour toutes les 30 s. »
  (ou « Exercice en cours … »), heure de la dernière mise à jour et « Actualisation… » pendant le rechargement. En
  français et en arabe.

## Routes, tables, écrans touchés

- `GET /api/kpi/tableau-de-bord` : nouveaux champs `crise` {plans_actifs, exercices_actifs,
  rafraichissement_secondes} et `lu_le`. Mêmes droits qu'avant (permission `kpi:lire`, périmètre du compte).
- Aucune table ni colonne nouvelle.
- `backend/app/modules/kpi/repository.py` (`plans_en_cours`, `RAFRAICHISSEMENT_CRISE_SECONDES`), `schemas.py`
  (`KpiCrise`), `service.py`.
- `frontend/src/application/kpi.ts` (types, `useLiveAsync`, `premierChargement`, `actualisation`),
  `presentation/pro/pages/KpiPage.tsx`, `application/i18n/kpi.ts` (4 clés fr et ar).

## Tests

- `backend/tests/test_kpi_crise.py` (nouveau, 4 tests) :
  - crise vue par le maire, le wali (plan englobé) et le secrétaire général, pas par une autre commune ; filtres sans
    effet sur la crise ; exercice compté à part ; plus de crise après la levée ;
  - chaque lecture recalcule (un nouveau signalement apparaît à la lecture suivante) ;
  - droits inchangés (citoyen et PCF : 403) ;
  - écran : rafraîchissement pendant la crise à l'intervalle du serveur, chiffres gardés pendant l'actualisation,
    textes fr et ar.
- Suite complète : **656 passés, 4 ignorés**.
- Frontend : `tsc -b` sans erreur, lint 20 avertissements (inchangé, tâche 11), `npm run build` réussi, parité fr/ar
  sans nouvel écart.

## Choix de l'application

- Intervalle de 30 s pendant une crise : choix de l'application (la carte et les tableaux du plan sont à 15 s, D44 ;
  les KPI agrègent plus de données et changent moins vite).
- Un exercice déclenché rafraîchit aussi l'écran (le bandeau dit « Exercice en cours »).
- Le secrétaire général et l'administrateur, qui lisent les KPI sans accès aux plans, voient eux aussi le bandeau :
  le serveur ne leur donne que le nombre de plans de leur périmètre, rien d'autre sur les plans.

## Points à faire valider

1. 30 s vous conviennent-elles, ou faut-il s'aligner sur les 15 s de D44 ?
2. Faut-il rafraîchir aussi pendant un exercice ?
3. La période affichée reste celle choisie à l'ouverture (7 derniers jours par défaut) : si l'écran reste ouvert après
   minuit, la fin de période ne glisse pas d'elle-même. Faut-il la faire glisser pendant une crise ?
