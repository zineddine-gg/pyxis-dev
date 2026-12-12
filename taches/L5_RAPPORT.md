# L5 — Plan ORSEC et citoyen (EQ02-454) : rapport

Branche `lot-L5`, partie de `main`. Pas de PR.

Il n'existe pas de `taches/L5.md` dans le dépôt : le travail suit l'analyse faite sur le PC (ticket EQ02-454) et les
règles de `CONSIGNES.md`. Les choix qui n'étaient pas tranchés sont marqués « choix de l'application » dans le code et
repris plus bas, à valider.

## Ce qui est fait

1. **Délibération et scans signés.** L'approbation d'un plan exige le numéro et la date de la délibération de l'APC
   (ou de l'APW) et le scan du plan imprimé, signé et cacheté (PDF, JPEG ou PNG, 10 Mo au plus, contrôle du contenu
   réel du fichier, droits vérifiés côté serveur). Le visa du wali exige de même le scan du plan visé. Les scans
   s'ouvrent depuis la fiche 10 de la consultation du plan.
2. **Historique des catastrophes (fiche 01).** Rempli d'office à partir des plans levés du territoire (rapports de
   levée archivés, exercices exclus), avec une saisie manuelle des événements antérieurs à l'application par le
   secrétaire général du territoire, et un retrait motivé.
3. **Missions par phase.** Chaque fiche module sépare les missions de la phase d'urgence et celles du relèvement
   (`missions_releve`). Les textes des missions ne sont pas modifiés : on les déplace d'une liste à l'autre.
4. **Suivi du relèvement.** Les quatre mesures des textes (décret 19-59, art. 18 ; loi 24-04, art. 80 : services
   essentiels, retour des sinistrés à une vie normale, reprise des activités économiques, soutien psychologique et
   santé ; relecture du 12/12), suivies par chaque module concerné : non commencée, en cours, faite, avec un
   commentaire dicté. Visible sur la console du plan (autorité) et dans le compte rendu de relèvement du PCF. Le suivi
   figure au rapport de levée (contenu et PDF). Chaque changement est journalisé et apparaît à la main courante.
5. **Page citoyenne « Risques de ma commune ».** Remplace les consignes fictives de `ConsignesPage.tsx` : choix de la
   commune, zones à risque sur une carte et en liste (type, niveau, portée, description, sources), puis les vraies
   consignes de chaque type de risque, saisies par l'administrateur. Aucune donnée personnelle.

## Routes

| Méthode | Route | Rôle |
| --- | --- | --- |
| POST | `/api/plans-orsec/{id}/scan-plan` | Déposer le scan du plan signé et cacheté (APC ou APW) |
| POST | `/api/plans-orsec/{id}/scan-visa` | Déposer le scan du plan visé (wali) |
| GET | `/api/plans-orsec/{id}/scan-{plan\|visa}` | Ouvrir un scan (lecteurs du plan) |
| GET | `/api/plans-orsec/{id}/historique` | Historique des catastrophes du territoire |
| POST | `/api/plans-orsec/{id}/historique` | Saisir un événement antérieur |
| POST | `/api/plans-orsec/{id}/historique/{evenement_id}/retirer` | Retirer un événement saisi, avec motif |
| GET | `/api/plans/{plan_id}/releve` | Suivi des mesures de relèvement d'un plan déclenché |
| PUT | `/api/plans/{plan_id}/releve/{mesure}` | Changer l'état et le commentaire d'une mesure (PCF ou PCO du module) |
| GET | `/api/public/risques-commune/{commune_id}` | Page citoyenne, publique, lecture seule |

La décision d'approbation existante (`POST /api/plans-orsec/{id}/decision`) prend en plus `deliberation_numero` et
`deliberation_date`.

## Tables et colonnes

- `plans_orsec` : `deliberation_numero`, `deliberation_date`, `scan_plan`, `scan_plan_le`, `scan_visa`, `scan_visa_le`
  (ajoutées par `_ADDED_COLUMNS`).
- `fiches_plan` : `missions_releve` (JSON).
- Nouvelle table `historique_catastrophes` (événements saisis à la main).
- Nouvelle table `suivis_releve` (plan, mesure, module, état, commentaire, auteur, date ; une ligne par plan, mesure
  et module).
- Réglage `MAX_SCAN_MB=10` ajouté aux deux `.env.example`. Les scans sont rangés sous `uploads/plans_orsec` (déjà
  ignoré par git), sous un nom tiré au hasard.

## Événements du journal

`PLAN_ORSEC_SCAN_DEPOSE`, `PLAN_ORSEC_SCAN_VISA_DEPOSE`, `HISTORIQUE_CATASTROPHE_AJOUTE`,
`HISTORIQUE_CATASTROPHE_RETIRE` et `RELEVE_MESURE` (aussi à la main courante, sans le commentaire).

## Écrans

- Rédaction du plan : fenêtre d'approbation (délibération, date, arrêté, scan) et nouvelle fenêtre de visa (rappel de la
  délibération, scan du visa ; bouton Viser inactif tant que le scan manque).
