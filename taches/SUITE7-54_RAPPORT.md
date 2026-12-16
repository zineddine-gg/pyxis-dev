# Suite 7, tâche 54 : mesures du relèvement visibles

Branche : `suite7-54-mesures-releve` (partie de `suite7-53-integration`).

## Constat

En phase de relèvement, le PCF ne voyait les mesures (décret 19-59, art. 18 ; loi 24-04, art. 80) qu'en ouvrant un
compte rendu, et l'autorité les trouvait repliées en bas de la console du plan.

## Ce qui est fait (écran seulement)

- **Comptes rendus du PCF** : en haut de la page, un bloc « Mesures du relèvement (n/total faites) » pour chaque plan
  en cours, avec seulement les lignes de son module. Chaque ligne montre la mesure, l'état (non commencée, en cours,
  faite), la date de mise à jour et un bouton **« Remplir »** qui ouvre la saisie existante (état en choix prédéfinis
  + commentaire dicté). Après l'enregistrement, la saisie se referme. La saisie dans un compte rendu ouvert reste là.
- **Console du plan de l'autorité** : le même bloc, avec toutes les mesures de tous les modules, déplacé en haut
  (juste sous la phase du plan, avant le bilan et les points de situation) et **ouvert par défaut**. Il n'apparaît plus
  en bas.
- Le bloc ne s'affiche qu'en phase de relèvement (comme avant). Textes en français et en arabe (`s7.mr.*`).
- **Rien ne change côté serveur ni dans les droits** : aucune ligne de `backend/app` touchée ; la lecture et la saisie
  passent par la route existante de L5, qui contrôle qui peut modifier quelle ligne.

## Point à faire valider

- Le bloc du PCF part des plans de ses comptes rendus (un compte rendu existe pour chaque module mobilisé). Un plan en
  relèvement sans aucun compte rendu de son module n'apparaît donc pas en haut de la page. Je n'ai pas ajouté de route
  pour ce cas (consigne : rien côté serveur).

## Vérifications ici

- `test_suite7_mesures_releve.py` (3 tests : place et ouverture du bloc sur la console, bloc du PCF avec « Remplir »,
  textes fr/ar) : verts. `tsc -b` sans erreur, `oxlint` sans nouvel avertissement.
