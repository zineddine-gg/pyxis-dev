# Suite 11, tâche 82 : zone proposée par les règles (points 1, 2 et 12 de la suite 10)

Branche `suite11-82-zone-rayons`, partie de `suite11-81-securite-zone`. `main` n'est pas touché.

## Point 1 : rayons plus grands, réglables par l'administrateur
- `backend/app/modules/zone_evacuation_ia/regles.py` : rayons de base doublés (C1 1 000, C2 800, C3 1 000, C4 2 000,
  C5 1 600, C7 600, C8 600, C9 1 200, C10 600 ; défaut 1 000) et C6 à 10 000 m. Facteurs ThinkHazard inchangés (élevé
  x 1,5…) ; limite `RAYON_MAX` de 20 km inchangée. Nouvelle fonction `bases_parametres` : lit les rayons réglés.
- Table `parametres` : 11 colonnes `zone_rayon_c1_m` … `zone_rayon_c10_m`, `zone_rayon_defaut_m` (ajoutées dans
  `_ADDED_COLUMNS`, valeurs par défaut ci-dessus). `ParametresOut` / `ParametresIn` (bornes 50 m à 20 km, 422 sinon).
- `ZoneEvacuationService.proposer` prend les rayons réglés (ligne `Parametres` id 1).
- Écran administrateur, Paramètres : nouvelle section « Zone d'évacuation proposée par les règles », un champ par type,
  aide « Choix de l'application ; par défaut : … m ».
- Écran de la proposition : « Rayon proposé par l'application, à confirmer : … m » sous la raison (cercle seulement).

## Point 2 : ThinkHazard pour toute la wilaya
- Sous le niveau du risque, en petit : « Niveau pour toute la zone de Béjaïa (ThinkHazard ne donne pas de niveau plus
  précis) ». Le nom vient de la division renvoyée par le serveur.

## Point 12 : raison en arabe
- Quand le modèle répond sans `raison_ar` (patch d'ai-service pas appliqué), le serveur écrit un résumé arabe par les
  règles : type, niveau ThinkHazard, emprise proposée (rayon ou zone saisie), avec la mention que le détail est en
  français. Nouveau champ `raison_ar_regles` (vrai dans ce cas).
- Quand l'IA ne répond pas, la raison des règles a déjà sa version arabe (inchangé).

## Tests (ciblés)
- `test_suite10_zone_evacuation_ia.py` (attendus adaptés : C4 élevé = 3 000 m ; 3 tests ajoutés : rayons réglables et
  bornes, arabe écrit par les règles, arabe du modèle gardé) et `test_admin_wilaya.py` : **28 réussis**.
- `test_traductions_suite5`, `test_lint_suite11`, `test_suite2_arabe`, `test_suite8_kit_serveur` : **47 réussis** ;
  `test_pages_legales` : **10 réussis** (les textes de la suite 11 sont fusionnés avant ceux des pages légales).
- Écran : `tsc -b --noEmit` sans erreur ; `oxlint` : seulement les 2 avertissements déjà présents d'`AssistantPage`.

## Fichiers d'IA modifiés (pour Sami)
- `backend/app/modules/zone_evacuation_ia/regles.py`, `service.py`, `schemas.py`.
- Aucun changement du contrat avec ai-service (`raison_ar` reste facultatif).

## Points à valider
- Les rayons sont lus à chaque proposition : un réglage changé vaut tout de suite, pour toutes les autorités.
- Le résumé arabe écrit par les règles ne reprend pas le raisonnement du modèle (il ne traduit pas) : il dit seulement
  le type, le niveau et l'emprise. Le détail reste en français jusqu'au patch `raison_ar`.
