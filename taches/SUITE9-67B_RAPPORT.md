# Tâche 67b : outils métier des modules 6, 9, 11, 5, 3 et 13

Branche `suite9-67b-outils`, partie de `suite9-67a-outils` (même paquet `outils_metier`, même onglet « Outils des
modules », même route du citoyen) ; elle contient donc aussi la tâche 67a. `main` n'est pas touché. Rien des lots 0
et 1 n'est modifié (verrou des modules, signalement d'exercice, circuit réel, bandeau EXERCICE, IA d'aide muette,
journal horodaté). Le code du service IA de l'équipe n'est pas touché.

Chaque outil est un **choix de l'application, à écrire dans un futur OC**. Les champs sont vides et remplis par le
module : aucun secteur, établissement, lieu, nombre ou coût n'est pré-rempli ni inventé (décision 7 du 18/12).

## Ce qui est prêt

### Modules 6, 9 et 11 : état d'un réseau par secteur

- Réseaux : électricité et gaz (module 6), eau potable (module 9), télécommunications (module 11). Chaque module ne
  tient que ses réseaux ; un secteur est unique par plan et par réseau (409 sinon).
- État en liste fermée : normal, perturbé, coupé ; nombre de foyers touchés facultatif.
- **Qualité de l'eau reliée à la consigne au citoyen** : pour l'eau, la qualité est obligatoire (potable, à faire
  bouillir, non potable) ; elle est refusée pour les autres réseaux. « À faire bouillir » et « non potable » donnent une
  consigne fixe en français et en arabe, montrée au module avant l'enregistrement et au citoyen de la commune.

### Modules 5 et 9 : points de distribution

- Le module place le point sur la carte, lui donne un nom et choisit ce qui est distribué (liste fermée : eau, vivres,
  produits non alimentaires). Le module 5 ouvre toutes les natures, le module 9 l'eau seulement.
- Seul le module qui a ouvert un point le ferme, le rouvre ou met à jour le nombre de personnes servies.

### Module 3 : places à l'hôpital et évacuations sanitaires, en chiffres seulement

- Établissements saisis par le module 3 (nom de l'établissement, lits au total, lits libres ; les lits libres ne
  dépassent pas le total). Totaux du plan affichés.
- Évacuation sanitaire : établissement d'arrivée, lieu de départ, nombre de blessés ; référence `EVS-…` ; « en route »
  puis « arrivée ».
- **Loi 18-07** : aucune colonne de nom, de prénom, d'identité ou de diagnostic dans les tables (vérifié par un test) ;
  l'écran rappelle de ne saisir aucun nom de personne.

### Module 13 : recensement des dégâts, coûts et rapport

- Ligne de recensement : lieu, catégorie (habitations, bâtiments publics, routes et ouvrages, réseaux, agriculture,
  commerces), gravité (légers, moyens, graves, détruit), nombre, coût estimé en dinars (facultatif). Correction de la
  gravité, du nombre et du coût.
- Totaux par catégorie et par gravité, coût total, nombre de lignes sans coût.
- **Rapport du module** : photographie des totaux, avec une observation dictée facultative, référence `RDG-…`,
  remise à l'autorité du plan (`DEGATS_RAPPORT_REMIS`, ajouté à la fin de l'énumération). Refusé si rien n'est
  recensé (409).

### Droits

- **Seul le module concerné écrit**, mobilisé et non libéré, plan déclenché (403 sinon ; 409 après la levée ou si le
  module est libéré). **L'autorité et la Protection civile lisent**, ainsi que les PCF et PCO des modules concernés.
  Hors territoire : 403/404.
- **Le citoyen voit seulement ce qui le concerne** : `GET /api/situation/outils` rend en plus, pour sa commune et un
  plan réel seulement, les secteurs où l'eau n'est pas potable (avec la consigne) et les points de distribution
  ouverts. Rien pendant un exercice.
- Route `GET /api/plans/{id}/outils/droits` complétée (réseaux, distribution, santé, dégâts).
- Chaque action est journalisée (`RESEAU_ETAT`, `DISTRIBUTION_OUVERTE`, `DISTRIBUTION_MAJ`, `DISTRIBUTION_FERMEE`,
  `PLACES_HOPITAL`, `EVACUATION_SANITAIRE`, `EVACUATION_SANITAIRE_ARRIVEE`, `DEGATS_RECENSES`, `DEGATS_CORRIGES`,
  `DEGATS_RAPPORT_REMIS`).
- Tous les messages d'erreur et de notification ont leur version arabe (`messages_ar.py`).

### Écrans (français et arabe)

