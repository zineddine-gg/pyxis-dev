# Tâche 69 : intégration de la suite 9

`suite9-69-integration` part de `suite9-65-note` (`main` `b9061cd` avec les lots 0 et 1, et la tâche 64), puis réunit
`suite9-63-zsms`, `suite9-66-pret-demandes`, `suite9-67b-outils` (qui contient 67a) et `suite9-68-scenario`. Les
conflits sont réglés en gardant les deux versions (messages arabes, événements de notification, listes de routes,
documentation, index des traductions avec les pages légales en dernier, routes et écrans des exercices 65 et 68).
`main` n'est pas touché.

Une fois les branches réunies, la note de la tâche 65 lit les demandes de la Protection civile de la tâche 66 : les
actions « à la demande de la PC » comptent quand la PC les a demandées.

## Résultats locaux (la CI est bloquée)

- Tests ciblés de chaque tâche (suite 9 : 63, 64, 66, 67a, 67b, 65, 68 ; SMS ; sécurité ; documentation ; arabe ;
  pages légales ; paramètres ; lots 0 et 1 ; exercices L6 ; scénarios IA ; conseiller) : **251 passent**.
- Suite complète du serveur : non lancée, à la demande de Zineddine (19/12, réduire la consommation).
- `npx tsc -b --noEmit` : aucune erreur. `npm run lint` : 2 avertissements, ceux d'`AssistantPage` déjà présents.
- `npm run build` : échoue sur `@fontsource/manrope` absent du `node_modules` local (il faut `npm ci`, non lancé).

## Choix de l'application à faire valider

Chaque rapport `taches/SUITE9-<n>_RAPPORT.md` les détaille. Les principaux :

1. **63** : accusés des SMS (ZSMS) repris sur la nouvelle base.
2. **64** : actions attendues sans texte marquées « choix de l'application » ; délais indicatifs réglables.
3. **66** : liste fermée des demandes de la PC par module ; motifs de « pas prêt ».
4. **67a et 67b** : listes fermées des outils (modèles de communiqué, états des axes et des réseaux, natures
   distribuées, catégories des dégâts) ; le citoyen voit les sites ouverts, les axes fermés, les consignes sur l'eau et
   les points de distribution ; santé en chiffres seulement.
5. **65** : grille de la note (poids, barème 100 / 50 / 0, module 1 compté double, autorité 12 + 8) ; actions non vues
   par la machine comptées après un constat du pilote ; relecture de l'IA seulement après la fin de l'exercice.
6. **68** : quatre événements possibles ; scénario par règles si le service d'IA ne répond pas ; messages d'exercice aux
   modules concernés du type ; scénario d'exercice caché de la page IA1.
7. Le vrai test d'envoi de SMS n'a pas été fait (il attend l'accord de Zineddine).
