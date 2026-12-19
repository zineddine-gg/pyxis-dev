# Tâche 65 : la note à la fin de l'exercice

Branche `suite9-65-note`, partie de `main` (`b9061cd`, lots 0 et 1, poussé le 19/12) avec le référentiel de la tâche
64 (fusion `1863cbe`, conflits réglés en gardant les deux versions). `main` n'est pas touché. Rien des lots 0 et 1
n'est changé : la note lit le signalement d'exercice, le journal horodaté et la fin de l'exercice qu'ils ont ajoutés.

Dans la fusion, deux tests déjà en échec sur `main` sont remis à jour (le réglage `pilote_exercice` dans la liste des
paramètres ; la route `/interrompre` dans la liste des routes ouvertes à tout compte), et les textes du lot 1 passent
avant ceux des pages légales dans l'index des traductions (règle du test des pages légales).

La grille est un **choix de l'application, à écrire dans un futur OC** (aucun texte ne fixe de délai ni de barème ; le
canevas dit seulement « au plus vite »).

## Ce qui est prêt

### La note, calculée par des règles (`backend/app/modules/exercices/notation.py`)

- Elle lit les tables (signalement d'exercice, intervention, agents sur place, périmètre, renforts, hors de contrôle,
  demande, plan, modules engagés, agents prêts, points de situation, points au niveau supérieur, évacuation et accusés,
  poste de commandement, interdictions, comptes rendus, rapport de levée) et le journal de l'exercice, et les compare au
  référentiel de la tâche 64 (actions attendues par type, module et phase, avec leur délai réglable).
- **Par module, sur 20** : réactivité 6, étapes attendues faites 6, comptes rendus 4, coordination 2, conformité aux
  textes 2.
- **Note globale** : chaîne d'alerte 40 %, modules 40 % (moyenne des modules prévus pour le type, le module 1 compte
  double), autorité 20 %.
- **Barème d'un délai** : 100 % si le délai de référence est tenu, 50 % jusqu'au double, 0 au-delà ou si l'action
  manque.
- Les **poids** sont réglables par l'administrateur (Paramètres) ; le serveur vérifie que les trois parts font 100 %
  et les cinq critères 20 points. Les **délais** sont ceux de la tâche 64 et des réglages existants.
- **Chaque point perdu est expliqué**, en français et en arabe (« Engager le module : non fait », « Signalement →
  confirmation : 25 min pour une référence de 10 min »…). La note est la même à chaque calcul sur les mêmes données.
- Une action que la machine ne voit pas (contrôle « manuel » du référentiel) ne compte que si le **pilote** a constaté
  qu'elle est faite ou non ; une action faite à la demande de la Protection civile ne compte que si elle a été demandée
  (table de la tâche 66, lue quand les branches sont réunies).

### Table, bilan et droits

- Table `exercice_notes` : note globale, chaîne d'alerte, autorité, chaque module, avec le détail des critères, la
  version de la grille, les poids du moment et le commentaire. Table `exercice_constats` pour les constats du pilote.
- **Bilan** (`GET /api/exercices/{id}/bilan`), seulement quand l'exercice est terminé (409 avant) : note globale, notes
  par module, chaîne d'alerte, autorité, chronologie (titres fr et ar), ce qui manquait, commentaire.
- **Droits** : l'autorité du territoire, le secrétaire général et le pilote voient tout ; le PCF et le PCO d'un module
  ne voient que la note de leur module (ni la note globale, ni les autres modules, ni la chronologie) ; un agent ou un
  citoyen : 403 ; un autre territoire : 404. Le PCF et le PCO retrouvent leurs notes dans « Notes d'exercice »
  (`GET /api/exercices/notes/miennes`).
- Le pilote peut recalculer la note (après un constat, ou après un changement des poids).
- Le bilan est **joint au rapport de l'exercice** : le rapport de levée du plan d'exercice (décret 19-59, art. 48)
  reçoit la note globale, les notes des modules et le commentaire (écran et PDF).

### Commentaire

- **Par des règles**, toujours : note globale, meilleur module et module à travailler, trois principaux points perdus
  (fr et ar).
- **Par l'IA, une fois l'exercice terminé seulement** : la route qui existe déjà (relecture « après l'exercice », suite
  6) attend maintenant que le pilote ait terminé l'exercice, et reçoit les notes calculées comme faits à commenter. Ses
  constats s'affichent dans le bilan. **L'IA ne change jamais la note.** Le code du service d'IA de l'équipe n'est pas
  touché.

### Écrans (français et arabe)

- « Exercices » : **Bilan de l'exercice** sous un exercice terminé (note globale et ses parts, commentaire, chaîne
  d'alerte étape par étape, autorité, chaque module avec ses points perdus et les actions non comptées, relecture de
  l'IA, chronologie) ; pour le pilote, **Constats du pilote** (pendant et après l'exercice) et « Recalculer la note ».
- Nouvelle entrée **Notes d'exercice** pour le PCF et le PCO d'un module.
- Paramètres de l'administrateur : **Poids de la note d'un exercice**.
- Rapports de levée : la note de l'exercice et son commentaire.