- Dans la vue « Outils des modules » (espace du plan et suivi), quatre sections de plus, montrées selon les droits
  rendus par le serveur : réseaux (réseau, état et qualité en puces, consigne affichée), distribution (carte : toucher
  pour placer, nature en puces, ouvrir, fermer, personnes servies), santé (chiffres, mise à jour des places,
  évacuations, arrivée), dégâts (catégorie et gravité en puces, totaux, correction, rapport avec observation dictée).
- La vue s'ouvre désormais aussi aux PCF et PCO des modules 3, 5, 6, 9, 11 et 13.
- Notification `DEGATS_RAPPORT_REMIS` : ouvre l'onglet « Outils des modules » ; ajoutée à la liste du bip.
- Page des alertes du citoyen : « Eau du robinet » (secteur et consigne) et « Points de distribution ouverts »
  (aussi sur la carte).

### Fichiers

- Serveur : `backend/app/modules/outils_metier/models_terrain.py`, `service_terrain.py`, `schemas_terrain.py`,
  `router_terrain.py` ; compléments dans `schemas.py`, `service.py`, `router.py` (droits, citoyen) ;
  `notifications/service.py` ; `core/messages_ar.py` ; `main.py`.
- Écrans : `domain/outilsTerrain.ts`, `data/outilsTerrainApi.ts`, `application/outilsTerrain.ts`,
  `presentation/pro/outilsTerrain.tsx`, `application/i18n/suite9Terrain.ts` ; compléments dans `domain/outilsMetier.ts`,
  `presentation/pro/outilsMetier.tsx`, `OutilsCitoyenSection.tsx`, `notifications.ts`, `orsec.ts`.
- Documentation : `docs-technique/LOTS_L1_L6.md` (section « Suite 9, tâche 67b » : routes, tables, événement). Aucune
  colonne ajoutée à une table existante.

## Tests

`backend/tests/test_suite9_outils_67b.py` (8 tests) : droits des réseaux (chaque module ses réseaux, lecture par
l'autorité, refus du citoyen) ; qualité de l'eau obligatoire et consigne au citoyen ; points de distribution (natures
par module, seul l'auteur change) ; santé en chiffres et aucune colonne de nom ; dégâts (totaux, correction, rapport,
409 sans recensement, notification de l'autorité) ; lecture seule après la levée et rien pour le citoyen pendant un
exercice ; route des droits ; messages arabes. Les listes de routes des tests de sécurité et la documentation des lots
sont à jour.

Résultats locaux (la CI est bloquée) :

- Tests voisins (8 tests de la tâche, 67a, sécurité, documentation, arabe, hébergement, SMS, textes et écrans des
  suites 4 à 6, pages légales…) : tous passent (123 puis 167).
- `npx tsc -b --noEmit` : aucune erreur. `npm run lint` : 2 avertissements, ceux d'`AssistantPage` déjà présents.
- `npm run build` : échoue sur `@fontsource/manrope` absent du `node_modules` local (il faut `npm ci`, non lancé).
- Suite complète du serveur (`pytest -n 3`) : **1 507 passent, 7 ignorés, 2 échouent**. Les 2 échecs existaient déjà
  et ne viennent pas de cette tâche : `test_lint_suite11::test_ai_assistant_is_untouched` compare au `main` local
  périmé de la machine, et `test_suite6_integration::test_patch_equipe_reflete_le_code_de_la_branche` échoue aussi
  sur `main` (`77de071`).

## Points à faire valider

1. Le citoyen voit les consignes sur l'eau et les points de distribution ouverts, pas les coupures d'électricité, de
   gaz ou de télécommunications (elles ne lui donnent pas de consigne).
2. Les listes fermées (états, qualités, natures distribuées, catégories et gravités des dégâts) et les deux consignes
   sur l'eau sont des choix de l'application, à écrire dans un futur OC.
3. Le module 9 n'ouvre que des points de distribution d'eau ; le module 5 ouvre toutes les natures.
4. L'arrivée d'une évacuation sanitaire ne change pas les lits libres : le module 3 les met à jour lui-même.
5. Le nom de l'établissement de santé est saisi par le module 3 ; aucune colonne ne permet un nom de personne ou un
   diagnostic.
6. Le coût des dégâts est une estimation facultative en dinars ; les lignes sans coût sont comptées à part.
7. Le rapport du module 13 est une photographie des totaux ; il peut être remis plusieurs fois (chaque remise garde sa
   référence).
8. Limites (choix de l'application) : 500 lignes par outil et par plan, 200 caractères par champ, 10 000 lits par
   établissement, 500 blessés par évacuation.
9. Aucune notification pour les réseaux et la distribution (les écrans ouverts se mettent à jour) ; seule la remise
   du rapport des dégâts prévient l'autorité.
10. Pas d'écriture dans la main courante, comme en 67a.
