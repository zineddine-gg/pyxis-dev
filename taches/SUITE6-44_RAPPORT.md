# Suite 6, tâche 44 : panneau « Conseils de l'IA »

Branche `suite6-44-conseils`, partie de `suite6-43-file`.

Le panneau montre les conseils du conseiller (tâches 42 et 43) là où l'humain travaille. Il ne déclenche rien : chaque
conseil renvoie vers la page où la personne agit elle-même.

## Où il est placé

| Page | Cas proposés |
|---|---|
| Console du plan (plan en cours) | première heure, oublis, point de situation, et si |
| Console du plan (plan levé) | après la levée, et après l'exercice si c'est un exercice |
| Évacuations (nouvelle évacuation, une fois le plan choisi) | évacuation |
| Suivi PCF / PCO (tableau de situation) | point de situation et oublis (plan en cours) ; après la levée (plan levé) |
| Rédaction du plan ORSEC (en rédaction, pour qui coordonne) | plan ORSEC |
| Rapport de levée | après la levée, et après l'exercice si c'est un exercice |

Le serveur garde le dernier mot sur les droits (tâche 42) : un compte qui n'a pas le droit voit un message clair, pas
de conseil.

## Ce que montre le panneau (`frontend/src/presentation/pro/ConseilsIA.tsx`)

- Bandeau permanent : « Aide à la décision : c'est vous qui décidez. » / « مساعدة على اتخاذ القرار: أنتم من يقرر. »
- Mention « EXERCICE » / « تمرين » en tête du panneau et sur chaque conseil quand le plan est un exercice.
- Boutons de cas (choix prédéfinis). « Et si » : hypothèse choisie dans une liste ; « Autre » ajoute une précision
  dictée (`TexteDictable`), jamais un champ de texte seul.
- Tout de suite : les anomalies des règles et les faits du dossier (réponse 202 de la tâche 43).
- Pendant le calcul : l'étape en cours (lecture, proposition, vérification), la place dans la file, un bouton
  « Arrêter ». Suivi en direct par le flux de la tâche 43 ; s'il est coupé, relecture toutes les 3 secondes.
- Résultat : « Situation de 18 h 20 », bouton « Recalculer » si la situation a changé depuis, message d'erreur clair
  (conseiller éteint, trop lent, interrompu).
- Les 3 premiers conseils sont ouverts ; les autres sont repliés sous « Voir les autres conseils ».
- Chaque conseil : qui décide, urgence, raison ; « Pourquoi ? » ouvre les faits cités et le texte officiel, ou
  « choix de l'application » quand aucun texte ne le dit ; un lien vers la page où l'on agit.
- Utile / Pas utile. Pas utile ouvre une liste de motifs (déjà fait, faux, pas mon rôle, trop tard, pas clair,
  autre) et une précision dictée facultative.
- Textes en français et en arabe (`application/i18n/suite6Conseil.ts`, mêmes clés), propriétés CSS logiques pour le
  sens de lecture arabe, panneau masqué à l'impression.

## Avis (`backend/app/modules/conseil_ia/avis.py`)

- `POST /api/conseil/calculs/{id}/avis` : seul le demandeur (404 sinon), sur un conseil du résultat fini (404 sinon),
  motif obligatoire pour « pas utile » (422, message en arabe aussi). Un avis par conseil ; le suivant remplace le
  précédent. Les numéros de téléphone dictés dans la précision sont masqués. Citoyen : 403.
- `GET /api/conseil/calculs/{id}` renvoie aussi les avis déjà donnés, pour que le panneau les montre.
- `GET /api/conseil/choix` renvoie aussi les motifs (français ou arabe).
- Journal `CONSEIL_AVIS` anonyme : ni acteur, ni plan, ni calcul ; seulement le cas, l'action, l'avis, le motif et la
  mention d'exercice.
- `GET /api/conseil/avis/statistiques` : comptes par action et par motif, réel et exercice à part, sans compte ni
  territoire. Administrateur et comptes qui lisent le tableau de bord (403 pour les autres).
- Nouvelle table `conseil_avis` (créée au démarrage comme les autres tables neuves, pas de nouvelle colonne sur une
  table existante).

## Tests

- `tests/test_suite6_avis.py` (6 tests) : remplacement et relecture, motif obligatoire, motifs en arabe, seul le
  demandeur, conseil inexistant, citoyen refusé, journal anonyme, statistiques réel / exercice à part, pas d'avis avant
  la fin, panneau présent dans les 5 pages et mêmes clés en français et en arabe.
- `tests/test_suite3_securite.py` : les 2 nouvelles routes sont listées.
- Passés ensemble : avis, file, conseiller, arabe, sécurité, lint : **88 tests verts**.
- Frontend : `tsc` propre, `npm run lint` (2 avertissements anciens de `AssistantPage.tsx`), `npm run build` réussi.

## Points à faire valider

1. La table `conseil_avis` garde le numéro du calcul pour qu'un avis puisse être remplacé et relu par son auteur. Les
   statistiques et le journal sont anonymes, mais un administrateur de la base pourrait relier un avis à un compte en
   passant par le calcul. Si ce n'est pas acceptable, on peut effacer le lien après la levée du plan.
2. Qui voit les statistiques : j'ai choisi l'administrateur et les comptes qui lisent le tableau de bord (choix de
   l'application).
3. Liste des motifs de « pas utile » : choix de l'application, à revoir avec la Protection civile.
4. Sur la page Évacuations, le panneau apparaît dès qu'un plan est choisi dans « Nouvelle évacuation ». Rappel :
   la consigne dit « la PC propose, l'autorité décide », alors que le code L3 ne laisse saisir et décider que
   l'autorité. Je n'ai rien changé à ce circuit.
