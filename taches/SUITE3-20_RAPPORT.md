# Suite 3, tâche 20 : le document du plan suit le canevas 2022

Branche : `suite3-20-canevas`, partie de la base de la suite 3 (`suite2-17-documents` + `origin/references-textes`,
commit `04b0f63`). Rien n'est poussé sur `main`. L'IA n'est pas touchée.

Sources suivies : `references/canevas/canevas_orsec_commune_2022.txt` et `canevas_orsec_wilaya_2022.txt` (lus avec
`references/LISEZMOI.md`). Le document reste toujours en arabe ; les boutons, le filtre, les formulaires et la
navigation de l'écran suivent la langue de l'interface (fr et ar).

## Ce qui est fait

1. **Textes du canevas** : `frontend/src/domain/canevas.json` reprend, par niveau (commune / wilaya), les textes fixes
   du canevas : la note de la page 2, les en-têtes et les lignes des tableaux des fiches 03 et 09, les textes 7أ1, 7أ2,
   7ب et les tableaux des fonctions 7ج (9 fonctions, 3 étapes), les 3 tableaux de la fiche 10 de wilaya (réserves),
   l'approbation et le visa, les annexes. Un test vérifie que chaque texte se retrouve dans le canevas du niveau
   (aucune phrase inventée) et que chaque en-tête de colonne est fait de mots du canevas.
2. **Plan des pages** : `frontend/src/domain/canevasPagination.ts` (fonction pure, sans React) découpe le document en
   feuilles A4 dans l'ordre du canevas et numérote les pages imprimées à partir de 1 (couverture, note de la page 2 et
   table des matières sans numéro, comme le canevas). La table des matières, la navigation de l'écran et les renvois
   (« ص … ») prennent ces numéros ; plus aucun numéro de page n'est écrit en dur (l'ancien « ص 18 » de la fiche 04
   est remplacé par la vraie page de 6.ب).
   - Commune : présentation, 01 à 09, **10 approbation et visa**, **11 annexes**.
   - Wilaya : présentation, 01 à 09, **10 réserves stratégiques**, **11 approbation et visa**, **12 annexes**.
   - Les anciennes adresses `fiche=10` et `fiche=11` mènent à l'approbation et aux annexes.
3. **Rendu** : `frontend/src/presentation/pro/pages/CanevasFeuilles.tsx` rend chaque feuille ;
   `ConsultationPlanPage.tsx` ne fait plus que charger les données, filtrer et paginer.
   - **Fiche 01** : la carte générale, puis une carte par nature de risque présente dans les zones du territoire,
     avec le tableau des zones de cette nature ; « خرائط أخرى » ; l'historique des catastrophes sur autant de feuilles
     que nécessaire (formulaires d'ajout et de retrait sur la dernière, jamais à l'impression).
   - **Fiche 02** : un tableau par phase.
   - **Fiche 03** : 03أ (urgence, 13 modules) et 03ب (relèvement, les 8 modules du canevas : 4, 6, 7, 8, 9, 11, 12,
     13) avec les colonnes du canevas (nom, adresse, téléphone du bureau, téléphone personnel, organisme) pour le
     responsable et le suppléant, et les notes du canevas sous 03ب. Tableau vide (« …… ») quand il n'y a pas de donnée.
   - **Fiches 04 à 06 et 08** : textes de l'écran existant, coupés en feuilles A4.
   - **Fiche 07** : 7أ1 et 7أ2 et 7ب copiés du canevas, l'organigramme du module, les 3 tableaux de fonctions 7ج
     copiés du canevas du niveau, puis 7د (missions des fiches, urgence et relèvement).
   - **Fiche 09** : les 13 sous-fiches toujours présentes. Pour chacune : 09أ (les 24 lignes du canevas, 9 au PCF et
     15 au PCO, avec les colonnes centre PCF/PCO, poste dans le module, adresse, téléphones), les autres membres de la
     fiche, 09ب (unités du module et leurs responsable et suppléant), 09ج (grilles 1 à 18 + المجموع et leur clé),
     09د (organigramme avec les noms), 09ر (cartes). Pour les 8 modules du relèvement : ز, س, ش, ص (même structure,
     vides). Pour les 5 autres : la note du canevas « ce module n'intervient pas dans la phase de relèvement ». Les
     moyens à signaler (ajout de l'application, L4) suivent.
   - **Fiche 10 de wilaya** : les 3 tableaux du canevas (vides), puis les réserves de la wilaya enregistrées dans
     l'application.
   - **Approbation et visa** : les pièces du canevas, les lignes d'approbation existantes (commission, délibération,
     arrêté, scans), les désignations des directeurs de module et les bascules, le tableau du visa et le tableau des
     mises à jour.
   - **Annexes** : l'étude des risques (types, modules par phase, zones du territoire), une feuille de consignes par
     nature de catastrophe qui en a dans le référentiel, et le plan d'intervention inondation de l'application.
