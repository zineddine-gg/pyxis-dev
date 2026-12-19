# Suite 11, tâche 84 : écran « Accepter une demande de plan » refait, modules prévenus d'office

Branche `suite11-84-accepter-demande`, partie de `suite11-83-inscription`. `main` n'est pas touché.

## Règle du 19/12 : les modules ne se choisissent jamais
- Serveur (`evacuations/service.py`) : une évacuation (au déclenchement, pendant le plan, ou décision d'une ancienne
  proposition) prévient d'office **tous les modules mobilisés** sur le plan (`modules_prevenus`). Plus de liste
  « par défaut » 1, 2, 3, 7, 12 (`MODULES_PAR_DEFAUT` et `MODULE_SANTE` retirés de `evacuations/models.py`).
- Toute liste `modules` non vide envoyée est **refusée en 422** (« Les modules ne se choisissent pas… », en arabe
  aussi). Une liste vide (anciens clients) passe.
- Les options renvoient toujours la liste des modules mobilisés, pour l'affichage en lecture seule.
- Écran : plus de cases à cocher. « Seront prévenus : … » en lecture seule, aussi dans la décision d'une ancienne
  proposition (`DecisionForm`).

## Nouvel écran : fenêtre large en 3 étapes (`pro/fenetreDecision.tsx`, `fenetreDecision.css`)
- Un seul bouton « Accepter » sur la carte de la demande (la gravité n'est plus dans la carte ; le bouton du haut et
  le bandeau orange ont disparu). Il ouvre une fenêtre large (1 120 px au plus, pleine largeur sur téléphone), barre
  d'étapes « 1 Plan → 2 Zone → 3 Prévenus » cliquable.
  1. **Plan** : gravité en pastilles, **aucune pré-choisie** (le choix « automatique » n'est plus proposé ici) ;
     motif du déclenchement en pastilles et dictée ; vide, le motif de la demande est repris (le serveur le faisait
     déjà, c'est écrit sous le champ). Bouton « Suivant ».
  2. **Zone** (seulement pour C1, C2, C4, C5, C6, C9, hors niveau national ; sautée pour les autres types, car le
     serveur refuse une évacuation au déclenchement pour eux) : grande carte à gauche, résumé en puces à droite
     (rayon ou zone à risque, niveau ThinkHazard cité en petit avec « niveau pour toute la zone de Béjaïa »,
     « environ N constructions », « N établissements de santé »…, « À confirmer », « Données manquantes (N) » et
     « Pourquoi cette zone » repliés). Boutons « Garder », « Modifier » (mode cercle ou zone à risque, rayon, centre
     déplacé au clic) et « Refuser la proposition » (tracé libre). Puis motif de l'évacuation (pastilles, dictée) et
     consignes (pastilles, dictée).
  3. **Prévenus et récapitulatif** : modules mobilisés en lecture seule ; récapitulatif (type, territoire, gravité,
     motif, zone, rayon, motif de l'évacuation, consignes) ; **un seul bouton « Déclencher le plan »**, qui
     déclenche le plan et décide l'évacuation. S'il manque quelque chose, le bouton est grisé, la raison est écrite
     dessous et l'étape concernée est marquée en rouge dans la barre (avec un texte pour les lecteurs d'écran).
- La confirmation `window.confirm` d'avant est retirée : l'étape 3 est la relecture.
- « Évacuer » pendant le plan (espace du plan, page Évacuations, onglet Évacuations) : même fenêtre, étapes 2 et 3
  seulement, bouton « Décider l'évacuation ».
- Pas de débordement : les pastilles passent à la ligne, les textes se coupent, carte et résumé passent l'un sous
  l'autre sous 860 px ; cibles de 44 px ; composants `rc-*` et rouge de marque.
- Gardé : proposition par l'IA ou par les règles, coupée en exercice ; l'autorité seule décide ; rayons de la tâche 82.

## Autres corrections
- **Pluriels** de la raison des règles (`zone_evacuation_ia/service.py`) : singulier et pluriel écrits en entier
  (« 4 établissements de santé », « 11 équipements sportifs ou culturels », « 2 postes de sécurité ») ; en arabe,
  forme « مؤسسات صحية: 4 » qui évite l'accord du nombre. Même chose dans le résumé à l'écran.
- **Jargon retiré** : « Choix de l'application : l'autorité du plan décide seule… » devient « L'autorité du plan décide
  de l'évacuation. La Protection civile signale une évacuation non faite. » (FR et AR).

## Déclenchement direct par le P/APC ou le wali
- Il n'a plus d'écran depuis le 17/12 (EQ02-483 : « Un plan se déclenche depuis une demande reçue ; un exercice se
  lance depuis Exercices », `ep.console.comment`). Je ne l'ai pas recréé. La fenêtre le permet sans travail en plus
  (`FenetreDecision` avec `declenchement` et `source` vide ou plan). **À valider** : faut-il remettre un bouton
  « Déclencher un plan » sans demande, et où ?

## Autres écrans où des modules se choisissent (pas par l'autorité, laissés tels quels)
- Registre des décisions des PCF (`pro/demandesPcf.tsx`, `RegistreDecisionsPcf`) : le **PCF** coche les modules
  concernés par sa décision.
- Demandes de renfort et besoins des modules : le PCO ou le PCF choisit **à quel module** il demande de l'aide.
- Aucun autre écran ne fait choisir à l'autorité les modules prévenus.

## Tests
- Adaptés : `test_evacuations` (tous les modules mobilisés prévenus, liste refusée en 422 ; une évacuation décidée
  avant la règle est écrite en base pour garder le test des droits de la main courante), `test_lot0_verrou_modules`,
  `test_relecture_lots_0_1`, `test_suite10_zone_evacuation_ia` (test des pluriels ajouté).
- Lancement : `test_evacuations`, `test_alerte_evacuation_l3`, `test_relecture_lots_0_1`, `test_lot0_verrou_modules`,
  `test_suite10_zone_evacuation_ia`, `test_anomalies_evacuation_ia`, `test_main_courante`,
  `test_scenario_complet_l1_l6`, `test_suite2_arabe`, `test_traductions_suite5`, `test_lint_suite11`,
  `test_pages_legales`, `test_suite3_securite` : **175 réussis, 1 échec** :
  `test_main_courante::test_aucune_donnee_personnelle_ni_texte_libre`, qui **réussit relancé seul** (13 réussis sur le
  fichier) : il dépend de l'ordre des tests, sans lien avec cette tâche.
- Écran : `tsc -b --noEmit` sans erreur ; `oxlint` : seulement les 2 avertissements déjà présents d'`AssistantPage`.
- Je n'ai pas pu ouvrir l'écran dans un navigateur depuis la machine de travail : à regarder sur ton PC (ordinateur
  et téléphone, français et arabe).

## Fichiers d'IA modifiés (pour Sami)
- `backend/app/modules/zone_evacuation_ia/service.py` (pluriels de la raison des règles seulement).
- Écran de la proposition : `PropositionZoneBloc` remplacé par le résumé de `fenetreDecision.tsx` (mêmes données).

## Points à valider
1. Gravité : le choix « automatique » (critique si le signalement l'est) n'est plus proposé dans la fenêtre ;
   l'autorité choisit normale ou critique. Le serveur l'accepte toujours si un autre client l'envoie vide.
2. Une liste de modules envoyée est refusée (422) plutôt qu'ignorée.
3. Déclenchement direct sans demande : voir plus haut.
