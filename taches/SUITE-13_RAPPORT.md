# Suite, tâche 13 : suivi en direct (GPS) des PCO, des PCF et des agents

Branche : `suite-13-suivi-gps` (partie de `main`). Le suivi n'utilise pas le flux en direct de la tâche 7 (la carte se
recharge toutes les 15 s, comme les autres écrans du plan) : la branche ne dépend donc d'aucune autre.

Tout ce qui suit est un **choix de l'application** (loi 18-07 sur la protection des données personnelles) : aucun
texte ORSEC ne fixe ces règles.

## Ce qui a été fait

- **Qui est suivi, et quand** : seulement un PCO, un PCF ou un agent de module, seulement pendant le service, c'est-à-dire
  plan déclenché (réel ou exercice) sur son territoire **et** personne engagée :
  - PCF : son module est mobilisé sur le plan (engagé ou en attente) ;
  - PCO : son module est engagé ;
  - agent : son module est engagé et il a confirmé l'appel du plan.
  Jamais un citoyen, jamais une autorité : le serveur refuse (403 hors rôle suivi, 409 hors service).
- **Accord** : on reprend l'accord GPS de L4 (postes de commandement), qui se retire à tout moment. Sans accord, la
  personne n'envoie qu'une position choisie sur la carte. Les mêmes contrôles qu'en L4 s'appliquent à chaque position
  (Algérie, précision ≤ 1000 m, distance au territoire).
- **Navigateur** : un bandeau en haut de l'espace pro (« Vous êtes en service sur … : votre position est suivie ») avec la
  dernière position envoyée (« il y a 4 min »), le nombre de positions en attente, les boutons donner / retirer
  l'accord GPS et « Choisir ma position sur la carte ». Envoi toutes les 45 s, ou dès 50 m de déplacement. Hors
  réseau, les positions sont gardées dans le navigateur (500 au plus) et envoyées par lots de 120 au retour du réseau,
  avec leur heure de relevé.
- **Serveur** : chaque position est datée (pas plus de 2 min dans le futur, pas plus de 24 h dans le passé, pas avant le
  déclenchement du plan) ; une position à moins de 10 s d'une autre du même compte est ignorée (un renvoi de la file
  ne crée pas de doublon). Première position sur un plan : journal `SUIVI_DEBUT`.
- **Qui voit qui (contrôlé par le serveur)** :
  - le PCF voit les agents de son module sur son territoire ;
  - le PCO voit les agents de son module sur sa commune (ceux qu'il dirige) ;
  - l'autorité qui conduit le plan (et son représentant) voit les PCO et les PCF ;
  - chacun voit aussi sa propre position ;
  - tout autre compte : 403. Un exercice n'est jamais mêlé à un plan réel (positions d'un exercice seulement sur la carte
    de l'exercice, et inversement).
- **Carte du plan** : « Suivi en direct (n) » dans la situation et la console du plan, et après la levée : un point par
  personne, coloré par module (13 couleurs fixes), légende des modules, « il y a … », source (GPS ± m ou choisie sur la
  carte), rechargée toutes les 15 s tant que le plan est déclenché.
- **Renfort** : quand le PCF choisit les agents d'un renfort ou d'une demande de son PCO, les agents sont rangés du plus
  proche au plus loin du lieu du signalement, avec « à 2,4 km (il y a 4 min) ». La distance vient de la dernière
  position de l'agent sur un plan **réel** déclenché (jamais d'un exercice).
- **Conservation** : traces gardées 30 jours après la levée, puis supprimées par la tâche périodique
  (`supprimer_traces_suivi`, dans la boucle des tâches) ; la date de suppression est notée sur le plan et journalisée
  (`SUIVI_TRACES_SUPPRIMEES`). Pendant ces 30 jours, l'autorité peut télécharger les traces en CSV ou GPX (journal
  `SUIVI_TRACES_TELECHARGEES`) ; après la suppression : 409.
- **Rapport de levée** : seulement un résumé par module (PCO, PCF, nombre d'agents suivis, nombre de positions, premier
  et dernier relevé), dans les données du rapport et dans le PDF (section « Suivi en direct (résumé par module) »).
  Aucune position n'y figure.

## Routes, tables, écrans