4. **D48** `GET /api/plans-orsec/{id}/document` : nouveau champ `reserves` (moyens de type « réserve » du territoire
   et de ses communes, triés par désignation). Rempli seulement pour un plan de wilaya en rédaction ou en vigueur
   (même règle que les moyens à signaler) ; vide pour une commune ou un plan figé. Aucune nouvelle table ni colonne.
5. **Impression A4** : pendant la préparation de l'impression, chaque feuille prend exactement 210 × 297 mm (CSS) ;
   avant d'ouvrir la boîte d'impression, l'écran mesure les feuilles dont le contenu dépasse et, s'il y en a, affiche
   leurs numéros avec « Annuler » et « Imprimer quand même » (fr et ar) au lieu d'imprimer une page coupée sans le
   dire.

## Tests

- `backend/tests/test_suite3_canevas.py` (18) :
  - textes et en-têtes du canevas retrouvés dans les fichiers `references/canevas/` ; lignes et colonnes de la
    fiche 09 ; 9 fonctions par étape et par niveau en 7ج ; réserves seulement pour la wilaya ;
  - plan des pages (exécuté avec Node et TypeScript) : ordre et numérotation commune et wilaya, numéros de fiche
    10/11/12, table des matières avec les vraies pages, coupe de l'historique, des moyens et des moyens à signaler,
    une carte par nature, 13 sous-fiches 09 avec le relèvement pour les 8 modules, 3 feuilles 7ج, annexes ;
  - filtre par module de l'écran et impression complète ;
  - aucun numéro de page en dur dans l'écran, chaque type de feuille a son rendu, document en arabe et formulaires
    en fr et ar, règles A4 et mesure avant impression ;
  - D48 : réserves pour un plan de wilaya, rien pour une commune ni pour un plan approuvé.
- Suite complète : **776 passés, 4 ignorés** (11 min 25 s, 6 processus).
- Écrans : `tsc` sans erreur, lint avec les 2 avertissements habituels d'`AssistantPage` (non touché), build réussi,
  aucune clé sans arabe, tous les textes de menu en arabe.

## Routes, tables, écrans touchés

- Route D48 (champ `reserves` ajouté). Aucune table, aucune colonne, aucun événement de notification.
- Écran « Consulter le plan ORSEC » (`ConsultationPlanPage.tsx`, nouveau `CanevasFeuilles.tsx`, `consultation.css`).
- Nouveaux fichiers de domaine : `canevas.json`, `canevas.ts`, `canevasPagination.ts` ; `redaction.ts` (type
  `ReserveDoc`).

## Points à faire valider

