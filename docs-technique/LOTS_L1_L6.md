# Lots L1 à L6 : ce qui a été ajouté

Pour l'équipe (front, back, pôle IA). Relu dans le code de `main` (commit 214e8d3), pas dans les rapports seuls. Le test
`backend/tests/test_documentation_lots.py` vérifie que chaque route, table, colonne et événement cité ici existe.

Règles communes à tous les lots :
- les droits sont contrôlés par le serveur, presque toujours dans le service du module : 403 (rôle), 404 (objet d'un
  autre territoire), 409 (état), 422 (saisie) ;
- chaque action est journalisée (journal en ajout seul), avec le marqueur d'exercice quand elle touche un plan ;
- « représentant » = représentant en cours du wali ou du P/APC (L2), reconnu par `conduit_crise`
  (`plans/destinataires.py`) ;
- pas d'Alembic : nouvelles tables par `create_all`, colonnes ajoutées par `_ADDED_COLUMNS` (`core/database.py`) ;
  nouveaux événements à la fin de `Evenement` (`notifications/service.py`) ;
- textes d'écran en français et en arabe (`frontend/src/application/i18n/`).

Les « choix de l'application » listés ici ne viennent pas du décret 19-59 ni de la loi 24-04 : ils restent à faire
valider.

## L1 : renforts validés par le PCF, modules en attente ou engagés, gravité, plusieurs plans

Modules touchés : `plans` (`engagement.py`, `delais.py`), `renforts` (`service.py`, `relance.py`).

| Méthode | Route | Qui peut l'appeler |
|---|---|---|
| POST | /api/plans | (modifiée) autorité du niveau et du territoire, ou son représentant ; un plan actif par type et par territoire (409) |
| POST | /api/plans/{plan_id}/phase | (modifiée) autorité du plan ou son représentant ; les modules du relèvement arrivent « en attente » |
| POST | /api/plans/{plan_id}/gravite | autorité du plan ou son représentant, motif prédéfini |
| POST | /api/plans/{plan_id}/modules/{numero}/engager | PCF du module sur le territoire du plan (à défaut, celui de la wilaya pour un plan communal) |
| POST | /api/plans/{plan_id}/modules/{numero}/attente | le même PCF, seulement si aucun agent du module n'est sur le terrain (409) ; le module 1 reste engagé |
| GET | /api/situation | (modifiée) tous les plans actifs qui couvrent la commune du compte |
| POST | /api/interventions/{intervention_id}/renforts | (modifiée) PCO du module 1 sur son intervention : la demande attend son PCF ; le PCF qui demande valide d'office |
| GET | /api/demandes-renfort/a-valider | PCF du module demandeur, même territoire |
| POST | /api/demandes-renfort/{renfort_id}/valider | le même PCF : la demande est transmise au module demandé |
| POST | /api/demandes-renfort/{renfort_id}/rejeter | le même PCF, motif prédéfini (précision obligatoire pour « autre ») |

Route retirée : `POST /api/plans/{plan_id}/modules` (module supplémentaire, OC-13 C6).

**Colonnes ajoutées** : `demandes_appui.transmise_le`, `demandes_appui.validation`, `demandes_appui.valide_par_id`,
`demandes_appui.valide_le`, `demandes_appui.rejet_code`, `demandes_appui.motif_rejet`, `demandes_appui.relances_pcf`,
`demandes_appui.derniere_relance_pcf_le`, `plans.gravite`, `plans.gravite_le`, `modules_mobilises.etat`,
`modules_mobilises.engage_le`, `modules_mobilises.engage_par_id`, `modules_mobilises.etat_le`,
`modules_mobilises.etat_motif_code`, `modules_mobilises.etat_motif`, `modules_mobilises.point_rappel_le`,
`modules_mobilises.point_retard_le`, `parametres.point_situation_critique_minutes`,
`parametres.point_situation_releve_minutes`, `parametres.point_superieur_critique_minutes`,
`parametres.point_superieur_releve_minutes`.
Index : `uq_plan_actif_type` (un plan déclenché par territoire et par type) remplace `uq_plan_actif`.

**Événements de notification** : `RENFORT_A_VALIDER`, `RENFORT_REJETE`, `RENFORT_TRANSMIS`,
`RELANCE_VALIDATION_RENFORT`, `MODULE_ENGAGE`, `MODULE_EN_ATTENTE`, `GRAVITE_PLAN`.

**Écrans** : validation des renforts (`presentation/pro/renforts.tsx`), gravité et état des modules sur la console du
plan (`gravite.tsx`, `suiviPlan.tsx`, `PlanConsolePage.tsx`), badges et bandeaux (`badges.tsx`, `SituationBanner.tsx`),
`SituationPage`, `TableauSituationPage`, `DemandesPage`, `InterventionsPage`.

**Réglages de l'admin** (Paramètres) : les quatre délais `point_*_critique_minutes` et `point_*_releve_minutes`.

**Choix de l'application** :
- modules mobilisés « en attente » au déclenchement et au passage en relèvement ; engagés par leur PCF ou par un
  renfort accepté ; la Protection civile (module 1) est engagée dès sa mobilisation ;
- un module en attente sur un plan réel ne lance pas d'intervention et n'envoie pas d'agents ;
- délais des points de situation (PCO → PCF / niveau supérieur) : urgence critique 15 min / 2 h, urgence normale
  30 min / 6 h, relèvement 120 min / 24 h ; retard signalé au double du délai ;
- la chaîne d'un renfort ne s'arrête jamais : un PCF muet après ses relances, ou absent, ne bloque pas la demande, qui
  part d'office (`validation` = « sans_reponse » ou « sans_pcf ») ;
- plusieurs plans actifs par territoire, un par type de catastrophe.

## L2 : représentant du wali ou du P/APC

Module ajouté : `delegations`. Effet sur les droits : `represente` / `conduit_crise` dans `plans/destinataires.py`.

