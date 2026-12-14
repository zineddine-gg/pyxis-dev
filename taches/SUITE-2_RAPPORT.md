# Suite 2 — Relecture croisée de L1, L2 et L4 : rapport

Branche : `suite-2-relecture` (partie de `main` à jour, 214e8d3).

## Méthode

- Lecture du code des renforts (validation par le PCF, circuit de PCF à PCF, relances), des demandes internes et
  messages entre PCF, des réquisitions, du contrôle des moyens, des délégations (représentant) et du journal.
- Sonde de toutes les routes `/api` (300 couples méthode/route, hors IA, dictée et traduction) avec 10 comptes
  (citoyen, agent, PCO, PCF, autorités d'El Kseur et de Béjaïa, wali, directeur de wilaya), des identifiants existants,
  inconnus et invalides : **aucune erreur 500**. Les lectures réussies par un compte d'une autre commune ne portent que
  sur le référentiel des zones à risque de la wilaya (lecture voulue).
- Recherche des courses : la tâche des relances écrit par mises à jour conditionnelles, mais les réponses des
  utilisateurs lisaient puis écrivaient sans condition.

## Corrections (un test chacune, `backend/tests/test_relecture_suite2.py`)

1. **Marqueur d'exercice absent du journal** pour une vingtaine d'actions sur un plan (points de situation, points au
   niveau supérieur, évacuations refusées, levées ou retirées, relèvement, rappels, comptes rendus…). CONSIGNES.md veut
   que chaque action le porte. Correction centrale dans `journaliser` (`app/modules/journal/service.py`) : si l'action
   porte sur un plan (objet `plan`, ou détail `plan=`) d'exercice et que l'appel ne l'a pas mis, `exercice: true` est
   ajouté. Un plan réel n'a rien de plus.
   Test : `test_toute_action_sur_un_plan_d_exercice_porte_le_marqueur`.
2. **Renfort traité deux fois (L1, L4).** Un PCF qui validait (ou refusait) pendant que la tâche des relances transmettait
   la demande d'office la transmettait une seconde fois ; deux réponses en même temps (PCF de la commune et de la wilaya,
   ou PCO et clôture) pouvaient engager le module deux fois. Correction dans `app/modules/renforts/service.py` : fonction
   `prendre`, mise à jour conditionnelle (état lu et pas encore de décision), utilisée par `valider`, `rejeter`,
   `accepter`, `refuser`, `envoyer_par_pcf` et `refuser_par_pcf` ; sinon 409 « rechargez la page ».
   Tests : `test_validation_du_pcf_pendant_la_transmission_d_office`, `test_deux_reponses_au_meme_renfort`.
3. **Demande interne servie deux fois (L4).** Même défaut pour l'envoi ou le refus du PCF pendant une autre réponse ou
   l'annulation par la clôture de l'intervention. Correction dans `app/modules/demandes_pcf/service.py` (`_prendre`).
   Test : `test_deux_reponses_a_la_meme_demande_interne`.
4. **Réquisition restituée deux fois (L4)** : deux restitutions simultanées écrivaient deux lignes au journal et deux
   avis. Correction dans `app/modules/requisitions/service.py` (mise à jour conditionnelle sur `restitue_le`).
   Test : `test_deux_restitutions_de_la_meme_requisition`.

Chaque test échoue sans sa correction (vérifié) et passe avec.

## Routes, tables, écrans touchés

- Aucune route, table ni colonne nouvelle ; aucun écran modifié.
- Nouveau cas 409 sur : `POST /api/demandes-renfort/{id}/valider`, `/rejeter`, `/accepter`, `/refuser`, `/envoyer`,
  `/refus-pcf`, `POST /api/demandes-internes/{id}/envoyer`, `/refuser`, `POST /api/requisitions/{id}/restituer`.

## Tests

- `backend/tests/test_relecture_suite2.py` : 5 passés.
- Tests voisins (renforts, relances, circuit PCF, demandes internes, postes, réquisitions, corrections L4) : passés.
- Suite complète (`pytest -n 4`, 14/12/2026) : **657 passés, 4 sautés** (7 min 23 s).

## Relu sans défaut confirmé

- Délégations (L2) : la délégation cesse si l'autorité change, si un compte est désactivé, ou si le délégué change de
  rôle ou de territoire ; une seule délégation à la fois par territoire ; désignations et plan ORSEC exclus.
- Contrôle des moyens (L4) : rappel une fois par période, directeur de la commune puis de la wilaya.
- Réquisitions : droits (autorité ou représentant, PCF des modules mobilisés en lecture), dates, levée.

## Points à faire valider (non corrigés)

1. **Accès de l'agent aux anomalies d'évacuation** : un agent du module 1 lit `GET /api/plans/{id}/anomalies-evacuation`.
   Si c'est voulu (il fait le porte-à-porte), rien à faire ; sinon, à restreindre au PCO et au PCF.
2. **Codes de refus des exercices (L6)** : 403 sur `/api/exercices/{id}/lancer` pour une autre commune, 404 sur `/avis`
   et `/arreter` (vu en tâche 1). Hors du périmètre L1, L2, L4 : non modifié.
3. **Relances sans marqueur d'exercice** : les renforts, interventions et signalements n'en portent pas (le module des
   relances le dit : le marqueur n'existe que sur les plans). Faut-il le porter aussi sur ces actions quand le seul plan
   du territoire est un exercice ?
4. **Textes arabes** : laissés à la tâche 5 (audit fr/ar), pour ne pas faire deux fois le même travail.
