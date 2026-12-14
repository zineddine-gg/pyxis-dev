# Suite 3 — Le wali prend en charge les plans communaux rattachés : rapport

Branche : `suite-3-wali` (partie de `main` à jour, 214e8d3).

## Constat

Quand le wali déclenche le plan de wilaya d'un type, les plans communaux actifs du même type (et de même nature,
exercice ou réel) lui sont déjà rattachés (`plan_englobant_id`, `PlanService._englober` et `_informer_wali`). Mais
chaque décision sur un plan vérifiait seulement `conduit_crise(user, plan.territoire)` : le wali lisait le plan
communal rattaché sans pouvoir y décider (403 sur la gravité, la phase, l'évacuation, les anomalies, les réquisitions).

## Ce qui a été fait

1. **Droit de décider** (`app/modules/plans/destinataires.py`, nouvelles fonctions) :
   - `plan_englobant_actif(plan)` : le plan de niveau supérieur rattaché, tant qu'il est actif, du même type et de même
     nature ;
   - `par_autorite_englobante(user, plan)` : le plan au titre duquel le compte décide quand il n'est ni l'autorité du
     plan ni son représentant, mais conduit le plan qui l'englobe (wali ou son représentant en cours) ;
   - `conduit_plan(user, plan)` : autorité du plan ou son représentant, **ou** autorité du plan englobant ou son
     représentant. Remplace `conduit_crise` partout où l'on décide sur un plan ;
   - `represente_plan`, `au_nom_de_plan` : « au nom de » qui (journal, réquisition), avec en plus
     `autorite_englobante: true`, `plan_englobant` (id) et `plan_englobant_reference` dans les détails du journal quand
     la décision vient du wali ;
   - `informer_decision` : après chaque décision, l'autorité représentée l'apprend (ACTE_REPRESENTANT, comme avant)
     et, si la décision vient du wali, le président de l'APC (et son représentant en cours) reçoit
     **DECISION_AUTORITE_ENGLOBANTE** (nouvel événement, ajouté à la FIN de l'énumération `Evenement` et aux événements
     des autorités).
2. **Actions vérifiées et corrigées une à une** :
   - gravité (`PlanService.changer_gravite`) et phase (`changer_phase`, `_appliquer_phase`) : `_gerable` accepte le
     wali ;
   - évacuation : options du formulaire, décision directe (`creer`), décision, refus et levée d'une évacuation
     (`_a_decider`), `peut_decider` ;
   - anomalies d'évacuation : `peut_traiter`, `traiter` ;
   - réquisitions : `peut_gerer` (registre, enregistrer, restituer) ;
   - lecture de tout : déjà possible (l'autorité d'un niveau supérieur lit le plan, la main courante, le bilan, les
     évacuations, les anomalies, le registre) ; vérifiée par les tests.
3. **Droits du P/APC gardés** : rien ne lui est retiré ; ses propres décisions ne portent pas la marque du wali.
   **La levée reste au P/APC** (`_gerable(..., englobante=False)` dans `lever`, nouveau `PlanService.peut_lever`) :
   la consigne ne cite pas la levée parmi les décisions du wali (voir points à faire valider).
4. **Fin du rattachement** : le droit du wali ne vaut que tant que son plan de wilaya est actif (même type, même nature).
5. **Écran** : `PlanOut` reçoit `peut_lever` et `par_autorite_englobante`. Console du plan : le bouton « Lever le plan »
   et l'encadré de levée bloquée suivent `peut_lever` ; une ligne dit au wali qu'il décide au titre du plan de wilaya,
   que l'autorité du plan est prévenue et garde la levée. Titre de la notification et ligne de la console en français
   et en arabe ; la notification sonne (`EVENEMENTS_BIP`) et ouvre l'évacuation ou le plan.

## Routes, tables, écrans touchés

- Routes (droits élargis, mêmes chemins) : `POST /api/plans/{id}/gravite`, `POST /api/plans/{id}/phase`,
  `GET /api/plans/{id}/evacuations/options`, `POST /api/plans/{id}/evacuations`, `POST /api/evacuations/{id}/decider`,
  `/refuser`, `/lever`, `POST /api/evacuations/anomalies/{id}/traiter`, `GET|POST /api/plans/{id}/requisitions`,
  `POST /api/requisitions/{id}/restituer`. `GET /api/plans/{id}` : champs `peut_lever`, `par_autorite_englobante`.
  `POST /api/plans/{id}/lever` : inchangé (P/APC ou son représentant seulement).
- Tables : aucune nouvelle table ni colonne (pas de `_ADDED_COLUMNS`).
- Notifications : `DECISION_AUTORITE_ENGLOBANTE` (fin de l'énumération).
- Code : `plans/destinataires.py`, `plans/service.py`, `plans/router.py`, `plans/schemas.py`, `evacuations/service.py`,
  `requisitions/service.py`, `notifications/service.py`.
- Écrans : `PlanConsolePage.tsx`, `domain/orsec.ts`, `application/notifications.ts`, `i18n/delegations.ts` (fr et ar).

## Tests

Fichier `backend/tests/test_wali_plans_rattaches.py` (5 tests, plan de wilaya + plan communal rattaché, et deux plans
de types différents) :

- `test_le_wali_decide_sur_le_plan_communal_rattache` : gravité, évacuation décidée, anomalie traitée, évacuation
  levée, réquisition enregistrée puis restituée, passage en relèvement ; chaque ligne du journal (auteur, plan de wilaya,
  pas de « au nom de ») ; 7 notifications au P/APC, aucune au wali ; lecture de tout ; levée refusée au wali (403) ;
  le P/APC garde ses droits et sa décision ne porte pas la marque du wali.
- `test_plan_communal_d_un_autre_type_reste_a_son_autorite` : plan communal C4 (feu de forêt) non rattaché au plan de
  wilaya C2 : lecture seule pour le wali (403 sur gravité, phase, évacuation, réquisition), aucune notification ; un
  autre P/APC n'a aucun droit sur le plan d'El Kseur.
- `test_plan_de_wilaya_leve_rend_la_main_au_president_de_l_apc` : plan de wilaya levé, le wali ne décide plus.
- `test_le_representant_du_wali_decide_au_nom_du_wali` : le SG de la wilaya, représentant désigné, décide « au nom du
  wali » ; le wali (ACTE_REPRESENTANT) et le P/APC (DECISION_AUTORITE_ENGLOBANTE) sont prévenus ; pas de levée.
- `test_ecran_textes_en_francais_et_en_arabe` : titre et ligne de console en fr et en ar, événement dans
  `EVENEMENTS_BIP` et dans le routage des notifications.

Sans la correction, les trois premiers tests de décision échouent (vérifié). Frontend : `tsc -b` sans erreur,
`npm run lint` sans nouvel avertissement (20 avant, 20 après).

Suite complète (`pytest -n 4`) : **657 passés, 4 ignorés** (dictée et traduction sans modèle), 0 échec.

## Choix faits (choix de l'application, aucun texte ne les fixe)

- Le droit du wali vient du rattachement (`plan_englobant_id`), seulement tant que le plan de wilaya est actif et du
  même type ; un plan d'un autre type n'est pas rattaché (règle L1 existante).
- Un seul niveau : le ministre, s'il déclenchait un plan national, déciderait sur les plans de wilaya rattachés (même
  règle), pas sur les plans communaux rattachés à ces derniers.
- Le wali agit en son nom (pas « au nom du P/APC ») ; le journal dit au titre de quel plan.
- Le P/APC et son représentant en cours sont prévenus de chaque décision du wali ; le wali n'est pas prévenu de ses
  propres décisions.

## Points à faire valider

1. **Levée du plan communal par le wali** : la consigne ne la cite pas. Elle reste au P/APC (le wali, en levant son
   plan de wilaya, propose déjà la levée aux plans englobés). Faut-il la lui ouvrir ?
2. **Poste fixe déclaré par l'autorité** (L4, `postes_commandement._declarant_fixe`) et **points au niveau supérieur**
   du plan communal : laissés à l'autorité du plan. Le point au niveau supérieur est envoyé au wali : il n'a pas de sens
   que le wali se l'envoie. À confirmer pour le poste fixe.
3. **Phase** : quand le wali passe son plan de wilaya en relèvement, les plans englobés gardent leur phase et leurs
   autorités reçoivent une proposition (règle existante). Le wali peut désormais aussi changer lui-même la phase d'un
   plan communal rattaché : à confirmer que les deux coexistent.
4. **Textes des notifications** envoyés en français par le serveur (comme les autres) : traités avec la tâche 5.
