# Audit de conformité de l'application CADM / ORSEC

Suite 3, tâche 19. Comparaison du code (branche `suite3-19-conformite`, partie de la base de la suite 3)
avec trois textes : le décret exécutif n° 19-59 du 2 février 2019 (plans ORSEC), la loi n° 24-04 du 26 février 2024
(prévention, intervention et réduction des risques de catastrophes) et la loi n° 18-07 du 10 juin 2018 (protection des
données à caractère personnel). Les textes sont dans `references/textes/` (le PDF fait foi).

## Comment lire ce document

- **Article** : numéro, puis les mots exacts du texte entre « » (extraits ; « … » marque une coupure).
- **Ce qu'il demande** : en une phrase, sans rien ajouter au texte.
- **Ce que fait le code** : fichier, route et test qui le montrent.
- **État** :
  - **conforme** : le code fait ce que le texte demande ;
  - **choix de l'application** : le texte ne dit rien (ou renvoie à un texte que nous n'avons pas) et l'application a
    choisi ; ou l'application s'écarte du texte par une décision déjà validée ;
  - **manque** : le texte demande quelque chose que l'application ne fait pas encore (aucun code écrit dans cette
    tâche : voir « Points à faire valider ») ;
  - **hors périmètre** : décidé hors de l'application (plans nationaux et inter-wilayas, sites sensibles, plan des
    décombres, PPI) ou sans objet pour elle.
- Seuls les articles utiles sont repris : les articles de procédure de l'État (publication, abrogations), les articles
  pénaux et ceux qui ne touchent pas un logiciel ne sont pas listés.

## Le décret exécutif n° 25-63 ne traite pas des plans ORSEC

Le décret exécutif n° 25-63 du 28 janvier 2025 (JO n° 07 du 5 février 2025) « fixant les conditions et les modalités
d'élaboration, de mise en œuvre et de gestion des plans d'intervention en matière de risques de catastrophes » est pris
« en application des dispositions des articles 73 et 76 de la loi n° 24-04 ». Son article 1er définit son objet : « plans particuliers d'intervention et des plans internes d'intervention en matière de risques de catastrophes ». Le mot « ORSEC » n'apparaît dans aucun de ses articles (vérifié dans
`references/textes/decret_25-63.txt` et le PDF). Il concerne donc les PPI et les PII des installations et ouvrages
industriels, hors périmètre de l'application. Il n'est pas audité plus loin.

## Ce que la comparaison a corrigé dans le code

Seuls des commentaires et des textes qui présentaient un choix de l'application comme une règle du texte ont été
corrigés ; aucun comportement n'a changé.

