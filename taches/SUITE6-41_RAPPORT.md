# Suite 6, tâche 41 : anomalies d'un plan (règles d'abord, IA ensuite)

Branche `suite6-41-anomalies`, partie de `suite6-40-dossier`.

## Ce qui est fait

**Premier temps, sans IA** (`backend/app/modules/conseil_ia/regles.py`). Quinze contrôles écrits à la main, chacun avec une
gravité, un texte en français et en arabe, et une justification affichée. Les seuils sont des **choix de l'application**
(réglables par `CONSEIL_REGLAGES`) ; aucun texte officiel ne les fixe et l'écran le dit.

| Règle | Ce qu'elle constate |
|---|---|
| evacuation_exigee_absente | risque C1, C2, C4, C5, C6 ou C9 sans aucune évacuation enregistrée (L3) |
| evacuation_sans_abri | évacuation décidée, aucun site d'hébergement ouvert pour le plan |
| evacuation_sans_transport | évacuation décidée sans le module 12 |
| evacuation_sans_perimetre | évacuation décidée sans zone ni rayon |
| module_sans_point | module engagé depuis 60 min sans point de situation |
| renfort_sans_reponse | demande de renfort sans réponse depuis 30 min |
| module_sans_responsable | module mobilisé sans PCF ni PCO joignable sur le territoire |
| agent_deja_occupe | agent confirmé sur ce plan et sur un autre plan en cours |
| signalements_groupes | 3 signalements à moins de 1 km en 2 h, aucune intervention à moins de 2 km |
| victimes_en_baisse | décès en baisse, ou disparus en baisse sans hausse ailleurs dans le bilan |
| heberges_au_dessus | site d'hébergement au-dessus de sa capacité |
| moyens_au_dessus | moyens engagés au-dessus de ce qui est recensé |
| zone_interdite_apres_levee | plan levé, zone encore interdite (sauf si un autre plan en cours la couvre) |
| relevement_sans_mesure | relèvement depuis 24 h sans mesure lancée |
| exercice_ouvert | EXERCICE ouvert depuis plus de 12 h |

**Sans doublon** : une ligne par (plan, clé) dans `conseil_anomalies`. Une anomalie qui disparaît est marquée « disparue ».

**Pas de retour toutes les minutes** :
- « vue » reste vue ;
- « fausse alerte » ne revient jamais ;
- « reportée » (30, 60 ou 180 min) revient à l'heure dite ;
- « corrigée » revient seulement si la règle la voit encore 30 min après.

**Fausse alerte** : motif prédéfini (donnée ailleurs, situation connue, règle inadaptée, erreur de saisie, autre). « Autre »
demande une précision, qui peut être dictée. Chaque traitement est journalisé (`CONSEIL_ANOMALIE_TRAITEE`).

**Pas de recopie des incidents d'évacuation.** La consigne parle de `incidents_evacuation`, mais cette table n'existe pas
ici ; la plus proche est `anomalies_evacuation` (signalées par la Protection civile). La ligne de la règle pointe vers elle
(`deja_signalee_par_pc`) au lieu de la recopier.

**Deuxième temps, IA** (`anomalies.classer`, route `POST /api/conseil/plans/{id}/anomalies/classer`). L'IA reçoit le
dossier de situation (sans nom ni téléphone) et les anomalies ouvertes. Elle classe, relie celles qui ont la même cause,
explique quoi vérifier, et peut **supposer** jusqu'à 5 autres anomalies, affichées « supposé par l'IA, à vérifier ».

Le serveur contrôle chaque élément de la réponse et retire :
- une clé ou un fait inconnu ;
- un chiffre qui n'est ni dans le dossier ni dans le texte de la règle ;
- une supposition sans fait.

Les retraits sont comptés dans le journal (`CONSEIL_ANOMALIES_CLASSEES`). Quand l'IA est éteinte, injoignable ou trop
lente, la route répond `{"disponible": false, "raison": …}` et les règles restent affichées. Pour l'instant l'appel est
direct ; il passera par la file de la tâche 43.

**Droits** : ceux du dossier (tâche 40).
- L'autorité voit tout, le PCF et le PCO voient leur module et les anomalies sans module.
- Citoyen, agent, admin et SG sans `plan:lire` : 403.
- Seuls l'autorité (sauf le SG) et le PCF du module concerné traitent une anomalie.

**Réglages ajoutés** (`config.py`) : `CONSEIL_IA_ACTIVE` (faux par défaut), `CONSEIL_IA_URL` (par défaut
`AI_SERVICE_URL/conseil/...`), `CONSEIL_IA_DELAI_SECONDES` (300), `CONSEIL_REGLAGES`.

**Routes** :
- `GET /api/conseil/plans/{id}/anomalies?langue=fr|ar`
- `GET /api/conseil/anomalies/choix`
- `POST /api/conseil/anomalies/{id}/traiter`
- `POST /api/conseil/plans/{id}/anomalies/classer`

## Tests

`tests/test_suite6_anomalies.py` : **21 tests verts**. Ils couvrent :
- chaque règle testable sans GPS, et les règles après levée et en relèvement ;
- l'absence de doublon, les quatre états, le motif obligatoire, le report puis le retour ;
- les droits ;
- le classement IA avec un faux modèle : 1 clé inventée, 2 chiffres inventés, 2 faits inventés et 1 supposition sans fait,
  tous retirés et comptés ;
- l'IA éteinte ;
- aucun téléphone dans ce qui part au modèle.

Avec ces tests : `test_suite2_arabe` (12 verts, après ajout de deux gabarits du dossier de la tâche 40 que ce test signalait),
`test_suite6_dossier` (11 verts) et `test_lint_suite11` (verts).

## Points à faire valider

1. **« Agent sur une zone interdite »** n'est pas fait : l'application n'a pas la position des agents. Il faudrait le GPS
   des agents, ce qui demande une décision (loi 18-07).
2. Les **seuils** (60 min, 30 min, 3 signalements/1 km/2 h, 12 h, 24 h) sont des choix de l'application, à faire valider
   par la Protection civile.
3. **« Évacuation exigée »** suit la règle L3 du code (types C1, C2, C4, C5, C6, C9). Si la règle 8 de la consigne (« la PC
   propose ») change cela, la règle devra suivre.
4. Les **faits du dossier** que l'IA reçoit sont en français. Leur affichage en arabe passe par la traduction des gabarits
   connus ; les autres restent en français pour l'instant (à reprendre en tâche 44 pour « Pourquoi ? »).