- `GET /api/suivi/etat` : la personne connectée est-elle en service, sur quels plans, son accord GPS.
- `POST /api/suivi/positions` : envoi de 1 à 120 positions (file hors ligne comprise) ; 403 / 409 / 422.
- `GET /api/suivi/agents-proches?latitude&longitude` : PCF seulement (403 sinon).
- `GET /api/plans/{plan_id}/suivi` : dernières positions visibles selon le rôle (403 / 404).
- `GET /api/plans/{plan_id}/suivi/traces.csv` et `.gpx` : autorité seulement (403), 409 après suppression, 422 si format
  inconnu.
- Table `positions_suivi` (nouvelle). Colonne `plans.traces_suivi_supprimees_le` (dans `_ADDED_COLUMNS`). Aucun nouvel
  événement de notification.
- Backend : module `backend/app/modules/suivi_gps/` (models, service, schemas, router), `main.py`,
  `plans/models.py`, `core/database.py`, `rapports/service.py`, `rapports/pdf.py`, `tasks.py`.
- Frontend : `domain/suiviGps.ts`, `data/suiviGpsApi.ts`, `application/suiviGps.ts` (envoi et file hors ligne),
  `application/i18n/suiviGps.ts` (textes fr et ar), `presentation/pro/suiviGps.tsx` (bandeau et carte),
  `presentation/pro/suiviGpsCarte.ts`, `ProLayout.tsx`, `SituationPage.tsx`, `PlanConsolePage.tsx`, `demandesPcf.tsx`.

## Tests

- `backend/tests/test_suivi_gps.py` (nouveau, 10 tests) :
  - suivi seulement en service, jamais pour un citoyen ni hors engagement ;
  - GPS seulement avec l'accord, qui se retire (après retrait : position choisie sur la carte seulement) ;
  - file hors ligne : positions anciennes acceptées, doublons ignorés, positions trop anciennes ou futures refusées ;
  - visibilité contrôlée par le serveur (PCF, PCO, autorité, autre commune, citoyen) ;
  - exercice jamais mêlé à un plan réel ;
  - agents les plus proches pour le PCF (et 403 pour les autres), sans les positions d'un exercice ;
  - traces CSV et GPX pour l'autorité seulement, résumé dans le rapport, suppression après 30 jours (pas avant) ;
  - tâche périodique de suppression ;
  - écrans : textes fr et ar, bandeau, carte, agents proches, intervalle d'envoi entre 30 et 60 s, file hors ligne.
- Suite complète (sur `main` + cette tâche) : **662 passés, 4 ignorés**.
- Frontend : `tsc -b` sans erreur, lint 20 avertissements (inchangé, aucun dans les nouveaux fichiers),
  `npm run build` réussi, parité fr/ar sans nouvel écart.

## Points à faire valider

1. Définition du « service » : PCF dès que son module est mobilisé (même en attente), PCO quand son module est engagé,
   agent quand il a confirmé l'appel et que son module est engagé. Est-ce la bonne lecture ?
2. Envoi toutes les 45 s ou après 50 m, carte rechargée toutes les 15 s : ces valeurs conviennent-elles ?
3. Le PCO voit les agents de son module sur sa commune ; si un agent d'une autre commune vient en renfort, il ne le voit
   pas encore. Faut-il l'ajouter quand le renfort est dirigé par ce PCO ?
4. Agents proches : la distance vient de la dernière position sur n'importe quel plan réel déclenché, sans limite d'âge
   (l'âge est affiché). Faut-il ignorer les positions de plus d'une heure, par exemple ?
5. Seule l'autorité télécharge les traces. Le wali, quand il englobe un plan communal, doit-il le pouvoir aussi ?
6. Les journaux `SUIVI_DEBUT`, `SUIVI_TRACES_TELECHARGEES` et `SUIVI_TRACES_SUPPRIMEES` ne sont pas montrés dans la main
   courante du plan. Faut-il les y ajouter ?
7. Après l'intégration avec la tâche 7, faut-il passer la carte du suivi sur le flux en direct au lieu du
   rechargement toutes les 15 s ?
8. Textes arabes du suivi à faire relire (comme les autres textes ajoutés).

## Intégration

Fusionnée ensuite dans `integration-suite` (conflits gardés des deux côtés : rapport de levée, dictionnaires) ; les
routes du suivi sont ajoutées à `docs-technique/LOTS_L1_L6.md` et le test de la documentation les exige toutes. Suite
complète sur `integration-suite` : **717 passés, 4 ignorés** ; lint 2 avertissements (ceux d'AssistantPage, inchangés).