| Méthode | Route | Qui peut l'appeler |
|---|---|---|
| GET | /api/delegations | autorité : les délégations de son territoire ; autre compte : celles dont il est le représentant |
| GET | /api/delegations/candidats | P/APC ou wali : comptes actifs de son territoire (rôles SG, directeur de module, responsable de module) |
| POST | /api/delegations | P/APC ou wali, pour un compte de son territoire ; 30 jours au plus ; pas de chevauchement (409) |
| POST | /api/delegations/{delegation_id}/revoquer | P/APC ou wali du territoire de la délégation ; 409 si déjà révoquée ou terminée |
| GET | /api/auth/me | (modifiée) donne la délégation en cours et les droits de crise qu'elle ouvre |

**Tables** : `delegations_autorite`.
**Colonnes ajoutées** : `demandes_declenchement.au_nom_de_id`.

**Événements de notification** : `DELEGATION_DONNEE`, `DELEGATION_REVOQUEE`, `ACTE_REPRESENTANT`.

**Écrans** : délégation et représentant dans le profil (`delegation.tsx`, `ProfilPage.tsx`), bandeau de la délégation
(`ProLayout.tsx`), menu ouvert au représentant (`menu.ts`, `CHEMINS_DELEGATION`).

**Choix de l'application** :
- délégation datée, motif prédéfini (absence, déplacement, empêchement, autre), 30 jours au plus, renouvelable ;
- le représentant reçoit seulement les droits de conduite de la crise (`PERMISSIONS_DELEGUEES` : déclencher, traiter
  une demande, lire les plans, les effectifs et les interventions) ; jamais les désignations, la rédaction, la
  commission, l'approbation ou le visa du plan ORSEC (`est_autorite` reste strict) ;
- l'autorité représentée apprend chaque acte fait en son nom (`ACTE_REPRESENTANT`).

## L3 : mise en alerte par l'autorité, évacuation au déclenchement, anomalies

Modules touchés : `plans` (`alerte_autorite.py`, `alertes_autorite_router.py`), `evacuations`.

