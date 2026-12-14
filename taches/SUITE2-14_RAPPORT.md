# Suite 2, tâche 14 : application des décisions du 14/12

Branche : `suite2-14-decisions` (partie de `integration-suite`). Les décisions sont celles de l'utilisateur sur les
« points à faire valider » des tâches 1 à 13. Chaque décision a au moins un test dans
`backend/tests/test_suite2_decisions.py` (nouveau, 21 tests).

## Ce qui a été fait, décision par décision

| N° | Décision | Ce qui change | Test |
|---|---|---|---|
| 1 | Un exercice ne bloque jamais le vrai plan du même type | L'index unique `uq_plan_actif_type` porte maintenant sur `(territoire_id, type_code, exercice)` (recréé au démarrage s'il est ancien, `core/database.py`). `PlanService.declencher` ne cherche un plan déjà actif que parmi les plans réels pour un plan réel. Le déclenchement sur un territoire où un exercice du même type est en cours notifie l'autorité et son représentant (`EXERCICE_A_ARRETER`, marqué « [EXERCICE] », objet = le plan d'exercice) et journalise `EXERCICE_A_ARRETER` sur le plan d'exercice. La cascade vers les communes, le rattachement au plan de wilaya et la demande au niveau supérieur ne comparent plus un plan réel qu'aux plans réels. Les deux plans restent séparés (signalements, positions, journaux). | `test_d1_*` |
| 2 | La levée d'un plan rattaché reste au P/APC | Aucun changement de code ; le choix est écrit dans `PlanService.peut_lever` et dans le test du wali. | `test_d2_*` |
| 3 | Le PCO voit les agents venus d'une autre commune en renfort qu'il dirige | `SuiviService.agents_en_renfort` : agents de son module affectés à une intervention active qu'il dirige et qui répond à un renfort accepté ; un agent marqué « terminé » ou une intervention close sort de la carte. | `test_d3_*` |
| 4 | Agents proches : ignorer les positions de plus de 30 minutes | `POSITION_RECENTE = 30 min` ; l'agent reste dans la liste, en fin, sans distance ; l'écran affiche « position trop ancienne (il y a …) ». | `test_d4_*` |
| 5 | Le wali télécharge les traces d'un plan communal rattaché | Téléchargement permis à l'autorité du plan et à son représentant, et au wali (ou son représentant) quand le plan communal est rattaché à son plan de wilaya (même type, même nature), même après la levée. Journal `SUIVI_TRACES_TELECHARGEES` avec `par_wali`, notification `TRACES_SUIVI_TELECHARGEES` au P/APC. | `test_d5_*` |
| 6 | Dictée : garder la tâche 9 | Aucun changement. | — |
| 7 | Exercice d'un autre territoire : 404 partout | `ExerciceService._du_territoire` : 404 avant tout autre contrôle sur `annuler`, `avis`, `avis/relancer`, `arreter`, `lancer`. | `test_d7_*` |
| 8 | Anomalies d'évacuation : autorité, PCO et PCF de la Protection civile, pas les agents | Déjà le cas ; docstring mise à jour, test ajouté (un agent reçoit une liste vide, sans la précision). | `test_d8_*` |
| 9 | Marqueur d'exercice sur relances, interventions et signalements quand le seul plan actif est un exercice | `plans/perimetre.py` : `exercice_seul_sur`, `marqueur_exercice_objet`. `notifier` et `journaliser` ajoutent le marqueur pour un objet `signalement` ou `intervention` dans ce cas. | `test_d9_*` (3 tests) |
| 10 | Un exercice ne prend jamais de signalement réel | `condition_signalements` renvoie « aucun » pour un plan d'exercice (main courante, rapport, compteurs). | `test_d10_*` |
| 11 | Avis de levée à tous les modules mobilisés pendant le plan | `PlanService.lever` prend tous les modules du plan, même libérés avant (par exemple au passage en relèvement). | `test_d11_*` |
| 12 | Décisions du PCF : les PCO des modules concernés aussi | `DecisionPcfService` ajoute les PCO des modules concernés (territoire du plan et ses communes). | `test_d12_*` |
| 13 | KPI : 30 s aussi pendant un exercice ; la période glisse pendant une crise | 30 s : déjà le cas (tâche 10), testé. Nouveau `periodeGlissee` (`application/kpi.ts`) : pendant une crise, quand la période se termine « aujourd'hui » et que le jour change, la période avance d'autant (vérifié chaque minute). | `test_d13_*` (2 tests) |
| 14 | Journaux SUIVI_* dans la main courante ; carte sur le flux en direct | Nouvelle catégorie `suivi` de la main courante : début du suivi d'un compte (jamais la position), traces téléchargées ou supprimées. Droits : l'autorité lit tout ; un PCF ou un PCO ne lit que le début du suivi de son module, jamais les téléchargements (route réservée à l'autorité). Pas dans la chronologie du rapport de levée (qui garde son résumé par module). Le flux de la tâche 7 envoie un événement `suivi` (un numéro seulement) quand une position arrive sur un plan déclenché des territoires du compte ; la carte se recharge alors par sa route, et l'interrogation toutes les 15 s ne reprend que si le flux est coupé (`useSuiviEnDirect`). | `test_d14_*` (3 tests) |
| 15 | Délégation : « responsable de module (PCO) » | Message d'erreur, docstring et textes fr/ar de l'écran de délégation. Le mot « suppléant » de la fiche 03 du canevas (texte officiel) n'est pas touché. | `test_d15_*` |

## Fichiers touchés

- Backend : `plans/models.py`, `plans/repository.py`, `plans/service.py`, `plans/demandes.py`, `plans/perimetre.py`,
  `plans/main_courante.py`, `plans/schemas.py`, `core/database.py`, `notifications/service.py` (événements
  `EXERCICE_A_ARRETER` et `TRACES_SUIVI_TELECHARGEES` à la fin de l'énumération, reçus par les autorités),
  `notifications/flux.py`, `journal/service.py`, `journal/fonctions.py`, `exercices/service.py`,
  `demandes_pcf/decisions.py`, `suivi_gps/service.py`, `rapports/service.py`, `evacuations/service.py`,
  `renforts/relance.py`, `delegations/service.py`.
- Frontend : `application/kpi.ts`, `application/live.ts`, `application/notifications.ts`, `data/fluxNotifications.ts`,
  `domain/orsec.ts`, `domain/suiviPlan.ts`, `presentation/pro/pages/KpiPage.tsx`, `presentation/pro/suiviGps.tsx`,
  `presentation/pro/demandesPcf.tsx`, `i18n/suiviGps.ts`, `i18n/delegations.ts`.
- Documentation : `docs-technique/LOTS_L1_L6.md` (section « Suite 2, tâche 14 »).
- Aucune nouvelle table ni colonne ; un index recréé.

## Tests

- `backend/tests/test_suite2_decisions.py` : 21 tests, tous passés.
- Suite complète (4 processus, locale) : 738 réussis, 4 sautés (les mêmes qu'avant : modèles de dictée et de traduction absents).
- Frontend : `tsc -b` sans erreur, lint 2 avertissements (ceux d'AssistantPage, inchangés), `npm run build` réussi,
  parité fr/ar sans nouvel écart.

## Points à faire valider

1. **Sécurité (décision 9)** : avec le marqueur, un **vrai** signalement d'un citoyen, fait pendant un exercice sans
   plan réel, arrive aux PCO et PCF avec le préfixe « [EXERCICE] ». Risque : un secours réel pris pour un exercice.
   C'est appliqué comme demandé ; je propose de le revoir (par exemple un marqueur « exercice en cours » plutôt que
   « [EXERCICE] » sur un signalement de citoyen).
2. **Décision 1** : « arrêter l'exercice » est lu comme « lever le plan d'exercice ». L'autorité reçoit une invitation ;
   l'exercice n'est pas levé d'office. Ce n'est pas l'« arrêt » de l'article 47 (adoption du programme d'exercice).
3. **Décision 1** : un **exercice** reste refusé quand un plan (réel ou exercice) du même type est actif, comme pour les
   alertes (règle validée en L3).
4. **Décision 5** : avant, un niveau supérieur (wali, ministre) qui lit la carte d'un plan communal pouvait aussi
   télécharger ses traces. Maintenant, seuls l'autorité du plan (et son représentant) et le wali d'un plan rattaché
   téléchargent ; les autres niveaux supérieurs lisent la carte sans télécharger.
5. **Décision 14** : l'autorité lit tous les débuts de suivi (agents compris) dans la main courante, sans position ;
   un PCF ou un PCO ne lit que ceux de son module.
6. **Décision 14** : le flux annonce un nouveau numéro de position pour tout plan déclenché des territoires du compte ;
   la carte vérifie ensuite les droits. Un compte peut donc recevoir un signal pour un plan qu'il ne lit pas (sans
   aucune donnée).
7. **Décision 3** : « pendant ce renfort » = intervention active, agent pas « terminé », renfort accepté.
8. Textes arabes ajoutés à faire relire (titres des deux nouvelles notifications, catégorie « suivi », aide des agents
   proches, libellés de la délégation).

## Résultat

Suite complète verte en local (738 réussis, 4 sautés). La CI de la branche tourne au push.