- Fiche module : missions en deux listes, urgence et relèvement, avec un bouton pour passer une mission de l'une à
  l'autre.
- Consultation du plan : fiche 01 (historique et saisie), fiche 07 (missions par phase), fiche 10 (délibération et
  scans).
- Console du plan déclenché et compte rendu de relèvement du PCF : suivi des mesures de relèvement.
- Citoyen : « Risques de ma commune » à la place des consignes fictives.
- Textes en français et en arabe dans `frontend/src/application/i18n/l5.ts` (et en ligne dans la consultation, comme le
  reste de cet écran).

## Tests

- Nouveau : `backend/tests/test_plan_citoyen_l5.py` (10 tests) et l'aide `backend/tests/plan_orsec_l5.py`.
- Mis à jour pour la nouvelle règle d'approbation : `test_visa_wali.py`, `test_cycle_semestre.py`, `test_sprint3.py` ;
  `test_access.py` reconnaît la nouvelle route publique.
- Lancés ici : les tests L5 et ceux des fichiers touchés (`test_plan_citoyen_l5`, `test_access`, `test_main_courante`,
  `test_deux_phases`, `test_zones_risque`, `test_visa_wali`, `test_cycle_semestre`, `test_sprint3`,
  `test_delegation_autorite`, `test_commission_pv`) : tout passe.
- **La suite complète n'a pas été lancée ici** (pour économiser les crédits) : à lancer sur le PC. Sur `main`, 5 échecs
  existent déjà (dictée et traduction : `test_dictee_metrics` ×4, `test_traduction::test_model_folder_is_detected`).
- Frontend : `npx tsc -b --noEmit`, `npm run lint` (aucune erreur, aucun nouvel avertissement) et `npm run build`
  passent.

## Choix de l'application, à valider

1. Aucune mission type n'est classée en relèvement d'office : chaque module range ses missions lui-même.
2. Bilan d'un événement de l'historique : somme des derniers points de situation de la Protection civile du plan.
3. L'historique couvre le territoire et ses communes, sans les exercices.
4. Un renvoi du plan efface le scan déposé ; les scans sont limités à 10 Mo.
5. (Relecture du 12/12) La liste des quatre mesures vient des textes ; seule leur répartition est un choix (OC-15) :
   services essentiels (M6, M8, M9, M11, M12), vie normale (M5, M7), reprise des activités économiques (M13, **à
   trancher**), soutien psychologique et santé (M3). Une mesure sans module qui puisse la suivre n'apparaît pas.
6. Un état par module, par mesure et par plan (pas par commune).
7. La levée n'est pas bloquée par une mesure non faite (seuls les comptes rendus la bloquent, comme avant).
8. Le commentaire du suivi n'est pas repris à la main courante, mais il figure au rapport de levée.
9. Page citoyenne : une zone de wilaya en cercle est reprise pour les communes qu'elle concerne (voir la relecture) ; la route est publique ;
   la commune choisie est gardée dans le navigateur (son numéro seulement), sinon celle du compte connecté.
10. Le motif de retrait d'un événement de l'historique se choisit dans une liste (précision dictée, obligatoire pour « autre »).
11. Le contenu fictif des consignes (`application/citizen/content.ts`) n'est plus affiché mais n'a pas été supprimé.

## Relecture du 12/12 (corrections)

- Mesures de relèvement remplacées par les 4 mesures de l'art. 18 / art. 80 (codes `services_essentiels`,
  `vie_normale`, `reprise_economique`, `soutien_psy_sante`) ; textes fr et ar (arabe des trois premières repris de la
  fiche 05 du document du plan ; « الدعم النفسي والخدمات الصحية » à vérifier sur le texte arabe de la loi). Les rapports
  levés avant gardent leurs anciens codes : l'écran affiche alors le libellé du serveur.
- Module libéré au relèvement (santé M3, solidarité M5 : absents de toute table du relèvement, OC-11) : il suit sa mesure
  s'il a été engagé sur le plan ; sinon pas de ligne (le total ne compte que des lignes remplissables). Choix à valider.
- Un module « en attente » (L1) ne déclare pas une mesure « en cours » ni « faite » (409) : son PCF l'engage d'abord.
- Page citoyenne : un cercle de la wilaya apparaît pour les communes de `SurveillanceZoneService.communes_de_la_zone`
  (citées, centre dans le cercle, commune la plus proche) : une seule règle dans l'application.
- Écran : type de risque traduit sur la page citoyenne et sur sa carte ; historique de la fiche 01 numéroté 1.د
  (après les rubriques du canevas, ajouté au sommaire) avec le type en arabe ; relèvement = « التعافي » partout dans L5 ;
  section « Mesures de relèvement » à l'écran du rapport de levée (comme le PDF) ; nom arabe des modules dans le suivi.
- Tests : `backend/tests/test_l5_relecture.py` (5) et `test_plan_citoyen_l5.py` mis à jour.