1. **Vérification A4 non faite sur un vrai PDF.** Aucun navigateur n'est disponible ici (télécharger Chromium pour
   Playwright demande votre accord). L'ordre et la numérotation sont testés sur le plan des pages, et l'écran mesure
   les débordements avant d'imprimer, mais il faut imprimer en PDF (Chrome, A4) un plan de commune et un plan de
   wilaya pour confirmer. Le nombre de lignes par feuille (30 au sommaire, 12 à l'historique, 18 moyens, etc.) est un
   choix de l'application, à ajuster après cet essai.
2. **Fiche 09أ, placement des personnes** (choix de l'application) : le responsable va à la ligne « مسؤول المقياس »,
   les deux premiers suppléants aux deux lignes « المستخلف », un membre dont la fonction est exactement le nom d'un
   poste du canevas prend cette ligne ; les autres sont listés à part, sous le tableau.
3. **Adresse** : l'application n'enregistre pas l'adresse des personnes ; la colonne reste « …… » aux fiches 03 et 09.
4. **03ب (relèvement)** : l'application n'a pas de responsable propre au relèvement ; le tableau reprend le
   responsable et le suppléant de l'urgence pour les 8 modules. À confirmer, ou à laisser vide.
5. **Fiche 09, relèvement (ز, س, ش, ص)** : feuilles vides, l'application n'enregistre ni membres ni moyens propres
   au relèvement.
6. **Fiche 7ج** : le canevas a trois étapes (طوارئ, تقييم و مراقبة, إعادة التأهيل و/أو البناء) ; l'application en
   a deux. Rattachement choisi : 7ج.1 à l'urgence, 7ج.2 « pendant les deux phases », 7ج.3 au relèvement (التعافي).
   Le choix validé des deux phases n'est pas changé.
7. **Clé de la grille 09ج1** : le canevas laisse la clé vide ; l'application met 1 = إطار, 2 = عون تحكم,
   3 = عون تنفيذ (ses catégories). 09ج2 : au-delà de 18 moyens, la grille continue sur une autre feuille (19 à 36…).
8. **09ب** : les unités sont les organismes du module dans le référentiel ; leurs responsables ne sont pas enregistrés.
9. **Fiche 10 de wilaya (réserves)** : l'application ne sait pas à quel tableau du canevas (hébergement, secours en
   nature, prise en charge médicale) une réserve appartient ; les 3 tableaux restent vides et les réserves
   enregistrées sont listées après. Pour un plan approuvé pour plus tard ou archivé, la liste n'est pas donnée (même
   règle que les moyens à signaler) : faut-il plutôt figer une copie à l'approbation ?
10. **Annexes en français** : les consignes par nature de catastrophe et le plan d'intervention inondation n'existent
    qu'en français dans l'application ; ils sont joints tels quels, sous un titre arabe. Les traduire serait inventer
    un texte des autorités.
11. **Plan d'intervention inondation** : c'est le référentiel de la DPC de Béjaïa ; il n'est joint qu'aux plans de la
    wilaya 06 (wilaya et communes).
12. **Consignes en annexe** : une feuille pour chaque nature qui a des consignes dans le référentiel, même si le
    territoire n'a pas de zone de cette nature.
13. **Fiches 04, 05, 06 et 08** : les textes viennent de l'écran existant (phases précédentes) ; une partie seulement
    se retrouve mot pour mot dans le canevas 2022. Ils n'ont pas été réécrits dans cette tâche.
14. **Moyens à signaler d'un plan figé** : avant, une note disait que la liste n'est pas établie ; maintenant il n'y a
    simplement pas de feuille pour ce module (pas de page vide dans le PDF).

## Résultat final

- Première CI (exécution 49334212122) : 767 réussis, 8 échecs, tous dans `test_suite3_canevas.py` pour la même
  raison : le job `backend` n'installait pas `frontend/node_modules`, dont le test du plan des pages a besoin (il
  échoue volontairement en CI plutôt que d'être sauté). Le job `backend` installe maintenant Node et lance `npm ci`
  dans `frontend` avant les tests ; un test vérifie cette étape.
- CI après correction (exécution 49344469740, commit 4759ba4) : jobs `backend` et `frontend` au vert ;
  777 tests réussis, 4 sautés.
