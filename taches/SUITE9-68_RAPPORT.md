# Tâche 68 : scénario de l'IA relié au vrai exercice

Branche `suite9-68-scenario`, partie de `main` (`b9061cd`, lots 0 et 1) avec le référentiel de la tâche 64 (fusion
`1863cbe`, conflits réglés en gardant les deux versions). `main` n'est pas touché. Rien des lots 0 et 1 n'est changé :
le démarrage passe par la route du lot 1 (`ExerciceService.creer_signalement`). Le code du service d'IA de l'équipe
n'est pas touché : ce qui le concerne est dans `taches/PATCH_EQUIPE_SCENARIO.md`.

Tout ce qui suit est un **choix de l'application, à écrire dans un futur OC**.

## Ce qui est prêt

### Scénario préparé pour l'exercice programmé

- Le **pilote** (réglage du lot 1, secrétaire général par défaut) prépare le scénario d'un exercice **arrêté** par
  l'autorité, ou lancé mais pas encore démarré. Le type et le territoire viennent du programme ; les **modules**
  viennent de la table du type (`modules_cibles`, champ qui existait et que personne ne remplissait, envoyé au service
  d'IA), pour les **2 phases**.
- Le scénario contient un **signalement de départ** et des **événements prévus** pris dans une liste fermée, avec leur
  heure relative : nouveau signalement, aggravation (la zone s'étend, nouvelles victimes, accès difficile), axe routier
  coupé, réseau coupé (électricité, gaz, eau potable, télécommunications). En urgence, l'heure compte depuis le
  démarrage ; en relèvement, depuis le passage du plan d'exercice en relèvement.
- **Sans le patch de l'équipe**, le serveur convertit le scénario actuel (`deroule_minute`) : il retire les modules
  qui ne sont pas prévus pour le type (affichés au pilote), classe chaque étape dans la liste fermée et écarte ce qui
  ne touche aucun module du type. **Si le service d'IA ne répond pas**, le serveur écrit un scénario par règles.
- Les joueurs ne voient jamais le scénario : il n'est lu que par le pilote, et il n'apparaît plus dans la page
  « Scénarios d'exercice IA » (IA1), où un PCO ou un PCF aurait pu le lire.

### Validation et démarrage

- Le pilote relit le scénario, puis le **valide** ou le rejette (et en demande un autre). Pour un exercice de wilaya,
  il choisit la commune du signalement de départ.
- « **Démarrer** » : refusé tant que l'exercice n'est pas lancé et en cours (409), ou sans scénario validé. Le
  serveur crée le signalement de départ **d'exercice** par la route du lot 1 : il part à la Protection civile comme un
  vrai, marqué « [EXERCICE] », et suit le vrai circuit jusqu'au plan.

### Moteur d'injection par règles (tâche de fond)

- `injecter_evenements_exercice`, à chaque tour des tâches de fond (et une tâche Celery). Il crée les événements
  prévus **à l'heure**, comme de vrais objets marqués exercice, et ne donne **jamais** de conseil :
  - **nouveau signalement** : un vrai signalement d'exercice (route du lot 1, au nom du pilote) ;
  - **aggravation, axe coupé, réseau coupé** : un message d'exercice (`EXERCICE_INJECTION`, à la fin de
    l'énumération), marqué « [EXERCICE] », aux PCF et PCO des modules concernés **du type** (jamais un autre module) :
    module 1 pour l'aggravation ; modules 2 et 8 (et la Protection civile) pour un axe ; module du réseau (et la
    Protection civile) pour un réseau.
- Seules des phrases fixes partent vers les joueurs (fr, avec leur version arabe) : rien de ce que l'IA a écrit.
- Un exercice terminé, ou dont le plan est levé, annule ce qui reste ; un vrai plan du même type sur le territoire
  aussi (le réel passe d'abord). Chaque injection est journalisée avec l'exercice (elle entre dans la chronologie et
  dans la note de la tâche 65).
- Le citoyen ne voit rien : ni message d'exercice, ni signalement d'exercice.

### Écran (français et arabe)

- Dans « Exercices », pour le pilote : **Scénario de l'exercice** (préparer, relire les événements des deux phases,
  modules retirés, valider ou rejeter, commune de départ pour une wilaya, démarrer, suivre l'état de chaque événement).

### Fichiers

- Serveur : `backend/app/modules/exercices/scenario.py` (conversion, scénario par règles, service, moteur),
  `exercices/models.py` (`ExerciceInjection`, colonnes), `exercices/router.py`, `exercices/schemas.py`,
  `scenarios_exercice/models.py` et `service.py` (lien à l'exercice, scénario d'exercice caché à IA1),
  `notifications/service.py`, `core/database.py`, `core/messages_ar.py`, `tasks.py`, `worker.py`.
- Écran : `domain/scenarioExercice.ts`, `data/exercicesApi.ts`, `application/exercices.ts`,
  `presentation/pro/scenarioExercice.tsx`, `ExercicesPage.tsx`, `application/i18n/suite9Scenario.ts`.
- Documentation : `docs-technique/LOTS_L1_L6.md` (section « Suite 9, tâche 68 »), `taches/PATCH_EQUIPE_SCENARIO.md`.

## Tests

`backend/tests/test_suite9_scenario_68.py` (6 tests) : conversion d'un scénario de l'IA (modules hors du type retirés,
liste fermée, format du patch filtré) ; scénario par règles sur les deux phases, limité aux modules du type ; circuit
complet (seul le pilote prépare et lit ; scénario absent de la page IA1 ; démarrage refusé sans scénario validé puis
sans exercice lancé ; signalement de départ d'exercice ; **injections à l'heure** : rien à 29 min, l'aggravation à
31, l'axe coupé à 46, le nouveau signalement à 91 ; jamais un module non prévu ; relèvement en attente du passage ;
**rien n'est visible du citoyen**) ; relèvement puis fin de l'exercice (événement du relèvement 30 min après le passage,
le reste annulé à la fin) ; scénario de l'IA converti, rejet et nouveau scénario ; messages arabes.

Résultats locaux (la CI est bloquée) :

- Tests voisins (scénario, sécurité, documentation, arabe, lot 1, relecture des lots, exercices L6, scénarios et
  simulation IA, référentiel 64, paramètres) : 118 passent.
- `npx tsc -b --noEmit` : aucune erreur. `npm run lint` : 2 avertissements, ceux d'`AssistantPage` déjà présents.
- `npm run build` : échoue sur `@fontsource/manrope` absent du `node_modules` local (il faut `npm ci`, non lancé).
- Suite complète du serveur : non lancée, à la demande de Zineddine (19/12, réduire la consommation) ; seuls les tests touchés par la tâche ont été lancés.

## Points à faire valider

1. **Liste fermée des événements** : nouveau signalement, aggravation, axe coupé, réseau coupé. Seul le nouveau
   signalement crée un objet du circuit ; les trois autres sont des messages d'exercice aux modules concernés (les
   modules agissent ensuite avec leurs outils, par exemple ceux de la tâche 67).
2. En relèvement, seuls l'axe coupé et le réseau coupé sont possibles (la Protection civile est libérée).
3. **Scénario par règles** quand le service d'IA ne répond pas (heures : 30, 45, 60, 90 min, puis 30 et 45 min après
   le passage en relèvement).
4. Le résumé écrit par l'IA (titre, objectif, contexte) est montré au pilote seulement ; rien de ce texte ne part aux
   joueurs.
5. Signalement de départ : la première catégorie du type (C1 séisme, C2 inondation, C4 incendie de forêt…), le nombre
   de personnes donné par l'IA (0 à 1 000) ou 0, la position au centre de la commune (règle du lot 1).
6. Un vrai plan du même type annule les événements qui restent (ils ne sont pas repoussés).
7. Le scénario se prépare dès que l'exercice est arrêté par l'autorité ; il ne change plus une fois démarré.
8. Le signalement de départ manuel du lot 1 reste possible à côté du scénario.
9. Les messages d'exercice vont aussi à la Protection civile pour un axe ou un réseau coupé en urgence (c'est elle qui
   intervient sur le terrain, décision 6).
10. Le scénario d'un exercice programmé est caché de la page IA1 et de la simulation IA4.
