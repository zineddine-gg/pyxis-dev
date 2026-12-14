# Suite 1 — Scénario complet L1 à L6 : rapport

Branche : `suite-1-scenario` (partie de `main` à jour, 214e8d3).

## Ce qui a été fait

Un nouveau fichier de tests, `backend/tests/test_scenario_complet_l1_l6.py`, joue trois scénarios de bout en bout par l'API,
avec les comptes de démonstration d'El Kseur. À chaque étape, il vérifie aussi qu'un compte d'une autre commune (Béjaïa) est
refusé (403 ou 404) et que l'action est journalisée.

1. **Crise réelle, du signalement au rapport de levée** (`test_crise_reelle_du_signalement_au_rapport_de_levee`).
   Signalement d'un citoyen, confirmation par le PCO, alerte de l'autorité, déclenchement du plan C2 avec zone
   d'évacuation (l'alerte est close), tente du poste de commandement, intervention, demande de renfort au module 2
   (validée par le PCF du module 1, envoyée par le PCF du module 2, module 2 engagé, PCO du module 2 présent sous la
   tente), demande interne servie, point de situation, gravité « critique » (délai 30 → 15 min), rappel de la
   Protection civile sans point, anomalie d'évacuation « non faite » traitée, réquisition puis restitution, passage en
   relèvement, mesures de relèvement, levée refusée (409) tant que les comptes rendus manquent, remise des comptes rendus,
   levée, avis de levée, rapport de levée (sections à l'écran et titres du PDF), journal.
2. **Exercice programmé pendant une crise réelle**
   (`test_exercice_programme_lance_sans_public_et_separe_de_la_crise_reelle`). Un plan réel C4 est en cours ; un
   exercice C2 est programmé, reçoit l'avis du PC, est arrêté puis lancé le jour prévu. On vérifie que la page publique
   montre le plan réel et pas l'exercice, que l'avis de déclenchement porte « [EXERCICE] », que la main courante,
   les points de situation et le rapport de levée de l'exercice ne contiennent rien de la crise réelle (et que celle-ci
   garde ses données), que les citoyens ne reçoivent rien de l'exercice, que la levée de l'exercice ne lève pas le
   plan réel, et que les lignes du journal de l'exercice portent le marqueur `exercice`.
3. **Représentant de l'autorité**
   (`test_le_representant_conduit_la_crise_au_nom_du_president_de_l_apc`). Le P/APC délègue au SG ; le SG déclenche
   le plan avec évacuation, change la gravité, envoie un point au wali et passe en relèvement, chaque fois « au nom du
   P/APC » dans le journal ; le P/APC reçoit les avis `ACTE_REPRESENTANT` ; le SG ne touche pas au plan de Béjaïa ;
   après révocation, le SG n'a plus accès au plan et le P/APC garde la main.

## Défauts trouvés par le scénario et corrigés

- **Le rapport de levée d'un exercice comptait l'intervention réelle** faite pendant l'exercice (même territoire), et
  sa main courante et son tableau de situation la montraient aussi. Correction dans
  `backend/app/modules/plans/perimetre.py` : nouvelle fonction `crises_reelles_pendant(db, plan)` ; quand un exercice
  recoupe une crise réelle (territoire et période), `condition_signalements` ne lui donne aucun signalement. Le code
  commun est regroupé dans `_plans_qui_recoupent` (`plans_concurrents` n'a pas changé de comportement).
- **Les citoyens recevaient les consignes au déclenchement d'un exercice et l'avis de levée de l'exercice.**
  Correction dans `backend/app/modules/plans/service.py` : ces deux avis ne partent que pour un plan réel (comme les
  alertes d'exercice depuis la relecture L3).
- **Le marqueur d'exercice manquait dans le journal** pour `PLAN_LEVE`, `PLAN_PHASE`, `PLAN_GRAVITE` et
  `EVACUATION_DECIDEE` (évacuation validée sur proposition), alors que CONSIGNES.md demande que chaque action le
  porte. Ajouté (`exercice=plan.exercice`) dans `plans/service.py` et `evacuations/service.py`.

## Routes, tables, écrans touchés

- Aucune route ni table nouvelle. Aucun écran modifié.
- Comportement modifié : `GET /api/rapports/{id}`, `/pdf`, main courante et tableau de situation d'un exercice pendant
  une crise réelle (plus de données réelles) ; notifications citoyennes des exercices (plus aucune) ; détails du journal
  (marqueur d'exercice en plus).

## Tests

- `backend/tests/test_scenario_complet_l1_l6.py` : 3 passés.
- Suite complète (`pytest -n 4`) :

Résultat le 14/12/2026 : **655 passés, 4 sautés** (7 min 18 s), dont les 3 tests du scénario. Aucun test existant
n'a eu à changer : aucun ne vérifiait qu'un citoyen reçoit les avis d'un exercice.

## Choix faits (choix de l'application, pas des textes)

- Un exercice qui recoupe une crise réelle ne reprend aucun signalement ni aucune intervention, même ceux faits avant la
  crise réelle : il reste une simulation.
- Un exercice n'est jamais annoncé aux citoyens, ni au déclenchement ni à la levée.

## Points à faire valider

1. **Exercice sans crise réelle en cours** : il lit toujours les signalements (réels) de son territoire, comme avant.
   Faut-il qu'un exercice ne prenne jamais de signalement réel, même sans crise réelle en cours ?
2. **Avis de levée aux modules libérés** : pour un plan C2, la Protection civile (module 1) est libérée au passage en
   relèvement et ne reçoit donc pas l'avis `PLAN_LEVE`. C'est le comportement actuel ; le scénario le vérifie tel quel.
   À confirmer.
3. **Code de refus incohérent** : un P/APC d'une autre commune reçoit 403 sur `POST /api/exercices/{id}/lancer`, mais
   404 sur `/avis` et `/arreter`. Le test accepte les deux ; à harmoniser (404 partout ?) dans la tâche 2 si vous le
   souhaitez.
4. **Marqueur d'exercice dans le journal** : ajouté sur les actions de plan touchées par le scénario. Une revue de
   toutes les actions journalisées (interventions, renforts, réquisitions…) reste à faire ; je propose de la faire
   dans la relecture croisée (tâche 2).
