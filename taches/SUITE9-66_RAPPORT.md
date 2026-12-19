# Tâche 66 : préparation des modules et demandes de la Protection civile

Branche `suite9-66-pret-demandes`, partie de `suite9-64-attendus` (elle-même partie de `main` `77de071`), car la liste
fermée des actions vient du référentiel de la tâche 64. `main` n'est pas touché. Rien des lots 0 et 1 n'est modifié
(verrou des modules, signalement d'exercice, circuit réel, bandeau EXERCICE, IA d'aide muette, journal horodaté).

Décision 6 du 18/12 appliquée : sur le terrain, la Protection civile intervient ; les autres modules se préparent et
n'agissent qu'à sa demande. Aucune tâche autonome : un module ne peut pas se créer d'action (403).

## Ce qui est prêt

### Préparation de chaque module mobilisé

- `GET /api/plans/{id}/preparation` : pour chaque module mobilisé, les agents disponibles (nombre), les véhicules et
  engins prêts, les autres moyens prêts (inventaire du module, hors réserve), et la dernière déclaration.
- Les **noms des agents** (disponible, en mission, indisponible) ne vont qu'au PCF du module lui-même.
- Lecteurs : l'autorité du plan, la Protection civile (PCF et PCO du module 1) et le PCF de chaque module mobilisé
  (qui ne voit que son module). Les autres : 403 ; hors du territoire : 404.
- `POST /api/plans/{id}/preparation` : le PCF du module déclare « prêt » ou « pas prêt ». « Pas prêt » exige un motif
  prédéfini (agents insuffisants, agents en route, véhicules indisponibles, matériel manquant, accès coupé, autre) ;
  « autre » exige une précision dictée. La PC est prévenue (`MODULE_PAS_PRET`). Plan levé : 409.
- Nouvelle table `preparations_modules` (historique complet ; l'écran montre la dernière déclaration).

### Demandes précises de la PC à un module

- `GET /api/plans/{id}/demandes-pc` : la liste fermée par module mobilisé (référentiel de la tâche 64,
  `demandes_possibles(module, type)`), seulement pour la PC qui peut demander ; et les demandes.
- `POST /api/plans/{id}/demandes-pc` : une action de la liste du module, une précision dictée facultative, une
  intervention facultative (du territoire du plan). Action hors liste, d'un autre module ou interne au module : 422.
  Module non mobilisé : 422. Même action déjà ouverte pour ce module : 409.
- **Circuit existant repris** :
  - PCO de la PC → la demande attend son PCF (`a_valider`) ; le PCF la **transmet** ou **ne la transmet pas**
    (motif) ;
  - le PCF de la PC demande directement → transmise au PCF du module (`DEMANDE_ACTION_PC`) ;
  - le PCF du module **engage** ses agents par leur nom (au moins un), puis répond **« faite »** ou **« impossible »**
    avec un motif (aucun agent disponible, moyens indisponibles, accès impossible, danger pour les agents, hors des
    attributions, autre) ;
  - la PC peut **annuler** une demande ouverte (motif) ; le module est prévenu.
- Un module ne voit que les demandes qui lui ont été **transmises** (pas celles en attente de validation ni celles
  non transmises), et jamais celles d'un autre module (404).
- Nouvelle table `demandes_actions_pc` (référence `DPC-0001`…).

### Traçabilité

- Journal : `PREPARATION_DECLAREE`, `DEMANDE_PC_CREEE`, `DEMANDE_PC_TRANSMISE`, `DEMANDE_PC_REFUSEE`,
  `DEMANDE_PC_ENGAGEE`, `DEMANDE_PC_FAITE`, `DEMANDE_PC_IMPOSSIBLE`, `DEMANDE_PC_ANNULEE`, avec la fonction de
  l'auteur, sans la précision dictée.
- Main courante : nouvelle catégorie « Demandes de la Protection civile » (la préparation va dans « Modules »). La PC
  et l'autorité lisent tout ; un module ne lit que ses lignes ; la précision n'y figure pas.
- Routes, tables et événements décrits dans `docs-technique/LOTS_L1_L6.md`.
- 3 événements de notification ajoutés **à la fin** de l'énumération `Evenement` ; chaque message d'erreur et de
  notification a sa version arabe (`messages_ar.py`).

### Écrans (français et arabe)

- Deux onglets dans le suivi du plan et dans l'espace du plan : **« Préparation des modules »** et **« Demandes de la
  PC »**, affichés selon `peut_lire_preparation` et `peut_lire_demandes_pc` renvoyés par le serveur.
- Tout se choisit dans des puces (état, motif, module, action, agents) ; la précision est dictable, jamais seule.
- Les notifications ouvrent le bon onglet.

## Tests (lancés ici, la CI étant bloquée)

- `tests/test_suite9_preparation_demandes.py` : **6 réussis** (droits de lecture et noms pour le PCF du module ;
  « pas prêt » sans motif refusé, notification, journal, main courante ; action hors liste refusée ; aucune tâche
  autonome ; circuit PCO → PCF → module → faite ; impossible, non transmise, annulée ; doublon 409 ; lecture par
  module et 404 ; plan levé 409).
- Tests voisins (sécurité des routes, documentation, main courante, décisions des PCF, circuits PCF, arabe…) :
  **215 réussis**, et les 2 qui listaient les routes ont été mis à jour (`test_suite3_securite` : liste relue des
  routes ouvertes ; `test_documentation_lots` : routes de la tâche 64 ajoutées à la documentation).
- Suite complète du backend (sur `07c79ee`, branche reposée sur la tâche 64) : **1511 réussis, 7 sautés, 2 échecs**
  déjà présents et sans lien avec la tâche : `test_lint_suite11::test_ai_assistant_is_untouched` (il compare avec
  une référence `main` locale ancienne) et `test_suite6_integration::test_patch_equipe_reflete_le_code_de_la_branche`
  (il échoue aussi sur `main` `77de071` ; point déjà signalé dans le rapport de la tâche 64).
- Frontend : `tsc` sans erreur ; `lint` avec les 2 avertissements habituels d'AssistantPage. `build` : même blocage
  que pour la tâche 64 (police `@fontsource/manrope` non installée ici, je ne l'ai pas installée sans ton accord).

## Choix de l'application (à valider)

- Les listes de motifs (pas prêt, non transmise, impossible, annulation) et les états de la demande.
- Qui lit la préparation (autorité, PC, PCF du module) : le cahier le dit, le détail des noms réservé au PCF du module
  aussi ; compter « véhicules prêts » = véhicules et engins disponibles, « autres moyens » = le reste sauf la réserve.
- La PC demande une action à la fois ; une même action ne peut pas être ouverte deux fois pour le même module.
- Le délai pour exécuter une demande (30 min) est celui de la tâche 64 ; il n'est pas encore contrôlé ici (ce sera la
  note de la tâche 65).

## Points à faire valider

1. **Plan levé** : les demandes encore ouvertes restent dans leur état (plus rien ne peut être fait, 409). Faut-il les
   marquer « annulées » automatiquement à la levée ?
2. **Agents engagés sur une demande** : ils ne sont pas marqués « en mission » ni appelés comme pour une
   intervention. Faut-il les appeler (même circuit que les interventions) ?
3. **Phase** : les demandes sont possibles en urgence et en relèvement, mais la liste fermée est celle de l'urgence
   (le référentiel ne prévoit pas d'actions « à la demande de la PC » en relèvement).
4. **Module ajouté par l'autorité hors de la table du type** : il reçoit seulement les actions communes à tous les
   types (s'il y en a).
