# Suite 4, tâche 26 : décisions sur les points de la suite 3

Branche : `suite4-26-decisions`, partie de `suite3-24-integration` (commit `0f60e6a`). Rien n'est poussé sur `main`.
L'IA n'est pas touchée ; les 13 modules et les 2 phases ne changent pas. Les décisions sont ajoutées aux choix validés
en haut de `taches/SUITE.md`.

## Ce qui est fait

1. **Fiche de module vide reste vide (03ب).** La feuille 03ب (relèvement) ne reprend plus le responsable, le
   suppléant ni l'organisme de la fiche d'urgence : ses cases restent « …… ». Les feuilles 09 de relèvement étaient
   déjà vides ; le serveur ne pré-remplit une fiche qu'à partir de la version en vigueur du même module.
2. **Plan approuvé et visé : copie figée.** À l'approbation définitive (approbation par le wali d'un plan de wilaya,
   visa du wali d'un plan communal), le serveur fige une copie du document D48 : fiches, désignations, changements de
   directeur, commission, secrétaires généraux, moyens à signaler et réserves de ce jour. La route
   `GET /api/plans-orsec/{id}/document` lit cette copie pour un plan approuvé, en vigueur ou archivé ; l'écran de
   consultation et l'impression (A4, PDF) impriment donc le plan tel qu'il a été approuvé. La liste des moyens à
   signaler et celle des réserves ne manquent plus pour un plan figé. L'en-tête du plan (état, dates, droits du
   lecteur) reste calculé ; les fiches lues suivent toujours les droits du compte. Le document dit, en arabe, que la
   liste est celle du jour de l'approbation. Nouvelles colonnes `document_fige` et `document_fige_le` (dans
   `_ADDED_COLUMNS`).
3. **Fiche 7ج, clé 09ج1, annexes en français sous un titre arabe** : validés, rien à changer.
4. **Le PCF ne reçoit pas chaque signalement** (décret 19-59, art. 32 et 39) : rien à ajouter.
5. **CI sur Node 24 LTS** : `node-version: "24"` dans les jobs `backend` et `frontend` ;
   `actions/upload-artifact@v6`, première version qui tourne sur Node 24 (la v5 déclare `node20` dans son
   `action.yml`, d'où le seul avertissement Node 20 du journal de la CI de la suite 3). Les autres actions
   (`checkout@v5`, `setup-python@v6`, `setup-node@v5`) tournaient déjà sur Node 24. Branches `suite4-*` dans les
   déclencheurs. Le test de la tâche 18 attend maintenant `upload-artifact@v6` et refuse la v5.
6. **Motifs de bannissement** : validés, rien à changer.
7. **Aucune adresse électronique dans le journal** (loi 18-07, art. 9). Les appels `COMPTE_BANNI`,
   `COMPTE_REACTIVE`, `COMPTE_CREE` (écran des comptes et comptes créés sur demande) et `COMPTES_DEMANDES` ne passent
   plus d'adresse ; le compte est désigné par son identifiant (`objet_id`). En plus, `journaliser` retire toute clé
   qui nomme une adresse et remplace toute adresse restée dans une valeur par « [adresse retirée] », pour toutes les
   actions, y compris les futures.

## Tests ajoutés ou modifiés

- `backend/tests/test_suite4_decisions.py` (9 tests) : Node 24 et aucune action Node 20 dans la CI ; `journaliser`
  retire les adresses (clés, textes, listes, dictionnaires) ; bannir et réactiver sans adresse ; création de compte
  sans adresse ; analyse de tous les appels à `journaliser` du serveur (échoue sur l'ancien code) ; plan de wilaya
  approuvé lu dans sa copie (réserves et moyens à signaler inchangés après un changement de l'inventaire, liste
  toujours présente une fois le plan archivé) ; plan communal figé au visa seulement, fiches lues selon le compte ;
  03ب sans données de l'urgence ; écran qui signale la copie figée.
- `test_suite3_corrections.py` et `test_rapport_tests.py` : `upload-artifact@v6` au lieu de la v5.

## Vérifications

- Tests voisins (visa, cycle du semestre, désignations, canevas, fiche 09, documentation) : 96 réussis, 8 sautés.
- `tsc -b` et `oxlint` sur les écrans : sans erreur.
- Suite complète sur la machine de travail : 870 réussis, 6 ignorés, aucun échec.
- CI : plus aucun avertissement « Node.js 20 » dans les annotations des jobs (seuls restent deux avertissements
  d'oxlint sur AssistantPage.tsx, partie IA non touchée).

## Points à faire valider

1. **Lignes du journal écrites avant cette tâche.** Le journal est en ajout seul (RG-O20, protégé aussi par des
   déclencheurs dans la base) : je n'ai pas retiré les adresses des lignes déjà écrites, cela demanderait une
   exception à cette règle. À trancher : une exception ponctuelle pour les retirer, ou les laisser jusqu'à la durée
   de conservation du journal (tâche 27).
2. **Moment du figeage.** La copie est figée à l'approbation définitive : à l'entrée en vigueur, ou, pour un plan du
   prochain semestre, au moment de son approbation (il garde cette copie quand il entre en vigueur à la bascule). Cela
   suit « tels qu'à l'approbation » ; à confirmer.
3. **Désignations et changements de directeur après l'approbation.** Ils sont figés avec le reste : un changement de
   directeur fait pendant le semestre n'apparaît plus dans le document du plan (il reste sur l'écran des
   désignations). À confirmer.
4. **Plans figés avant cette tâche** : ils n'ont pas de copie ; leur document garde l'ancien comportement (listes non
   données pour un plan approuvé pour plus tard ou archivé).
5. **Export PDF du serveur** (`export.pdf`) : il n'imprime que les fiches, qui ne changent plus une fois le plan figé ;
   il ne contient ni moyens à signaler ni réserves. Il n'est pas modifié.
6. **Notification de demande de comptes** : elle cite encore les adresses des comptes demandés (message à
   l'administrateur, qui doit les créer). Ce n'est pas le journal ; à dire si elle doit changer.
7. **Image Docker des écrans** : `frontend/Dockerfile` utilise `node:22-alpine` ; la décision vise la CI. Non changé
   ici (la tâche 29 construit le profil « production ») ; à dire s'il faut passer à Node 24 aussi.

## Résultat final

Tâche faite sur la branche `suite4-26-decisions` (base `suite3-24-integration`) : suite complète verte sur la
machine de travail ; résultat de la CI : voir le dernier passage de la branche (jobs docker, charge, frontend et
sauvegarde au vert au moment d'écrire, backend en cours).
