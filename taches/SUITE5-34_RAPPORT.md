# Suite 5, tâche 34 : l'écran

Branche : `suite5-34-ecran`, partie de `suite5-33-serveur`. Rien n'est poussé sur `main`. `AssistantPage`,
`assistant_ia` et `rag` ne sont pas touchés.

## Ce qui est fait

1. **Bloc « Ce que l'IA voit sur la photo »** (`presentation/pro/AnalysePhotoBloc.tsx`), dans la fiche du
   signalement de la page des alertes de la Protection civile, juste sous la photo. Il ne s'affiche que si le
   réglage `ANALYSE_PHOTO_ACTIVE` est allumé et si le compte peut lire l'analyse (sinon le serveur rend 404 et rien
   n'est affiché).
   - Mention toujours visible : **« Aide à la vérification : à confirmer par la Protection civile »** (en arabe :
     « مساعدة على التحقق: يجب أن تؤكدها الحماية المدنية »).
   - En premier : l'**écart** avec le type déclaré par le citoyen, dans un bandeau bien visible ; puis les éléments
     vus avec leur confiance (forte d'abord) ; l'état du passage ; les personnes en danger.
   - Ensuite : la cause probable, toujours suivie de « à vérifier », ou « cause inconnue » ; l'accord avec le type
     déclaré.
   - Replié (« Détails ») : dégâts visibles, personnes visibles, qualité, hors sujet, description, modèle et durée.
   - Photo « inexploitable » ou « hors sujet » : dit simplement, sans rendre le signalement moins visible.
2. **États** : « Analyse en cours » (en attente ou en cours), « Analyse impossible » avec un bouton **Relancer**
   (PCO du module 1). Mise à jour par le flux en direct existant (nouvel événement `analyse_photo`, déjà envoyé par
   le serveur à la tâche 33) ; quand le flux est fermé, la fiche relit l'analyse toutes les 15 s tant qu'elle est
   en attente.
3. **Avis de la Protection civile** : trois boutons (« juste », « en partie juste », « fausse »), un motif choisi dans
   la liste fermée du serveur (obligatoire sauf pour « juste »), une précision facultative avec la dictée
   (`TexteDictable`), obligatoire seulement pour le motif « Autre ». Jamais de texte libre seul. L'avis enregistré est
   affiché et peut être changé.
4. **Confirmer et Rejeter** : le bloc n'appelle jamais ces actions, ne les désactive pas et ne remplit rien. Ils
   restent utilisables pendant l'analyse (vérifié par un test sur le code).
5. **Côté citoyen** : sur la page de son signalement avec photo, quand l'analyse est active, une phrase : « Votre
   photo peut être analysée par une IA installée sur nos serveurs, pour aider à vérifier plus vite. C'est la
   Protection civile qui décide. » (et en arabe). La notice de confidentialité a un paragraphe sur ce traitement quand il est actif (le serveur ajoute
   `analyse_photo_active` à la notice).
6. **Français et arabe** : toutes les clés `ap.*` existent dans les deux langues (`application/i18n/analysePhoto.ts`).

## Tests

- `backend/tests/test_suite5_ecran.py` (10 tests sur le code du front) : bloc placé sous la photo, mention exacte en
  français et en arabe, clés identiques dans les deux langues, aucun appel à Confirmer ou Rejeter dans le bloc,
  boutons d'avis et motifs de la liste, précision par dictée, relance, phrase côté citoyen, événement en direct.
- Front : `npx tsc -b` sans erreur, `oxlint` sans nouvel avertissement (seulement les 2 connus d'`AssistantPage`).
- Les 23 fichiers de tests du serveur qui lisent le front passent (après la correction de deux tests de relecture
  faite sur la tâche 33 : messages arabes et liste des routes ouvertes).

## Ce qui n'est pas fait

- Pas de page de statistiques des avis à l'écran : la route existe (administrateur), l'écran pourra venir plus tard.
- La description écrite par le modèle reste en français (elle vient du modèle, elle n'est pas traduite).

## Points à faire valider

1. **PCO prévenu par le repli de routage** : il reçoit l'événement en direct comme les autres responsables du
   territoire ; sinon la fiche relit toutes les 15 s pendant l'analyse (seulement quand le flux est fermé).
2. **Description du modèle en français seulement**, même quand l'écran est en arabe (on ne traduit pas
   automatiquement une phrase d'IA). Les éléments, le passage, les états et les boutons sont, eux, traduits.
3. **Avis modifiable** depuis l'écran (le dernier compte ; chaque avis est journalisé), comme à la tâche 33.
4. **Texte arabe de la mention** : « مساعدة على التحقق: يجب أن تؤكدها الحماية المدنية » (même texte côté serveur).
   À faire relire par un arabophone.
5. **Route `referentiel`** : le front garde sa copie des listes (avec les libellés fr/ar) et n'appelle pas cette
   route ; un test vérifie que chaque code des listes du serveur (éléments, motifs, états, erreurs) a son libellé à
   l'écran.