### Fichiers

- Serveur : `exercices/notation.py`, `exercices/bilan.py`, `exercices/models.py`, `exercices/router.py`,
  `exercices/schemas.py`, `plans/models.py`, `plans/schemas.py`, `plans/service.py` (vérification des poids),
  `conseil_ia/conseiller.py` (relecture après la fin, notes comme faits), `rapports/pdf.py`, `core/database.py`,
  `core/messages_ar.py`.
- Écrans : `domain/noteExercice.ts`, `data/exercicesApi.ts`, `application/exercices.ts`,
  `presentation/pro/bilanExercice.tsx`, `pages/NotesExercicePage.tsx`, `ExercicesPage.tsx`, `AdminPages.tsx`,
  `RapportsPage.tsx`, `menu.ts`, `App.tsx`, `application/i18n/suite9Note.ts`.
- Documentation : `docs-technique/LOTS_L1_L6.md` (section « Suite 9, tâche 65 »).

## Tests

`backend/tests/test_suite9_note_65.py` (10 tests) :

- chronologies fixes : un exercice joué correctement a 20/20 ; des étapes manquantes et des délais dépassés baissent
  la note, et **chaque point perdu est expliqué** (fr et ar, et la somme des pertes rejoint le maximum) ;
  **« répondre ok partout » ne donne pas 20/20** (moins de 16) ; sans plan déclenché, la note reste basse et un module
  non prévu n'est jamais noté ; les poids changent la note et gardent leurs totaux ; barème des délais ;
- vrai circuit du lot 1 puis bilan : 409 avant la fin, **droits de lecture** (autorité, SG, pilote : tout ; PCF du
  module 2 et PCO de la Protection civile : leur module ; agent et citoyen : 403 ; autre territoire : 404), notes du
  module, bilan joint au rapport de l'art. 48, recalcul par le pilote seulement ; constats du pilote ; relecture de
  l'IA refusée tant que l'exercice n'est pas terminé, puis acceptée avec les notes comme faits ; poids réglés par
  l'administrateur (422 si les totaux sont faux) ; messages arabes.

Sur l'exercice joué dans le test (le circuit minimal du lot 1, sans engagement des modules ni point de situation),
la note est 12,4/20 : chaîne d'alerte 16/20, modules 7,2/20, autorité 15,6/20.

Résultats locaux (la CI est bloquée) :

- Tests voisins (note, lot 1, relecture des lots, exercices L6, conseiller, référentiel 64, pages légales, paramètres,
  rapports, sécurité, documentation, arabe, menus et écrans des suites 2 à 5) : tous passent, sauf
  `test_lint_suite11::test_ai_assistant_is_untouched`, déjà en échec (il compare au `main` local périmé de la machine).
- `npx tsc -b --noEmit` : aucune erreur. `npm run lint` : 2 avertissements, ceux d'`AssistantPage` déjà présents.
- `npm run build` : échoue sur `@fontsource/manrope` absent du `node_modules` local (il faut `npm ci`, non lancé).
- Suite complète du serveur : non lancée, à la demande de Zineddine (19/12, réduire la consommation) ; seuls les tests touchés par la tâche ont été lancés.

## Points à faire valider

1. **Plan noté** : le premier plan d'exercice né du circuit (celui que le programme garde). Un plan de wilaya demandé
   au niveau supérieur n'a pas de note à part.
2. **Relèvement** : les actions du relèvement des modules ne comptent que si le plan est passé en relèvement ; le
   passage lui-même est attendu de l'autorité.
3. **Actions non vues par la machine** : comptées seulement après un constat du pilote ; listées à part sinon.
4. **Actions à la demande de la Protection civile** : comptées seulement si la Protection civile les a demandées (table
   de la tâche 66, branchée à l'intégration, tâche 69).
5. **Réactivité sans délai mesurable** : elle suit la part des étapes faites. **Coordination sans renfort ni
   évacuation** : 2/2 (« rien à coordonner »).
6. **Conformité aux textes** : la part des actions prescrites par un texte (décret 19-59, loi 24-04, canevas) qui sont
   faites.
7. **Comptes rendus** : compte rendu de chaque phase atteinte, et points de situation à la cadence de référence
   (module 1 en urgence ; modules du relèvement en relèvement).
8. **Autorité** : notée sur ses étapes (12) et ses délais (8), partage fixe ; le secrétaire général n'est pas noté (il
   ne joue pas).
9. **Interdiction d'accès** (module 2) : les interdictions confiées sur le territoire du plan pendant l'exercice (elles
   n'ont pas de lien direct avec l'exercice dans les tables).
10. La note se calcule à la première lecture du bilan après la fin, puis seulement quand le pilote recalcule : un
    changement des poids ne change pas une note déjà gardée.
11. **Relecture de l'IA** : pour un plan issu du programme, elle attend maintenant que le pilote ait terminé l'exercice
    (changement de la suite 6).
12. Chronologie du bilan : seules les actions qui ont un titre sont montrées (même règle que la main courante).
13. Nouvelle entrée de menu « Notes d'exercice » pour les PCF et les PCO.
