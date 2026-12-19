# Suite 11, tâche 85 : consignes publiques par type de risque (point 5)

Branche `suite11-85-consignes-publiques`, partie de `suite11-84-accepter-demande`. `main` n'est pas touché.

## Ce qui est fait
- Route publique **`GET /api/public/consignes`** (sans compte) : pour chaque type C1 à C10, les consignes **déjà
  saisies** dans l'application (table des types de catastrophe, modifiable par l'administrateur). Un type sans
  consigne (texte vide ou seulement des espaces) n'est pas renvoyé. Rien n'est inventé. Ajoutée à la liste des
  routes publiques relues (`test_access`).
- Page citoyenne « Risques de ma commune » (`ConsignesPage.tsx`) :
  - les consignes par type de risque passent **en premier**, sans commune choisie ;
  - `?risque=C4` ouvre directement les consignes de ce type ;
  - une consigne vide ne s'affiche pas ;
  - en dessous : choix de la commune, liste des zones, **carte repliée** (comme avant). Les consignes ne sont plus
    répétées dans la partie de la commune.
- Page d'accueil (`landing/sections/Risks.jsx`) : chaque risque mène à `/consignes?risque=…`. Correspondance (choix
  de l'application) : séisme et glissement de terrain → C1 ; inondation → C2 ; incendie de forêt → C4 ; canicule,
  vents et tempêtes de sable, vague de froid → C3 ; accident industriel → C5.

## Tests
- Nouveau `test_suite11_consignes_publiques.py` (2 tests : exactement les consignes de la base, une consigne vidée
  n'est plus publiée), `test_access`, `test_suite10_citoyen`, `test_lint_suite11`, `test_traductions_suite5`,
  `test_suite3_securite` : **56 réussis**.
- Écran : `tsc -b --noEmit` sans erreur ; `oxlint` : seulement les 2 avertissements déjà présents d'`AssistantPage`.

## Fichiers d'IA modifiés
- Aucun.

## Points à valider
- Les consignes saisies n'existent qu'en français dans la base : en arabe, le titre du type est traduit, le texte
  des étapes reste celui saisi par l'administrateur.
- La correspondance des 8 risques de la page d'accueil avec les types C1 à C10 (ci-dessus).