| Fichier | Avant | Après |
|---|---|---|
| `backend/app/modules/redaction/models.py`, `redaction/service.py` | le plan communal « entre en vigueur » au visa du wali (décret 19-59, art. 10) | l'art. 10 dit seulement « Le plan ORSEC communal est visé par le wali » ; l'entrée en vigueur au visa et l'archivage de la version précédente sont un choix de l'application |
| `backend/app/modules/plans/service.py` (`_plusieurs_plans_wilaya`) | « le niveau national passe en alerte quand la même catastrophe touche plusieurs wilayas » (art. 22) | citation exacte : alerte « lorsqu'au moins, un plan ORSEC inter-wilaya ou plusieurs plans ORSEC de wilayas sont déclenchés » ; le comptage par type est un choix de l'application |
| `backend/app/modules/plans/rappels.py` | art. 37 : le PCF rend compte « à l'autorité » ; art. 48 : rapport « qui reprend les comptes rendus des modules » | art. 37 : le directeur du PCF de la commune rend compte au wali ; demander un compte rendu à chaque module et le reprendre au rapport est un choix de l'application |
| `backend/app/modules/moyens/controle.py`, `plans/models.py`, `ConsultationPlanPage.tsx` | art. 46 al. 3 = « contrôle des moyens » | art. 46 al. 3 : « Les ressources recensées doivent être disponibles et opérationnelles à tout moment » ; le contrôle périodique et son délai sont des choix de l'application |
| `backend/app/modules/plans/alerte_autorite.py` | loi 24-04, art. 2 et 21 : « information de la population sur les risques et les consignes » | art. 2 (définition de l'alerte) et 21 (dispositif d'alerte qui informe les citoyens) ; joindre les consignes est un choix de l'application |
| `plans/models.py`, `points_superieurs.py`, `schemas.py`, `points_situation.py`, `hebergement/models.py`, `domain/suiviPlan.ts`, PDF du point supérieur et texte `psup.noNames` (fr et ar) | « aucun nom de personne (loi 18-07) » | « choix de l'application ; loi 18-07, art. 9 » : la loi demande des données « adéquates, pertinentes et non excessives », elle n'interdit pas un nom en particulier |
| `frontend/src/application/i18n/postes.ts` (`pc.accord.text`, fr et ar) | « (traçabilité, loi 18-07) » | « (traçabilité : choix de l'application ; loi 18-07) » |

Les autres citations du code (plus de 300) ont été relues article par article : elles disent ce que dit le texte, ou
marquent déjà le reste comme « choix de l'application ».

## 1. Décret exécutif n° 19-59 du 2 février 2019

| Article | Ce qu'il demande | Ce que fait le code | État |
|---|---|---|---|
| Art. 3 : le plan ORSEC « recense l'ensemble des ressources humaines et matérielles à mettre en œuvre en cas de catastrophe et permet d'organiser et de coordonner les actions à entreprendre » | Recenser les ressources et organiser les actions | Fiches du plan rédigé (personnes, missions, moyens) : `redaction/` (`/api/plans-orsec/...`), inventaire des moyens `moyens/` ; tests `test_sprint3.py`, `test_consultation_plan.py` | conforme |
| Art. 4 : les plans ORSEC « se subdivisent en : — plan ORSEC national ; — plan ORSEC inter-wilaya ; — plan ORSEC de la wilaya ; — plan ORSEC de la commune ; — plan ORSEC du site sensible » | Cinq catégories de plans | Plans de wilaya et de commune seulement ; le niveau national n'existe que comme destinataire (alerte, point supérieur) | conforme pour wilaya et commune ; hors périmètre pour national, inter-wilaya et site sensible |
| Art. 5, 6, 22 à 26 : plans national et inter-wilaya, mis en alerte, déclenchés et levés par le ministre | Rôle du ministre de l'Intérieur | Aucun compte ministre n'est créé ; l'art. 22 sert seulement à la mise en alerte du niveau supérieur (`plans/service.py`, `_plusieurs_plans_wilaya`) | hors périmètre |
| Art. 7 : les plans « sont composés de plusieurs modules d'intervention » et « recensent l'ensemble des moyens mobilisables pour chaque module » | Modules et moyens par module | 13 modules (art. 43), moyens rattachés à un module (`moyens/models.py`) | conforme |
| Art. 8 : plans élaborés par une commission « présidée respectivement par le secrétaire général de la wilaya ou le secrétaire général de la commune. Les services de la protection civile assurent leur secrétariat » | Commission, présidence, secrétariat | `redaction/commission.py`, routes `/api/plans-orsec/{id}/commission/...` ; test `test_commission_pv.py`. Composition (« fixée par arrêté ») : non connue ; secrétariat tenu par le directeur du module 1 : choix de l'application (OC-15) | conforme ; composition : choix de l'application |
| Art. 9 : plans élaborés sur la base de « la connaissance des risques … en fonction de l'historicité et de la cartographie » et de « la synthèse de l'analyse des risques » | Historique, carte et analyse des risques | Historique des catastrophes (`redaction/historique_catastrophes.py`, `/api/plans-orsec/{id}/historique`), zones de risque (`risques/`) ; tests `test_zones_risque.py`, `test_l5_relecture.py` | conforme ; forme de la synthèse : voir tâche 20 (canevas) |
| Art. 10 : plans « approuvés … par le wali après délibération de l'assemblée populaire de wilaya, ou par le président de l'assemblée populaire communale, après délibération » ; « Le plan ORSEC communal est visé par le wali » | Approbation après délibération ; visa du wali | `POST /api/plans-orsec/{id}/decision` (numéro et date de délibération), `POST /api/plans-orsec/{id}/visa` ; test `test_visa_wali.py`. Entrée en vigueur au visa, verrou du plan approuvé : choix de l'application | conforme ; suites du visa : choix de l'application |
| Art. 11, 12, 41, 44 : plan du site sensible, exploitant, PPI | Plans des sites sensibles | Rien (aucun compte exploitant) | hors périmètre |
| Art. 13 : modalités précisées « conformément à un guide fixé par arrêté du ministre chargé de l'intérieur » | Suivre le guide | Le guide lui-même n'est pas dans `references/` ; le document du plan suit le canevas ORSEC 2022 (tâche 20). Décision de la suite 4 (tâche 28) : le canevas ORSEC 2022 tient lieu du guide en attendant l'arrêté | choix de l'application (canevas 2022 en attendant l'arrêté) |
| Art. 14 : une « plate-forme numérique » par commune, wilaya et ministère, qui « comprend l'ensemble des données relatives aux ressources » des plans | Plate-forme des ressources | L'application elle-même : moyens, personnes, fiches par territoire ; l'arrêté d'organisation n'est pas connu | choix de l'application |
| Art. 15 : plans « organisés et planifiés selon les trois (3) phases suivantes » : « — la phase d'urgence ; — la phase d'évaluation et de contrôle ; — la phase de réhabilitation et/ou de reconstruction » | Trois phases | Deux phases, `urgence` et `rehabilitation` (relèvement), choix validé (`taches/SUITE.md`) ; test `test_deux_phases.py` (`test_type_table_has_no_evaluation_stage_any_more`). Voir aussi loi 24-04, art. 69 | choix de l'application (écart validé, voir point 1) |
| Art. 16 : missions de la phase d'urgence : « — le sauvetage et les secours ; — la prise en charge sanitaire ; — la sécurisation du site et la protection des personnes et des biens ; — la prise en charge alimentaire et énergétique ; — la mise en place éventuelle d'un site d'hébergement sécurisé ; — l'installation d'une base logistique ; — la communication de crise » | Missions de la phase d'urgence | Couvertes par les 13 modules ; sites d'hébergement : `hebergement/` (`/api/hebergement/sites`, `/api/plans/{id}/hebergement`), test `test_hebergement_l6.py` | conforme |
| Art. 17 : « évaluer et … contrôler les actions des modules d'intervention tout au long du processus » | Évaluation et contrôle continus | Points de situation des modules (`/api/plans/{id}/points-situation`), tableau de situation, comptes rendus de fin de phase, main courante ; tests `test_points_situation.py`, `test_d38_tableau_situation.py`. Pas de phase à part : la fiche 05 du document du plan écrit que l'évaluation et le contrôle se font pendant tout le plan, dans les deux phases, en citant l'article (`CanevasFeuilles.tsx`, suite 4, tâche 28 ; test `test_suite4_textes.py`) | conforme ; pas de troisième phase : choix de l'application (deux phases validées) |
| Art. 18 : la phase de réhabilitation et/ou de reconstruction « consiste à : — assurer la continuité du fonctionnement des services essentiels ; — assister les sinistrés à un retour à une vie normale ; — faciliter la reprise des activités économiques » | Trois mesures | `releve/referentiel.py` (libellés du texte), `/api/plans/{id}/releve` ; test `test_l5_relecture.py`. Répartition des mesures entre modules : choix de l'application | conforme ; répartition : choix de l'application |
| Art. 19, 20 : comité interministériel « CIGEC » | Niveau ministériel | Rien | hors périmètre |
| Art. 21 : « Une cellule de veille chargée de la prévision et de l'anticipation de toute menace de catastrophe, est instituée … au niveau des wilayas » | Cellule de veille de wilaya | `veille/` (`/api/veille/bulletins`), rôle cellule de veille ; test `test_exercices_veille_l6.py`. Niveaux des bulletins : choix de l'application | conforme ; niveaux : choix de l'application |
| Art. 27 : plan de wilaya « mis en état d'alerte par le wali, en cas : — de menace de catastrophe ; — de déclenchement d'un plan particulier d'intervention » (PPI), de site sensible, « de la commune », « d'une wilaya limitrophe » ; « Le wali concerné en informe immédiatement le ministre » | Mise en alerte par le wali ; information du ministre | `plans/alerte_autorite.py` (`/api/alertes-autorite`), motifs = cas de l'art. 27 ; sans compte ministre, document à transmettre ; tests `test_alerte_evacuation_l3.py`, `test_l3_relecture.py`. La mise en alerte automatique des voisins au déclenchement d'un plan est un choix de l'application (`plans/service.py`, `_cascade`) | conforme ; alerte automatique des voisins : choix de l'application (déjà signalé, L3) |
| Art. 28 : « Le plan ORSEC de la wilaya est déclenché par le wali, en cas : — de survenance d'une catastrophe ; » (et autres cas) | Déclenchement par le wali | `POST /api/plans` réservé à l'autorité du niveau (`Perm.PLAN_DECLENCHER`) ou à son représentant ; test `test_access.py` | conforme |
| Art. 29 et 36 : direction des secours assurée par le wali / le président de l'APC « ou son représentant à partir d'un poste de commandement fixe dénommé (PCF) » ; assistés « par les responsables des modules d'intervention concernés » | Direction au PCF par l'autorité ou son représentant | Délégation datée `delegations/` (`/api/delegations`), poste fixe `postes_commandement/` ; tests `test_delegation_autorite.py`, `test_postes_commandement.py`. Forme de la délégation (durée, motif) : choix de l'application | conforme ; forme : choix de l'application |
| Art. 30 et 37 : le directeur du PCF fait « évaluer la situation sur le terrain », « mobiliser et … mettre en œuvre les ressources », « de rendre compte de la situation au ministre chargé de l'intérieur » (wilaya) ou « de rendre compte régulièrement au wali » (commune) | Comptes rendus vers le niveau supérieur | Points de situation au niveau supérieur `plans/points_superieurs.py` (`/api/plans/{id}/points-superieurs`) ; test `test_points_superieurs.py`. Moments et fréquence : choix de l'application | conforme ; fréquence : choix de l'application |
| Art. 31 et 38 : un PCO « sur le lieu de la catastrophe », dirigé par le directeur de wilaya / le responsable communal de la protection civile, assisté « par les représentants des responsables des modules » ; « le poste de commandement fixe (PCF) peut être déplacé sur le lieu de la catastrophe » | PCO sur le terrain, dirigé par la Protection civile | Tentes du PCO ouvertes par la Protection civile (module 1), que les autres modules rejoignent ; poste fixe déplaçable : `postes_commandement/` (`/api/plans/{id}/postes/...`) ; test `test_postes_commandement.py`. Tente, positions, accord GPS : choix de l'application | conforme ; forme : choix de l'application |
| Art. 32 et 39 : le directeur du PCO est chargé « de coordonner les opérations d'intervention », « de rendre compte régulièrement au directeur du PCF », « de formuler, éventuellement, les demandes de renfort au directeur du PCF » | Comptes rendus et renforts du PCO vers le PCF | Points de situation (`/api/plans/{id}/points-situation`), demandes de renfort validées par le PCF puis circuit de PCF à PCF (`renforts/`, `demandes_pcf/`) ; tests `test_points_situation.py`, `test_circuit_renfort_pcf.py`, `test_circuit_pcf_a_pcf.py`. Un PCO et un PCF par module : choix validé | conforme ; organisation par module : choix de l'application (validé) |
| Art. 33 et 40 : le plan est « levé par le wali » / « par le président de l'assemblée populaire communale » ; le ministre / « Le wali territorialement compétent en est informé » | Levée par l'autorité ; information du niveau supérieur | `POST /api/plans/{id}/lever` (autorité ou représentant, motif) ; le niveau supérieur mis en alerte par le plan reçoit la levée (`Evenement.ALERTE_LEVEE`) ; rapport de levée adressé au wali / au ministre ; test `test_deux_phases.py` | conforme |
| Art. 34 et 35 : plan communal mis en alerte / déclenché par le président de l'APC dans les cas listés ; « Le président de l'assemblée populaire communale en informe, immédiatement, le wali » | Alerte et déclenchement par le P/APC ; information du wali | Même code que les art. 27 et 28 ; le wali est prévenu au déclenchement (`plans/service.py`, message « le président de l'APC vous en informe (décret 19-59, art. 35) ») ; tests `test_l3_relecture.py`, `test_wali_plans_rattaches.py` | conforme |
| Art. 42 : « les autorités habilitées peuvent procéder aux réquisitions des personnes et des moyens nécessaires, conformément à la législation » | Réquisitions | Registre des réquisitions `requisitions/` (`/api/plans/{id}/requisitions`), repris au rapport de levée ; test `test_requisitions_moyens.py`. Forme de l'acte : hors application | conforme (registre) |
| Art. 43 : les 13 modules de la wilaya et de la commune ; « Les responsables des modules … sont désignés par le wali ou le président de l'assemblée populaire communale » | 13 modules ; désignation par l'autorité | 13 modules (`seed.py`, fiche 06), désignations `designations/` (`/api/designations`) ; test `test_designations.py` | conforme |
| Art. 45 : « Sont annexés au plan ORSEC les différents plans d'intervention nécessaires à sa mise en œuvre » | Annexes | Référentiel inondation (`inondation/`) ; annexes du document : tâche 20 | conforme en partie (voir tâche 20) |
| Art. 46 al. 1 et 2 : plan communal « révisé et actualisé, au moins, tous les deux (2) ans » ; wilaya « au moins, tous les cinq (5) ans » | Délais de révision | `redaction/revision.py` (rappels au secrétaire général, échéance légale) ; test `test_revision.py` | conforme |
| Art. 46 al. 3 : « Les ressources recensées doivent être disponibles et opérationnelles à tout moment » | Ressources disponibles à tout moment | Date du dernier contrôle de chaque moyen, rappel, signalement à la fiche 09 (`moyens/controle.py`, `POST /api/moyens/{id}/controle`) ; test `test_requisitions_moyens.py`. Contrôle et délai : choix de l'application | conforme sur le but ; moyen choisi : choix de l'application |
| Art. 47 : « Chaque plan ORSEC doit être testé par des simulations sur terrain selon un programme établi, annuellement, par le wali, le président de l'assemblée populaire communale … en concertation avec les services de la protection civile » | Programme annuel d'exercices | `exercices/` (`/api/exercices`), avis de la Protection civile ; test `test_exercices_veille_l6.py` | conforme |
| Art. 48 : « Après chaque levée d'un plan ORSEC et à l'issue de chaque simulation, un rapport détaillé est établi » par le wali (adressé au ministre) ou le P/APC (adressé au wali) | Rapport après levée et après exercice | `rapports/` (`/api/rapports`, PDF avec destinataire) ; test `test_deux_phases.py`, `test_exercices_veille_l6.py`. Contenu du rapport : choix de l'application | conforme |
| Art. 49 : décret non applicable « aux organismes relevant de la défense nationale » | Exclusion | Aucun compte de la défense nationale | hors périmètre |

## 2. Loi n° 24-04 du 26 février 2024

| Article | Ce qu'il demande | Ce que fait le code | État |
|---|---|---|---|
| Art. 2 : « Alerte : ensemble des capacités nécessaires pour produire et diffuser, en temps opportun et utile, des bulletins d'alerte … » ; « Catastrophe : … nécessitant le déclenchement des plans ORSEC » | Définitions | Bulletins de veille (`veille/`), alertes de l'autorité (`alerte_autorite.py`) | conforme |
| Art. 3 : liste des risques de catastrophes (sismiques, inondations, climatiques, incendies de forêt, industriels, …) | Risques couverts | 10 catégories C1 à C10 tirées du canevas 2022 (`seed.py`) ; certains risques de l'art. 3 (spatiaux, cybernétiques, acridiens, biotechnologiques, …) n'ont pas de catégorie | choix de l'application (catégories du canevas) |
| Art. 10 : « L'Etat assure aux citoyens un accès égal et permanent à toute information relative aux risques de catastrophes », dont « la connaissance des risques … de leur lieu de résidence » et « des dispositifs de prévention, d'intervention et de relèvement » | Information des citoyens | Espace citoyen : zones de risque de la commune, consignes, alertes, abris (`risques/commune.py`, pages `citizen/`) ; tests `test_plan_citoyen_l5.py`, `test_zones_risque.py` | conforme pour la commune de résidence |
| Art. 11, 12, 13, 14 : sensibilisation, stratégie nationale de communication, enseignement, recherche | Obligations de l'État | Rien | hors périmètre |
| Art. 20 à 64 : plans généraux de prévention par risque | Prévention | Zones de risque et zones interdites seulement (`risques/`, `zones-risque/interdictions`) | hors périmètre (prévention), sauf zones : choix de l'application |
| Art. 21 : chaque plan général de prévention détermine notamment « le dispositif national d'alerte permettant l'information des citoyens quant à la probabilité et/ou à l'imminence », structuré « en trois (3) niveaux : • national ; • local (zone, ville, village) ; et » un troisième | Alerte des citoyens, niveaux géographiques | Les citoyens de la commune (ou des communes de la wilaya) sont prévenus d'une alerte de l'autorité (`alerte_autorite.py`, `_informer_citoyens`) ; les bulletins de veille ont des niveaux de gravité, pas les trois niveaux géographiques (le texte `bv.niveauHint` le dit) | conforme pour l'information ; niveaux : choix de l'application |
| Art. 66 : « — plan ORSEC national ; — plans ORSEC inter-wilayas ; — plans ORSEC de wilaya ; — plans ORSEC communaux ; — plans ORSEC des sites sensibles » ; ils « peuvent se combiner » | Catégories, combinaison | Wilaya et commune ; un plan communal se rattache au plan de wilaya en cours (`plans/service.py`) ; test `test_wali_plans_rattaches.py` | conforme (wilaya, commune) ; hors périmètre pour le reste |
| Art. 67 : « Chaque plan ORSEC est composé de plusieurs paramètres … Lors de la survenance d'une catastrophe, les paramètres requis sont activés selon la nature du sinistre » | Activer les modules selon la catastrophe | Modules engagés ou en attente selon le type (`POST /api/plans/{id}/modules/{numero}/engager`, `/attente`) ; test `test_engagement_modules.py` | conforme |
| Art. 68 : opérations de secours prises en charge « par ordre de priorité » : sauvetage, hébergement provisoire, gestion des aides, sécurité, santé, eau potable, énergie | Priorités | Les segments existent comme modules. L'ordre de l'article est affiché (fr et ar) dans l'aide de la console du plan et dans le tableau de situation (`PrioritesSecours.tsx`, suite 4, tâche 28 ; test `test_suite4_textes.py`) ; il ne bloque aucune action | conforme (affiché) ; ne rien bloquer : choix de l'application |
| Art. 69 : « Les plans ORSEC sont organisés et planifiés sur les deux phases suivantes : — la phase d'urgence ; — la phase d'évaluation et de contrôle » | Deux phases : urgence, évaluation et contrôle | Deux phases : urgence et relèvement (`rehabilitation`), choix validé ; l'évaluation et le contrôle sont faits tout au long du plan (voir décret, art. 17) | choix de l'application (écart validé, voir point 1) |
| Art. 70 : « l'Etat procède à la réquisition des personnes et des moyens nécessaires, publics et privés » | Réquisitions | Registre des réquisitions (voir décret, art. 42) | conforme (registre) |
| Art. 72 : modalités des plans ORSEC « fixées par voie réglementaire » | Renvoi | Le décret 19-59 (pris sous la loi 04-20, abrogée par l'art. 91) est le texte suivi | choix de l'application (texte suivi : décret 19-59, voir point 1) |
| Art. 73 à 76 : plans particuliers d'intervention (et décret 25-63) | PPI, PII | Rien | hors périmètre |
| Art. 77 à 79 : réserves stratégiques constituées « aux niveaux : — national ; — inter-wilayas ; — wilaya », comprenant « notamment » tentes, vivres, eau, énergie, médicaments, habillement | Réserves | Moyen de type `reserve` saisi par les comptes de la wilaya, nom et quantité libres (`moyens/`) ; test `test_requisitions_moyens.py` | conforme (niveau wilaya) ; national, inter-wilayas : hors périmètre |
| Art. 80 : mesures de la phase de relèvement : services essentiels, retour à une vie normale, reprise des activités économiques, « soutien psychologique et des services de santé » | Quatre mesures | `releve/referentiel.py` : les quatre mesures, libellés du texte ; test `test_l5_relecture.py` | conforme |
| Art. 81 : principe de « mieux reconstruire et réhabiliter » | Recommandation | Rien | hors périmètre |
| Art. 82 : comité intersectoriel d'évaluation des dégâts au ministère | Niveau ministériel | Rien | hors périmètre |
| Art. 83 : « un plan spécifique dédié à la gestion des décombres » | Plan des décombres | Rien | hors périmètre (décidé) |
| Art. 84 : aides de l'État aux victimes | Aides | Rien | hors périmètre |
| Art. 89 : les plans doivent « préciser pour chaque intervenant, les missions et les responsabilités qui lui sont conférées » | Missions par intervenant | Missions saisies dans chaque fiche de module, contrôle de cohérence (`redaction/controles.py`) ; test `test_l5_relecture.py` | conforme |
| Art. 91 : abroge « notamment la loi n° 04-20 » | Abrogation | Le décret 19-59 cite la loi 04-20 dans ses visas | hors périmètre (abrogation) ; conséquence : voir point 1 |

## 3. Loi n° 18-07 du 10 juin 2018 (données personnelles)

Données personnelles traitées par l'application (relevé du code) : comptes (nom, adresse électronique, téléphones,
commune, rôle), signalements des citoyens (description, position GPS, adresse, photo, nombre de personnes), positions
GPS des agents pendant un plan (suivi en direct, avec accord), positions des postes de commandement (avec accord),
personnes inscrites dans les fiches du plan (nom, prénom, fonction, deux numéros), journal des actions.

| Article | Ce qu'il demande | Ce que fait le code | État |
|---|---|---|---|
| Art. 2 : le traitement « doit se faire dans le cadre du respect de la dignité humaine, de la vie privée, des libertés publiques » | Principe général | Voir les lignes suivantes | — |
| Art. 3 : « Données sensibles » : données « qui sont relatives à sa santé » (entre autres) ; « Données dans le domaine de la santé » : « toute information concernant l'état physique et/ou mental de la personne concernée » | Définitions | Un signalement peut décrire des blessés (texte libre et nombre de personnes) ; aucune donnée de santé nommée n'est demandée | conforme (définitions) ; voir art. 18 |
| Art. 7 : traitement « qu'avec le consentement exprès de la personne concernée » ; consentement non exigé si le traitement est nécessaire « à la sauvegarde de la vie de la personne concernée » ou « à l'exécution d'une mission d'intérêt public ou relevant de l'exercice de l'autorité publique » ; « La personne concernée peut, à tout moment, se rétracter » | Consentement ou base légale | Position GPS : accord explicite, révocable, gardé (table `accords_geolocalisation`, `postes_commandement/models.py`, `suivi_gps/`) ; tests `test_suivi_gps.py`, `test_postes_commandement.py`. Compte citoyen et signalement : aucune case de consentement à l'inscription (`/api/auth/register`) ; la base serait la mission d'intérêt public, à confirmer | conforme pour la position ; inscription : manque (point 4) |
| Art. 8 : données d'un enfant seulement « après l'obtention du consentement de son représentant légal » | Mineurs | Aucune question d'âge à l'inscription | manque (point 5) |
| Art. 9 a et b : données « traitées de manière licite et loyale » ; « collectées pour des finalités déterminées, explicites et légitimes » | Finalité | Finalités non écrites dans l'application ; le texte « Confidentialité » de l'accueil en donne une (traitement des signalements) | manque en partie (point 6) |
| Art. 9 c : données « adéquates, pertinentes et non excessives » | Minimisation | Points de situation et points supérieurs en chiffres, sans nom ; position citoyen pour les zones interdites jamais envoyée au serveur (`domain/interdiction.ts`) ; hébergement sans nom de personne hébergée | conforme |
| Art. 9 d : données « exactes, complètes et, si nécessaire, mises à jour » | Exactitude | Le citoyen met à jour sa commune et ses téléphones (`PATCH /api/auth/me/commune`, `/me/telephones`) ; nom et adresse électronique modifiables par l'administrateur seulement (`PATCH /api/utilisateurs/{id}`) | conforme en partie (voir art. 35) |
| Art. 9 e : données conservées « pendant une durée n'excédant pas celle nécessaire » | Durée de conservation | Traces GPS du suivi supprimées 30 jours après la levée (`suivi_gps/service.py`, `tasks.py`) ; test `test_suivi_gps.py`. Aucune durée pour les comptes, les signalements, leurs photos, le journal | conforme pour le GPS ; manque pour le reste (point 7) |
| Art. 11 : aucune décision produisant des effets juridiques « sur le seul fondement d'un traitement automatisé » | Pas de décision automatique | Propositions de l'IA consultatives, jamais appliquées (`signalements/router.py`, `actions-ia`) ; une personne confirme chaque signalement | conforme |
| Art. 12 à 14 : tout traitement « est soumise à une déclaration préalable à l'autorité nationale ou à son autorisation » ; la déclaration indique notamment la finalité, les destinataires et « la durée de conservation des données » | Déclaration à l'autorité nationale | Démarche du responsable du traitement, hors code ; les éléments à déclarer (finalités, durées) ne sont pas encore écrits | manque, hors code (point 8) |
| Art. 18 : « Est interdit le traitement des données sensibles », sauf notamment « pour des motifs d'intérêt public » ou s'il est « nécessaire à la défense d'intérêts vitaux de la personne » | Données de santé | Les blessés d'un signalement relèvent de la défense d'intérêts vitaux ; aucun champ de santé n'est demandé | choix de l'application (base retenue : intérêts vitaux), à faire valider (point 9) |
| Art. 32 : la personne doit être « préalablement, informée de manière expresse et non équivoque » de l'identité du responsable, des finalités, des destinataires, de ses droits | Information préalable | Texte « Confidentialité » de l'accueil (`landing/landingCopy.js`, fr et ar) : finalité et droits, sans responsable du traitement ; sa dernière phrase (« Version de démonstration : … ne sont transmises à aucun serveur ») ne correspond plus à l'application ; rien sur la page d'inscription | manque (point 6) |
| Art. 34 : droit d'obtenir « la confirmation que les données … sont ou ne sont pas traitées » et « la communication, sous une forme intelligible, de ses données » | Droit d'accès | Le citoyen voit ses signalements (`GET /api/signalements/mes`) et son compte (`GET /api/auth/me`) ; pas de communication de l'ensemble de ses données ; le texte « Confidentialité » promet une demande « depuis votre espace citoyen » qui n'existe pas | manque (point 10) |
| Art. 35 : droit d'obtenir, « à titre gratuit », « l'actualisation, la rectification, l'effacement ou le verrouillage » des données, « dans un délai de dix (10) jours » | Rectification, effacement | Rectification en partie (commune, téléphones) ; pas d'effacement ni de demande suivie | manque (point 10) |
| Art. 36 : droit de « s'opposer, pour des motifs légitimes », sauf « lorsque le traitement répond à une obligation légale » | Opposition | Retrait de l'accord GPS ; pas d'autre opposition | conforme pour le GPS ; à faire valider pour le reste |
| Art. 37 : prospection directe interdite sans consentement | Prospection | Aucune prospection | conforme |
| Art. 38 : « mesures techniques et organisationnelles appropriées pour protéger les données … contre … l'accès non autorisés » ; inventaire des violations (fournisseur de services) | Sécurité | Mots de passe hachés (bcrypt, `core/security.py`), droits contrôlés côté serveur (rôle et territoire), journal des actions ; audit détaillé : `docs-projet/AUDIT_SECURITE.md` (tâche 21). Inventaire des violations : rien | conforme en partie (voir tâche 21) ; inventaire : manque (point 11) |
| Art. 39 : sous-traitant choisi avec « des garanties suffisantes », contrat écrit | Hébergeur | Hors code (choix de l'hébergement) | manque, hors code (point 8) |
| Art. 40, 41 : secret professionnel ; traitement seulement « sur instruction du responsable du traitement » | Personnes habilitées | Accès limité par rôle et territoire ; la première lecture d'un signalement par chaque destinataire est datée (`signalements/service.py`, `marquer_lu`) | conforme |
| Art. 43 : en cas de violation, le fournisseur « avertit, sans délai, l'autorité nationale et la personne concernée » | Notification des violations | Rien | manque, surtout organisationnel (point 11) |
| Art. 44, 45 : transfert vers l'étranger seulement « sur autorisation de l'autorité nationale » | Pas de transfert hors du pays | Fond de carte local (`frontend/public/cartes/bejaia.pmtiles`), traduction et dictée sur le serveur (`traduction/service.py`, `dictee/service.py`), IA sur un service interne (`ai-service`, `AI_SERVICE_URL`) : aucune donnée envoyée à un service étranger par le code | conforme (dépend aussi de l'hébergement) |

## Points à faire valider

1. **[Fait, suite 4, tâche 28]** **Phases du plan.** Le décret 19-59 (art. 15) prévoit trois phases (urgence ; évaluation et contrôle ; réhabilitation
   et/ou reconstruction). La loi 24-04 (art. 69) prévoit deux phases : « la phase d'urgence ; la phase d'évaluation et de
   contrôle », et parle ailleurs de la « phase de relèvement » (art. 80). L'application a deux phases, urgence et
   relèvement (choix validé, non modifié). Le décret 19-59 a été pris sous la loi 04-20, que la loi 24-04 abroge
   (art. 91) ; aucun nouveau décret d'application n'est dans `references/`. Proposition : garder les deux phases et
   écrire dans le document du plan que l'évaluation et le contrôle se font tout au long du plan (décret, art. 17), à
   confirmer.
2. **[Fait, suite 4, tâche 28]** **Guide de l'art. 13.** Le guide fixé par arrêté n'est pas dans `references/`. Proposition : confirmer que le
   canevas ORSEC 2022 en tient lieu.
3. **[Fait, suite 4, tâche 28]** **Ordre de priorité de l'art. 68 (loi 24-04).** Rien n'applique d'ordre de priorité entre modules. Proposition :
   afficher l'ordre de l'art. 68 dans l'aide du PCF, sans bloquer.
4. **Base du traitement à l'inscription (loi 18-07, art. 7).** Aucun consentement n'est recueilli à la création d'un
   compte citoyen ni au signalement. Proposition : retenir la mission d'intérêt public (art. 7) comme base, l'écrire
   dans la notice, et ajouter à l'inscription une case « J'ai lu la notice » (fr et ar).
5. **Mineurs (loi 18-07, art. 8).** Proposition : demander à l'inscription la confirmation d'avoir 18 ans, ou décider
   qu'un mineur passe par un représentant légal.
6. **Notice d'information (loi 18-07, art. 9 et 32).** La notice « Confidentialité » de l'accueil ne nomme pas le
   responsable du traitement, ne donne pas les durées de conservation et finit par une phrase de démonstration qui
   n'est plus vraie (« ne sont transmises à aucun serveur »). Proposition : réécrire la notice (fr et ar) avec le
   responsable, les finalités, les destinataires, les durées et la façon d'exercer ses droits, la montrer aussi à
   l'inscription. Je n'ai pas modifié ce texte : son contenu (responsable, durées) doit venir de vous.
7. **Durées de conservation (loi 18-07, art. 9 e).** Seules les traces GPS ont une durée (30 jours après la levée).
   Proposition : fixer une durée pour les signalements et leurs photos, les comptes inactifs et le journal, puis les
   supprimer ou les anonymiser par une tâche périodique comme pour le GPS.
8. **Déclaration à l'autorité nationale et hébergeur (loi 18-07, art. 12 à 14 et 39).** Démarches hors code, à faire
   par le responsable du traitement avant la mise en service ; le contrat avec l'hébergeur doit couvrir l'art. 38.
9. **Données de santé dans les signalements (loi 18-07, art. 18).** Le texte libre d'un signalement peut mentionner
   des blessés. Proposition : considérer ce traitement comme nécessaire à la défense d'intérêts vitaux (art. 18 a) et
   l'écrire dans la notice ; ne pas ajouter de champ de santé.
10. **Droits d'accès, de rectification et d'effacement (loi 18-07, art. 34 et 35).** Pas de page « Mes données » ni de
    demande suivie (délai de 10 jours). Proposition : une page citoyen qui montre toutes ses données (compte,
    signalements, accords), un export, une demande de rectification ou d'effacement suivie par l'administrateur avec
    le délai, chaque action journalisée.
11. **Violations de données (loi 18-07, art. 38 et 43).** Proposition : un registre des violations tenu par
    l'administrateur de wilaya et une procédure écrite pour prévenir l'autorité nationale et les personnes.
12. **Adresse électronique dans le journal.** Plusieurs lignes du journal (par exemple `COMPTE_BANNI`,
    `COMPTE_REACTIVE`) gardent l'adresse électronique du compte en plus de son identifiant, sans durée de conservation.
    Proposition : garder seulement l'identifiant, ou fixer une durée (point 7).