| Méthode | Route | Qui peut l'appeler |
|---|---|---|
| GET | /api/alertes-autorite | droit `plan:lire` : alertes en cours du territoire du compte (et de ceux qu'il contient ou qui le contiennent) |
| GET | /api/alertes-autorite/options | droit `plan:declencher` : wali, P/APC ou leur représentant |
| POST | /api/alertes-autorite | wali (wilaya), P/APC (commune) ou leur représentant ; 409 si une alerte de même type et nature est en cours |
| GET | /api/alertes-autorite/{alerte_id} | droit `plan:lire`, alerte de son territoire |
| POST | /api/alertes-autorite/{alerte_id}/lever | l'autorité du territoire ou son représentant, motif prédéfini |
| GET | /api/alertes-autorite/{alerte_id}/pdf | comme le détail ; sert au wali à transmettre l'alerte au ministre sans compte |
| GET | /api/plans/evacuation-au-declenchement/options | wali, P/APC ou leur représentant (formulaire de déclenchement) |
| POST | /api/plans/{plan_id}/evacuations | (modifiée) l'autorité du plan décide directement ; la Protection civile reçoit 403 |
| POST | /api/evacuations/{evacuation_id}/anomalies | PCO ou PCF de la Protection civile |
| POST | /api/evacuations/anomalies/{anomalie_id}/traiter | autorité du plan ou son représentant, plan actif, motif prédéfini |
| GET | /api/plans/{plan_id}/anomalies-evacuation | autorité du plan et Protection civile concernée |

`POST /api/plans` et `POST /api/demandes/{demande_id}/traiter` prennent un champ `evacuation` ; `GET /api/situation` et
la situation publique renvoient `alertes_autorite`.

**Tables** : `alertes_autorite`, `anomalies_evacuation`.
**Colonnes ajoutées** : `evacuations.au_declenchement`.
Index : `uq_alerte_autorite_active_nature` (une alerte en cours par territoire, type et nature).

**Événements de notification** : `ALERTE_AUTORITE`, `ALERTE_AUTORITE_LEVEE`, `ALERTE_A_TRANSMETTRE`,
`EVACUATION_NON_FAITE`, `ANOMALIE_EVACUATION_TRAITEE`.

**Écrans** : bloc « Mises en alerte » de la console (`alertesAutorite.tsx`), zone d'évacuation dans le formulaire de
déclenchement (`DemandesPage`, `PlanConsolePage`), anomalies dans les évacuations (`evacuations.tsx`), bandeaux de la
situation et du citoyen (`SituationBanner.tsx`), section « évacuations non faites » du rapport (`RapportsPage`).

**Réglages de l'admin** : aucun nouveau ; le bandeau citoyen reprend les consignes du type saisies par l'admin.

**Choix de l'application** :
- table `alertes_autorite` distincte de `mises_en_alerte` (alerte automatique des voisins, gardée) ;
- motifs d'alerte et de levée prédéfinis, « autre » exige une précision ;
- modules prévenus : PCO et PCF des modules prévus pour le type en phase d'urgence ; ministre prévenu seulement pour
  une alerte de wilaya (sinon document à transmettre) ;
- alerte d'exercice : rien au public ; un exercice ne bloque jamais une alerte réelle ; pas d'alerte d'exercice
  par-dessus un plan ou une alerte du même type (choix validé le 12/12) ;
- zone d'évacuation exigée au déclenchement pour C1, C2, C4, C5, C6, C9 (422 sans zone), refusée pour les autres ;
- proposition d'évacuation par la Protection civile retirée ; anomalies lues par l'autorité et la Protection civile
  seulement.

## L4 : postes de commandement, PCF à PCF, réquisitions, contrôle des moyens

Modules ajoutés : `postes_commandement`, `demandes_pcf`, `requisitions`. Touchés : `renforts`, `moyens` (`controle.py`).

| Méthode | Route | Qui peut l'appeler |
|---|---|---|
| GET | /api/plans/{plan_id}/postes | autorité du territoire du plan ou d'un niveau supérieur, son représentant, PCF et PCO d'un module mobilisé |
| POST | /api/plans/{plan_id}/postes/tentes | PCO de la Protection civile du territoire du plan ou d'une de ses communes, module 1 mobilisé |
| POST | /api/plans/{plan_id}/postes/rejoindre | PCO d'un module mobilisé et engagé (une seule tente ouverte, sinon 409) |
| PUT | /api/plans/{plan_id}/postes/fixe | autorité du plan (P/APC ou wali) ou son représentant ; jamais un PCF |
| GET | /api/postes-commandement | postes ouverts des plans que le compte peut lire (carte) |
| GET | /api/postes-commandement/accord-position | tout compte |
| PUT | /api/postes-commandement/accord-position | tout compte sauf citoyen et compte sans rôle (403) ; accord révocable |
| POST | /api/postes-commandement/{poste_id}/deplacer | PCO de la Protection civile du territoire de la tente |
| POST | /api/postes-commandement/{poste_id}/fermer | le même PCO |
| POST | /api/postes-commandement/{poste_id}/rejoindre | PCO d'un module mobilisé et engagé |
| POST | /api/postes-commandement/{poste_id}/quitter | le PCO présent, sauf celui de la Protection civile qui tient la tente |
| GET | /api/demandes-pcf/ressources | PCF (directeur) d'un module : ses agents et son inventaire |
| GET | /api/interventions/{intervention_id}/demandes-internes/options | PCO de l'intervention |
| POST | /api/interventions/{intervention_id}/demandes-internes | PCO de l'intervention, module engagé, une demande en attente au plus (409) |
| GET | /api/demandes-internes/a-traiter | PCF du module (vide pour les autres comptes) |
| POST | /api/demandes-internes/{demande_id}/envoyer | PCF du module de l'intervention, commune de l'incident (sinon wilaya) |
| POST | /api/demandes-internes/{demande_id}/refuser | le même PCF, motif prédéfini |
| GET | /api/plans/{plan_id}/messages-pcf | PCF des modules mobilisés, autorité du plan et son représentant |
| POST | /api/plans/{plan_id}/messages-pcf | PCF d'un module mobilisé sur le plan |
| GET | /api/demandes-renfort/a-decider | PCF du module demandé (vide pour les autres comptes) |
| POST | /api/demandes-renfort/{renfort_id}/envoyer | PCF du module demandé : agents choisis par leur nom, moyens facultatifs |
| POST | /api/demandes-renfort/{renfort_id}/refus-pcf | PCF du module demandé, motif prédéfini |
| GET | /api/plans/{plan_id}/requisitions | autorité du plan ou d'un niveau supérieur, son représentant, PCF d'un module mobilisé |
| POST | /api/plans/{plan_id}/requisitions | autorité qui conduit le plan (P/APC ou wali) ou son représentant, plan déclenché |
| POST | /api/requisitions/{requisition_id}/restituer | la même autorité, même après la levée ; une seule fois (409) |
| POST | /api/moyens/{moyen_id}/controle | droit `moyen:gerer` : PCO ou directeur du module du moyen |

**Tables** : `accords_geolocalisation`, `postes_commandement`, `positions_postes`, `presences_tente`,
`demandes_internes`, `moyens_envoyes_pcf`, `messages_pcf`, `requisitions`.
**Colonnes ajoutées** : `demandes_appui.circuit`, `demandes_appui.refus_code`, `moyens.controle_le`,
`moyens.controle_par_id`, `moyens.controle_rappel_le`, `parametres.controle_moyens_mois`.

**Événements de notification** : `TENTE_PCO_INSTALLEE`, `TENTE_PCO_DEPLACEE`, `TENTE_PCO_FERMEE`, `PCO_REJOINT_TENTE`,
`PCO_QUITTE_TENTE`, `POSTE_FIXE_POSITION`, `RENFORT_A_DECIDER`, `RENFORT_A_DIRIGER`, `DEMANDE_INTERNE`,
`DEMANDE_INTERNE_REPONSE`, `RELANCE_DEMANDE_INTERNE`, `MESSAGE_PCF`, `RAPPEL_CONTROLE_MOYENS`.

**Écrans** : postes de commandement et carte (`postesCommandement.tsx`, `postesCarte.ts`), demandes internes et messages
des PCF (`demandesPcf.tsx`), réquisitions (`requisitions.tsx`), envoi par le PCF (`renforts.tsx`), contrôle des moyens
(`MoyensPage`), fiche 09 de la consultation (`ConsultationPlanPage`), section « réquisitions » du rapport
(`RapportsPage`).

**Réglages de l'admin** : `controle_moyens_mois` (1 à 36 mois, 6 par défaut).

**Tâche périodique** : `rappeler_controles_moyens` (toutes les heures).

**Choix de l'application** :
- le PCO est une tente installée par le PCO de la Protection civile, que les PCO engagés rejoignent ; un poste fixe par
  plan, dont l'autorité choisit le lieu ; chaque position est gardée ; position GPS seulement avec l'accord enregistré du compte, sinon point choisi
  sur la carte ; en Algérie et à moins de 40 km du centre de la commune (250 km pour une wilaya) ;
- ce sont les PCF qui parlent aux PCF et qui déploient les agents ; les PCO demandent ; un agent n'a qu'une mission à
  la fois ; envoyer un moyen ne change pas l'inventaire ;
- registre des réquisitions tenu par l'autorité qui conduit le plan ; l'autorité supérieure lit sans écrire ; dates
  bornées (début au plus tôt au déclenchement, au plus tard 7 jours après aujourd'hui ; fin au plus un an après) ;
- contrôle des moyens tous les N mois, rappel au directeur du module ; type de moyen « réserve » (réserve de la wilaya).

## L5 : plan ORSEC et citoyen

Modules ajoutés : `releve`. Touchés : `redaction` (`scans.py`, `historique_catastrophes.py`), `risques`.

| Méthode | Route | Qui peut l'appeler |
|---|---|---|
| POST | /api/plans-orsec/{plan_id}/decision | (modifiée) autorité du territoire ; délibération (numéro, date) et scan exigés pour approuver |
| POST | /api/plans-orsec/{plan_id}/scan-plan | autorité du territoire, avant l'approbation |
| POST | /api/plans-orsec/{plan_id}/scan-visa | le wali, avant le visa d'un plan communal |
| GET | /api/plans-orsec/{plan_id}/scan-{quoi} | lecteurs du plan entier (`quoi` = plan ou visa) |
| GET | /api/plans-orsec/{plan_id}/historique | lecteurs de la fiche 01 |
| POST | /api/plans-orsec/{plan_id}/historique | secrétaire général du territoire |
| POST | /api/plans-orsec/{plan_id}/historique/{evenement_id}/retirer | secrétaire général du territoire, motif prédéfini |
| GET | /api/plans/{plan_id}/releve | lecteurs des points de situation du plan (le suivi d'un plan levé reste lisible) |
| PUT | /api/plans/{plan_id}/releve/{mesure} | PCF ou PCO d'un module chargé de la mesure, en phase de relèvement, module engagé |
| PUT | /api/plans/{plan_id}/releve/{mesure}/module | suite 13, tâche 104 : autorité qui conduit le plan, en phase de relèvement ; charge un module déjà mobilisé d'une mesure que personne ne suit |
| GET | /api/public/risques-commune/{commune_id} | public (sans compte), lecture seule |

**Tables** : `historique_catastrophes`, `suivis_releve`.
**Colonnes ajoutées** : `plans_orsec_redaction.deliberation_numero`, `plans_orsec_redaction.deliberation_date`,
`plans_orsec_redaction.scan_plan`, `plans_orsec_redaction.scan_plan_le`, `plans_orsec_redaction.scan_visa`,
`plans_orsec_redaction.scan_visa_le`, `fiches_plan.missions_releve`.
Réglage d'environnement : `MAX_SCAN_MB` (10 par défaut, dans les `.env.example`).

**Événements de notification** : aucun.
Événements du journal : `PLAN_ORSEC_SCAN_DEPOSE`, `PLAN_ORSEC_SCAN_VISA_DEPOSE`,
`HISTORIQUE_CATASTROPHE_AJOUTE`, `HISTORIQUE_CATASTROPHE_RETIRE`, `RELEVE_MESURE`.

**Écrans** : approbation et visa (`RedactionPage`), missions par phase (`FicheModulePage`), fiches 01, 07 et 10
(`ConsultationPlanPage`), suivi du relèvement (`releve.tsx`, console et `ComptesRendusPage`), « Risques de ma commune »
(`ConsignesPage.tsx`, `CarteRisquesCommune.tsx`). Textes : `application/i18n/l5.ts`.

**Choix de l'application** :
- les quatre mesures viennent des textes (décret 19-59, art. 18 ; loi 24-04, art. 80) ; leur répartition entre
  modules est un choix ; la reprise des activités économiques est suivie par le module 13 (choix validé le 12/12) ;
- une ligne de suivi par plan, mesure et module ; la levée n'est pas bloquée par une mesure non faite ;
- bilan d'un plan levé dans l'historique : derniers points de situation de la Protection civile ; exercices exclus ;
- aucune mission classée en relèvement d'office ; un renvoi du plan efface le scan déposé ;
- page citoyenne publique, sans donnée personnelle, avec les consignes saisies par l'admin.

## L6 : exercices, veille, hébergement

Modules ajoutés : `exercices`, `veille`, `hebergement` (partie soumise à un ordre de changement).

| Méthode | Route | Qui peut l'appeler |
|---|---|---|
| GET | /api/exercices | `exercice:lire` : P/APC, wali (et les communes de sa wilaya), SG ; PCF du module 1 de son territoire |
| POST | /api/exercices | P/APC ou wali (titulaire), cette année ou la suivante |
| GET | /api/exercices/{exercice_id} | comme la liste |
| POST | /api/exercices/{exercice_id}/annuler | autorité du territoire de l'exercice |
| POST | /api/exercices/{exercice_id}/avis | PCF du module 1 du territoire de l'exercice |
| POST | /api/exercices/{exercice_id}/avis/relancer | autorité du territoire, tant que l'avis manque |
| POST | /api/exercices/{exercice_id}/arreter | autorité du territoire, après l'avis |
| POST | /api/exercices/{exercice_id}/lancer | pilote (réglage `pilote_exercice` : SG par défaut, ou l'autorité), exercice arrêté, à partir de la date prévue ; lancé SANS plan (lot 1) |
| POST | /api/exercices/{exercice_id}/signalements | pilote, exercice en cours ; refusé si un plan réel du même type est actif (lot 1) |
| GET | /api/exercices/{exercice_id}/signalements | pilote |
| GET | /api/exercices/{exercice_id}/chronologie | pilote : journal horodaté de l'exercice, sans note (lot 1) |
| POST | /api/exercices/{exercice_id}/terminer | pilote, plus aucun plan de l'exercice actif ; clôt signalements, interventions et demandes en attente (lot 1) |
| POST | /api/exercices/{exercice_id}/interrompre | autorité du territoire de l'exercice (le réel passe d'abord), plus aucun plan de l'exercice actif (relecture des lots 0-1) |
| GET | /api/exercices/attendus | suite 9, tâche 64 : `exercice:lire`, `exercice:avis` ou `referentiel:gerer` ; référentiel des actions attendues (filtres type, module, phase) |
| GET | /api/exercices/attendus/deroule/{type_code} | mêmes droits ; déroulé attendu d'un type de plan (modules du type, actions par phase) |
| GET | /api/exercices/rapports | suite 13, tâche 102 : `rapport:lire` ou `exercice:lire` ; les rapports d'exercice que le compte peut lire (voir la ligne suivante) |
| GET | /api/exercices/{exercice_id}/rapport | autorité du territoire, pilote, SG et PCF du module 1 du territoire ; destinataire (art. 48) : wali et SG de la wilaya pour une commune, ministre pour une wilaya ; 409 avant la fin de l'exercice |
| GET | /api/exercices/{exercice_id}/rapport/pdf | mêmes comptes |
| GET | /api/exercices/communes-sans-exercice | wali et SG de la wilaya : communes sans exercice dans l'année (art. 47) |
| GET | /api/veille/bulletins | `veille:lire` : cellule, autorités, SG, PCO et PCF des territoires concernés |
| GET | /api/veille/choix | cellule de veille |
| POST | /api/veille/bulletins | cellule de veille de la wilaya |
| GET | /api/veille/bulletins/{bulletin_id} | comme la liste |
| POST | /api/veille/bulletins/{bulletin_id}/lever | cellule de veille de la même wilaya |
| GET | /api/hebergement/sites | `hebergement:lire` : autorité, SG, comptes des modules du territoire |
| POST | /api/hebergement/sites | PCF du module 7 du territoire, référence du document de la Protection civile |
| POST | /api/hebergement/sites/{site_id}/retirer | PCF du module 7, motif ; pas un site ouvert dans un plan actif |
| GET | /api/plans/{plan_id}/hebergement | lecteurs du plan |
| POST | /api/plans/{plan_id}/hebergement/{site_id}/ouvrir | PCO ou PCF du module 7 du territoire du site, module 7 mobilisé |
| PUT | /api/plans/{plan_id}/hebergement/{site_id} | les mêmes ; occupation jamais au-delà de la capacité (422) |
| POST | /api/plans/{plan_id}/hebergement/{site_id}/fermer | les mêmes |

**Tables** : `exercices_programmes`, `bulletins_veille`, `sites_hebergement`, `occupations_sites_hebergement`.
**Colonnes ajoutées** : `bulletins_veille.zones_surveillance`, `exercices_programmes.avis_pc`,
`exercices_programmes.avis_precision`, `exercices_programmes.avis_par_id`, `exercices_programmes.avis_le`,
`exercices_programmes.arrete_le`, `exercices_programmes.arrete_par_id`.
Nouveau rôle `veille` et droits `exercice:programmer`, `exercice:lire`, `exercice:avis`, `veille:emettre`,
`veille:lire`, `hebergement:gerer`, `hebergement:lire` (`core/access/permissions.py`).

**Événements de notification** : `EXERCICE_PROGRAMME`, `EXERCICE_RAPPEL`, `EXERCICE_ANNULE`, `BULLETIN_VEILLE`,
`BULLETIN_VEILLE_LEVE`, `EXERCICE_AVIS_DEMANDE`, `EXERCICE_AVIS_DONNE`, `EXERCICE_ARRETE`.

**Écrans** : `/pro/exercices` (`ExercicesPage`), `/pro/veille` (`VeillePage`), `/pro/hebergement`
(`HebergementPage`), lien du rapport d'exercice (`RapportsPage`), occupation des sites dans le point de situation du
module 7.

**Réglages de l'admin** : rôle « Cellule de veille » (rattaché à une wilaya) dans le formulaire des comptes ; aucun
compte n'est prérempli.

**Tâche périodique** : `rappeler_exercices` (toutes les heures).

**Choix de l'application** :
- l'autorité titulaire programme, arrête, lance et annule ; le SG lit ; avis de la Protection civile (PCF du module 1)
  avant l'arrêt ; seul un exercice arrêté se lance ; rappel une fois, 7 jours avant la date ;
- bulletin : 3 niveaux (vigilance, vigilance renforcée, danger), 7 sources, durées de 6 à 72 h, début au plus tard
  72 h après l'émission ; il peut mettre sous surveillance des zones « normales » qu'il cite, et la levée du bulletin
  ne lève pas la surveillance (la Protection civile garde la main) ;
- hébergement : sites recensés par le PCF du module 7 d'après les documents de la Protection civile, rien n'est
  prérempli ; l'occupation est tenue par le PCO ou le PCF du module 7.

## Suite (tâches 1 à 13) : ajouts après L6

Fusionnés dans la branche `integration-suite`. Le détail de chaque tâche est dans `taches/SUITE-<n>_RAPPORT.md`.

| Méthode | Route | Qui |
|---|---|---|
| GET | /api/plans/{plan_id}/decisions-pcf | autorité du plan (ou d'un niveau supérieur), son représentant et PCF des modules mobilisés ou qui l'ont été : tout le registre ; PCO d'un module mobilisé : ce qui concerne son module ou vient de son PCF ; sinon 403 (404 hors du territoire) |
| POST | /api/plans/{plan_id}/decisions-pcf | PCF d'un module mobilisé, plan non levé ; motif prédéfini, précision dictée, modules concernés |
| GET | /api/notifications/flux | tout compte connecté, pour ses propres notifications (flux en temps réel, tâche 7) |
| GET | /api/suivi/etat | tout compte connecté : est-il en service (plan déclenché et engagé) et sur quels plans, son accord GPS (tâche 13) |
| POST | /api/suivi/positions | PCO, PCF ou agent en service (403 sinon, 409 hors service) ; 1 à 120 positions, file hors ligne comprise |
| GET | /api/suivi/agents-proches | PCF : les agents de son module, du plus proche au plus loin du lieu (plans réels seulement) ; sinon 403 |
| GET | /api/plans/{plan_id}/suivi | autorité du plan et son représentant : PCO et PCF ; PCF : agents de son module ; PCO : agents qu'il dirige ; sinon 403 (404 hors du territoire) |
| GET | /api/plans/{plan_id}/suivi/traces.{format_} | autorité du plan : traces en CSV ou GPX, 30 jours après la levée au plus (409 ensuite) |

**Tables** : `decisions_pcf`, `positions_suivi` (tâche 13).

**Événements de notification** : `DECISION_AUTORITE_ENGLOBANTE`, `DECISION_PCF`.

Événements du journal : `DECISION_PCF`, `SUIVI_DEBUT`, `SUIVI_TRACES_TELECHARGEES`, `SUIVI_TRACES_SUPPRIMEES`.

Autres ajouts, sans nouvelle route :
- tâche 3 : le wali (ou son représentant en cours) décide sur le plan communal qu'englobe son plan actif
  (`conduit_plan`, `par_autorite_englobante`, `au_nom_de_plan` dans `plans/destinataires.py`) ; le plan renvoie
  `peut_lever` et `par_autorite_englobante` ;
- tâche 5 : textes des écrans en arabe (`i18n/traductions.ts`) ;
- tâche 9 : réglages `MODELES_INACTIVITE_MINUTES` (15 par défaut, 0 = jamais libérés), `DICTEE_PRECHAUFFAGE` et
  `TRADUCTION_PRECHAUFFAGE` (désactivés par défaut) ; les modèles de dictée et de traduction sont libérés après ce délai
  sans usage (`core/memoire_modeles.py`) ;
- tâche 10 : le tableau de bord des indicateurs renvoie `crise` (plans et exercices en cours) et `lu_le` ; l'écran se
  rafraîchit toutes les 30 s pendant une crise ;
- tâche 13 : colonne `plans.traces_suivi_supprimees_le` ; tâche périodique `supprimer_traces_suivi` (traces supprimées
  30 jours après la levée) ; le rapport de levée garde un résumé par module (`suivi_gps`), jamais les positions.

**Choix de l'application** : tout ce qui précède est un choix de l'application, à faire valider (voir les rapports).

## Suite 2, tâche 14 : décisions de l'utilisateur du 14/12

Branche `suite2-14-decisions` ; le détail est dans `taches/SUITE2-14_RAPPORT.md`. Aucune nouvelle route.

| Méthode | Route | Changement |
|---|---|---|
| POST | /api/plans | un plan réel se déclenche même si un exercice du même type est en cours (index `uq_plan_actif_type` sur `territoire_id, type_code, exercice`) ; l'autorité est invitée à arrêter l'exercice |
| GET | /api/plans/{plan_id}/suivi | le PCO voit aussi les agents de son module venus d'une autre commune en renfort sur une intervention qu'il dirige, tant que dure ce renfort ; `peut_telecharger` suit la route des traces |
| GET | /api/plans/{plan_id}/suivi/traces.{format_} | aussi le wali (ou son représentant) pour un plan communal rattaché à son plan de wilaya (journalisé `par_wali`, P/APC prévenu) ; un niveau supérieur sans rattachement lit la carte sans télécharger (403) |
| GET | /api/suivi/agents-proches | une position de plus de 30 minutes ne donne plus de distance (l'agent reste, en fin de liste) |
| POST | /api/exercices/{exercice_id}/(annuler, avis, avis/relancer, arreter, lancer) | 404 pour un exercice d'un autre territoire |
| GET | /api/plans/{plan_id}/main-courante | nouvelle catégorie `suivi` (début du suivi d'un compte, traces téléchargées ou supprimées) |
| GET | /api/notifications/flux | nouvel événement `suivi` (numéro de la dernière position d'un plan déclenché de ses territoires) |

**Événements de notification** : `EXERCICE_A_ARRETER`, `TRACES_SUIVI_TELECHARGEES` (à la fin de l'énumération).

Événements du journal : `EXERCICE_A_ARRETER`.

Autres changements : marqueur d'exercice sur les notifications et le journal d'un signalement ou d'une intervention
quand le seul plan actif du territoire est un exercice ; un plan d'exercice ne prend jamais de signalement réel ;
l'avis de levée va à tous les modules mobilisés pendant le plan ; les PCO des modules concernés reçoivent les
décisions du PCF ; la période des indicateurs glisse d'elle-même pendant une crise ; libellés de la délégation
(« responsable de module (PCO) »).

## Suite 9, tâche 65 : note de l'exercice

Branche `suite9-65-note` ; le détail est dans `taches/SUITE9-65_RAPPORT.md`. La note est calculée par des règles
(`exercices/notation.py`) à partir des tables, du journal horodaté de l'exercice (lot 1) et du référentiel de la
tâche 64. L'IA ne la change jamais.

| Méthode | Route | Qui |
|---|---|---|
| GET | /api/exercices/{exercice_id}/bilan | exercice terminé (409 sinon) ; autorité du territoire, secrétaire général, pilote : tout ; PCF et PCO d'un module : la note de leur module (403/404) |
| POST | /api/exercices/{exercice_id}/bilan/recalculer | pilote, exercice terminé |
| GET | /api/exercices/{exercice_id}/constats | pilote : actions du référentiel que la machine ne voit pas (contrôle « manuel ») |
| POST | /api/exercices/{exercice_id}/constats | pilote, exercice lancé : constat « fait » ou « pas fait » d'une de ces actions |
| GET | /api/exercices/notes/miennes | PCF et PCO d'un module : la note de leur module dans chaque exercice terminé de leur territoire |

**Tables** : `exercice_notes`, `exercice_constats`.
**Colonnes ajoutées** : `parametres.note_poids_chaine`, `parametres.note_poids_modules`,
`parametres.note_poids_autorite`, `parametres.note_poids_reactivite`, `parametres.note_poids_etapes`,
`parametres.note_poids_comptes_rendus`, `parametres.note_poids_coordination`, `parametres.note_poids_conformite`.

Événements du journal : `EXERCICE_NOTE`, `EXERCICE_CONSTAT`.

Autres changements : le bilan est joint au rapport de levée du plan d'exercice (`contenu.bilan_exercice`, PDF
compris) ; la relecture « après l'exercice » (suite 6) attend que l'exercice soit terminé par son pilote et reçoit les
notes comme faits.
## Suite 9, tâche 66 : préparation des modules et demandes de la Protection civile

Branche `suite9-66-pret-demandes` ; le détail est dans `taches/SUITE9-66_RAPPORT.md`. Module ajouté : `demandes_pc`.

| Méthode | Route | Qui |
|---|---|---|
| GET | /api/plans/{plan_id}/preparation | autorité du plan, Protection civile (PCF et PCO du module 1) : tous les modules mobilisés ; PCF d'un module mobilisé : son module, avec les noms des agents ; sinon 403 (404 hors du territoire) |
| POST | /api/plans/{plan_id}/preparation | PCF d'un module mobilisé, plan non levé ; « prêt » ou « pas prêt » avec motif prédéfini |
| GET | /api/plans/{plan_id}/demandes-pc | autorité et Protection civile : toutes les demandes (liste fermée des actions pour la PC) ; PCF et PCO d'un module mobilisé : les demandes transmises à leur module |
| POST | /api/plans/{plan_id}/demandes-pc | PCO (à valider) ou PCF (transmise) de la Protection civile ; action de la liste fermée du module (référentiel de la tâche 64) |
| POST | /api/demandes-pc/{demande_id}/transmettre | PCF de la Protection civile, demande de son PCO |
| POST | /api/demandes-pc/{demande_id}/refuser | PCF de la Protection civile, motif prédéfini |
| POST | /api/demandes-pc/{demande_id}/engager | PCF du module demandé, agents choisis par leur nom |
| POST | /api/demandes-pc/{demande_id}/compte-rendu | PCF du module demandé : « faite » (agents engagés) ou « impossible » avec motif |
| POST | /api/demandes-pc/{demande_id}/annuler | Protection civile du plan, demande ouverte, motif prédéfini |

**Tables** : `preparations_modules`, `demandes_actions_pc`.

**Événements de notification** : `DEMANDE_ACTION_PC`, `DEMANDE_ACTION_PC_REPONSE`, `MODULE_PAS_PRET` (à la fin de
l'énumération).

Événements du journal : `PREPARATION_DECLAREE`, `DEMANDE_PC_CREEE`, `DEMANDE_PC_TRANSMISE`, `DEMANDE_PC_REFUSEE`,
`DEMANDE_PC_ENGAGEE`, `DEMANDE_PC_FAITE`, `DEMANDE_PC_IMPOSSIBLE`, `DEMANDE_PC_ANNULEE`.
## Suite 9, tâche 67a : outils métier des modules 4, 7, 12, 2 et 8

Branche `suite9-67a-outils` ; le détail est dans `taches/SUITE9-67A_RAPPORT.md`. Module ajouté : `outils_metier`. Chaque
outil est un choix de l'application, à écrire dans un futur OC ; champs vides, aucune donnée pré-remplie.

| Méthode | Route | Qui |
|---|---|---|
| PUT | /api/hebergement/sites/{site_id}/position | PCF du module 7 du territoire du site : place le site sur la carte |
| GET | /api/plans/{plan_id}/outils/droits | lecteurs du plan : onglets des outils montrés à ce compte |
| GET | /api/plans/{plan_id}/communiques | autorité du plan, Protection civile (module 1), PCF et PCO du module 4 |
| POST | /api/plans/{plan_id}/communiques | PCF ou PCO du module 4, module mobilisé, plan déclenché : modèle et champs remplis, SMS demandé ou non |
| POST | /api/communiques/{communique_id}/valider | autorité du plan : envoi aux citoyens des communes du plan (jamais pour un exercice) |
| POST | /api/communiques/{communique_id}/refuser | autorité du plan, motif prédéfini |
| GET | /api/plans/{plan_id}/axes | autorité, Protection civile, PCF et PCO des modules 2 et 8 |
| POST | /api/plans/{plan_id}/axes | PCF ou PCO des modules 2 et 8 : tracé, état (fermé, dévié, dégagé), consigne de la liste |
| POST | /api/axes/{axe_id}/etat | PCF ou PCO du module qui a saisi l'axe |
| GET | /api/plans/{plan_id}/rotations | autorité, Protection civile, modules 12 et 7 |
| POST | /api/plans/{plan_id}/rotations | PCF ou PCO du module 12 : vers un site ouvert du plan, évacuation décidée facultative |
| POST | /api/rotations/{rotation_id}/partir | PCF ou PCO du module 12 (prévue → en route) |
| POST | /api/rotations/{rotation_id}/arriver | PCF ou PCO du module 12 (en route → arrivée) |
| POST | /api/rotations/{rotation_id}/annuler | PCF ou PCO du module 12, motif prédéfini |
| GET | /api/plans/{plan_id}/evacuations-sites | autorité, Protection civile, modules 7 et 12 |
| POST | /api/plans/{plan_id}/hebergement/{site_id}/evacuations | PCF ou PCO du module 7 du site : évacuation décidée orientée vers un site ouvert |
| POST | /api/evacuations-sites/{lien_id}/retirer | PCF ou PCO du module 7 du site |
| GET | /api/situation/outils | citoyen : communiqués envoyés, sites ouverts, axes fermés ou déviés de sa commune (plans réels) |

**Tables** : `communiques`, `etats_axes`, `rotations_transport`, `evacuations_sites`.

**Colonnes ajoutées** : `sites_hebergement.latitude`, `sites_hebergement.longitude`.

**Événements de notification** : `COMMUNIQUE_A_VALIDER`, `COMMUNIQUE_OFFICIEL`, `COMMUNIQUE_DECIDE` (à la fin de
l'énumération) ; un communiqué avec SMS demandé utilise l'événement existant `CONSIGNES`.

Événements du journal : `HEBERGEMENT_SITE_POSITIONNE`, `COMMUNIQUE_REDIGE`, `COMMUNIQUE_VALIDE`, `COMMUNIQUE_REFUSE`,
`AXE_ETAT`, `ROTATION_PREVUE`, `ROTATION_PARTIE`, `ROTATION_ARRIVEE`, `ROTATION_ANNULEE`, `EVACUATION_ORIENTEE_SITE`,
`EVACUATION_ORIENTATION_RETIREE`.

## Suite 9, tâche 67b : outils métier des modules 6, 9, 11, 5, 3 et 13

Branche `suite9-67b-outils` (partie de `suite9-67a-outils`) ; le détail est dans `taches/SUITE9-67B_RAPPORT.md`.
Même module `outils_metier` (fichiers `*_terrain.py`). Chaque outil est un choix de l'application, à écrire dans un
futur OC ; champs vides, aucune donnée pré-remplie ; le module 3 ne saisit que des nombres (loi 25-11).

| Méthode | Route | Qui |
|---|---|---|
| GET | /api/plans/{plan_id}/reseaux | autorité, Protection civile, PCF et PCO des modules 6, 9 et 11 |
| POST | /api/plans/{plan_id}/reseaux | PCF ou PCO du module du réseau (électricité et gaz : 6 ; eau : 9, qualité obligatoire ; télécommunications : 11) |
| POST | /api/reseaux/{reseau_id}/etat | PCF ou PCO du module du réseau |
| GET | /api/plans/{plan_id}/distributions | autorité, Protection civile, PCF et PCO des modules 5 et 9 |
| POST | /api/plans/{plan_id}/distributions | PCF ou PCO du module 5 (eau, vivres, produits non alimentaires) ou 9 (eau) : point placé sur la carte |
| POST | /api/distributions/{point_id}/etat | PCF ou PCO du module qui a ouvert le point : ouvert ou fermé, personnes servies |
| GET | /api/plans/{plan_id}/sante | autorité, Protection civile, PCF et PCO du module 3 (des nombres seulement) |
| POST | /api/plans/{plan_id}/sante/hopitaux | PCF ou PCO du module 3 : établissement, lits, lits libres |
| POST | /api/sante/hopitaux/{hopital_id}/places | PCF ou PCO du module 3 |
| POST | /api/plans/{plan_id}/sante/evacuations | PCF ou PCO du module 3 : lieu de départ et nombre de blessés, sans nom |
| POST | /api/sante/evacuations/{evacuation_id}/arriver | PCF ou PCO du module 3 |
| GET | /api/plans/{plan_id}/degats | autorité, Protection civile, PCF et PCO du module 13 : lignes, totaux, rapports remis |
| POST | /api/plans/{plan_id}/degats | PCF ou PCO du module 13 : lieu, catégorie, gravité, nombre, coût estimé facultatif |
| POST | /api/degats/{degat_id} | PCF ou PCO du module 13 : correction d'une ligne |
| POST | /api/plans/{plan_id}/degats/rapport | PCF ou PCO du module 13 : rapport remis à l'autorité (copie des totaux) |

**Tables** : `etats_reseaux`, `points_distribution`, `places_hopital`, `evacuations_sanitaires`, `recensement_degats`, `rapports_degats`.

**Événements de notification** : `DEGATS_RAPPORT_REMIS` (à la fin de l'énumération, autorité du plan).

La route du citoyen `GET /api/situation/outils` rend en plus les secteurs où l'eau n'est pas potable (consigne) et
les points de distribution ouverts.

Événements du journal : `RESEAU_ETAT`, `DISTRIBUTION_OUVERTE`, `DISTRIBUTION_MAJ`, `DISTRIBUTION_FERMEE`,
`PLACES_HOPITAL`, `EVACUATION_SANITAIRE`, `EVACUATION_SANITAIRE_ARRIVEE`, `DEGATS_RECENSES`, `DEGATS_CORRIGES`,
`DEGATS_RAPPORT_REMIS`.

## Suite 9, tâche 68 : scénario de l'IA relié au vrai exercice

Branche `suite9-68-scenario` ; le détail est dans `taches/SUITE9-68_RAPPORT.md`. Le scénario est généré pour un
exercice programmé (type, territoire et modules du programme) ; le pilote le valide ; « Démarrer » envoie le
signalement de départ d'exercice (route du lot 1) ; le moteur d'injection crée les événements prévus à l'heure.

| Méthode | Route | Qui |
|---|---|---|
| POST | /api/exercices/{exercice_id}/scenario | pilote, exercice arrêté ou lancé, pas encore démarré ; scénario par règles si le service d'IA ne répond pas |
| GET | /api/exercices/{exercice_id}/scenario | pilote : le scénario et l'état de ses événements (les joueurs ne le voient jamais) |
| POST | /api/exercices/{exercice_id}/scenario/valider | pilote, scénario en brouillon ; commune du signalement de départ pour un exercice de wilaya |
| POST | /api/exercices/{exercice_id}/demarrer | pilote, exercice lancé et en cours, scénario validé (409 sinon) |

**Tables** : `exercice_injections`.
**Colonnes ajoutées** : `exercices_programmes.scenario_id`, `exercices_programmes.demarre_le`,
`scenarios_exercice.exercice_id`, `scenarios_exercice.type_code`.

**Événements de notification** : `EXERCICE_INJECTION` (à la fin de l'énumération).

Événements du journal : `EXERCICE_SCENARIO_GENERE`, `EXERCICE_SCENARIO_VALIDE`, `EXERCICE_SCENARIO_REJETE`,
`EXERCICE_DEMARRE`, `EXERCICE_INJECTION`.

**Tâche périodique** : `injecter_evenements_exercice` (à chaque tour des tâches de fond).

Le code du service d'IA de l'équipe n'est pas modifié : ce qui le touche est décrit dans
`taches/PATCH_EQUIPE_SCENARIO.md`.
