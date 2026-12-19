# Suite 11, tâche 89 : point de situation pré-rempli (P2.2)

Branche `suite11-89-point-pre-rempli`, partie de `suite11-88-chiffres-tri-modules`. `main` n'est pas touché.

## Ce qui est fait (`pro/suiviPlan.tsx`, `PointDialog`)
- Le formulaire du point de situation est **pré-rempli avec le dernier point du même module** (et du même territoire
  s'il y en a un ; sinon le dernier du module) : les cinq chiffres, les moyens engagés, la précision des moyens et
  les besoins. Un bandeau le dit : « Rempli avec votre dernier point du … ».
- Les chiffres et tout le reste **restent modifiables**.
- Un moyen qui n'est plus recensé ou qui est indisponible n'est pas repris ; la quantité est bornée à celle
  recensée ; un besoin ne vise qu'un module encore proposé (le serveur refuserait sinon).
- Bouton **« Rien de changé, renvoyer »** : actif tant que rien n'a été modifié ; il envoie le point tel quel. Le
  serveur crée un **nouveau point, daté de son envoi** (aucune règle changée, pas de nouvelle route).
- Sans point précédent : formulaire vide, comme avant ; pas de bouton de renvoi.

## Tests
- Aucun test serveur touché (aucun changement serveur). `test_traductions_suite5`, `test_lint_suite11` : **réussis**.
- Écran : `tsc -b --noEmit` sans erreur ; `oxlint` : seulement les 2 avertissements déjà présents d'`AssistantPage`.

## Fichiers d'IA modifiés
- Aucun.

## Points à valider
- Un ancien point (texte libre des moyens, d'avant la version structurée) pré-remplit seulement la précision des
  moyens avec ce texte.
