# Plan de test du sprint 8 (brouillon)

Brouillon tiré du dépôt `pyxis-dev`, branche `suite2-17-documents`. Seuls des faits vérifiables dans le dépôt sont
écrits ici (code, tests, CI, rapports `taches/*.md`). Ce qui ne se vérifie pas dans le dépôt est marqué
« à compléter par l'équipe ».

## 1. Objet

Ce plan dit comment tester le travail du sprint 8 :

- les lots L1 à L6 ;
- les tâches de la suite 1 à 13 (`taches/SUITE.md`, rapports `taches/SUITE-<n>_RAPPORT.md`) ;
- les tâches de la suite 2, 14 et 15 (`taches/SUITE2-14_RAPPORT.md`, `taches/SUITE2-15_RAPPORT.md`).

## 2. Périmètre

| Lot ou tâche | Ticket | Sujet | Rapport |
|---|---|---|---|
| L1 | EQ02-450 | Renforts validés par le PCF, modules en attente ou engagés, gravité, plusieurs plans | `docs-technique/LOTS_L1_L6.md` (pas de rapport `taches/`) |
| L2 | EQ02-451 | Représentant du wali ou du P/APC, visa, suppléant n° 1 | `docs-technique/LOTS_L1_L6.md` |
| L3 | EQ02-452 | Mise en alerte par l'autorité, évacuation au déclenchement, anomalies | `taches/L3_RAPPORT.md` |
| L4 | EQ02-453 | Postes de commandement, PCF à PCF, réquisitions, contrôle des moyens | `docs-technique/LOTS_L1_L6.md` |
| L5 | EQ02-454 | Plan ORSEC et citoyen | `taches/L5_RAPPORT.md` |
| L6 | EQ02-455 | Exercices, veille, hébergement | `taches/L6_RAPPORT.md` |
| Suite 1 à 13 | à compléter par l'équipe | Scénario complet, relecture, wali, CI, traductions, documentation, temps réel, décisions des PCF, mémoire des modèles, KPI, lint, intégration, suivi GPS | `taches/SUITE-<n>_RAPPORT.md` |
| Suite 2, tâches 14 et 15 | à compléter par l'équipe | Décisions du 14/12, tout le reste en arabe | `taches/SUITE2-14_RAPPORT.md`, `taches/SUITE2-15_RAPPORT.md` |

Les numéros de tickets L1 à L6 suivent la liste EQ02-450 à EQ02-455. Le dépôt confirme EQ02-452 (L3), EQ02-454 (L5) et
EQ02-455 (L6). Attention : plusieurs fichiers de tests du lot L4 écrivent « L4 (EQ02-454) » ; le bon numéro est à
vérifier dans Jira (à compléter par l'équipe).

Hors périmètre : l'assistant IA (`assistant_ia`, `rag`, `AssistantPage`), qui relève du pôle IA.

## 3. Environnements

| Environnement | Ce qui y tourne | Limites |
|---|---|---|
| CI GitHub (`.github/workflows/ci.yml`) | Serveur : Python 3.12, installation de `requirements.txt` et des bibliothèques de dictée et de traduction, import de l'application, `compileall`, `pytest` avec rapport JUnit. Écrans : Node 20, `npm ci`, lint (oxlint), build. Base SQLite en mémoire pour les tests (`backend/tests/conftest.py`). | Pas de modèles de dictée ni de traduction : les tests qui en ont besoin sont sautés. Aucun test à l'écran. |
| Machine locale de l'équipe | Application complète (Docker Compose, `docker-compose.yml`), modèles de dictée et de traduction téléchargés par les scripts de `backend/scripts/`. | Seul endroit où la dictée et la traduction se testent avec les vrais modèles. Configuration exacte à compléter par l'équipe. |

## 4. Stratégie

1. **Tests automatiques**, lancés à chaque envoi sur une branche surveillée par la CI :
   - `pytest` (serveur) : droits (rôle et territoire, codes 403, 404, 409), règles métier, notifications, journal,
     et contrôles de fichiers du front (textes fr et ar, lint) ;
   - `tsc -b` (types du front, lancé par `npm run build`) ;
   - lint du front (`npm run lint`) ;
   - build du front (`npm run build`).
2. **Tests manuels à l'écran**, sur la machine locale, avec les comptes de démonstration : ce que les tests
   automatiques ne voient pas (affichage, français et arabe, carte, dictée réelle, temps réel).

## 5. Comptes de démonstration

Le jeu de démonstration crée un compte par rôle (`backend/app/seed.py`, liste dans
`frontend/src/presentation/pages/auth/DemoAccounts.tsx`). Il n'est créé que si `SEED_DEMO_DATA=true` et
`DEMO_PASSWORD` sont renseignés. L'écran lit `VITE_DEMO_PASSWORD` et `VITE_ADMIN_PASSWORD`. Aucun mot de passe
n'est écrit ici.

| Rôle | Compte (El Kseur, wilaya de Béjaïa) |
|---|---|
| Citoyen | `citoyen.elkseur@cadm.dz` |
| PCO (responsable de module) | `resp.m1.elkseur@cadm.dz` (module 1), `resp.m2.elkseur@cadm.dz` (module 2) |
| Agent | `agent.m1.elkseur@cadm.dz`, `agent2.m1.elkseur@cadm.dz` |
| PCF (directeur de module) | `pcf.elkseur@cadm.dz` (module 1), `pcf.m2.elkseur@cadm.dz` (module 2) |
| P/APC | `apc.elkseur@cadm.dz` |
| SG | `sg.elkseur@cadm.dz` (commune), `sg.wilaya@cadm.dz` (wilaya) |
| Wali | `wali@cadm.dz` |
| Administrateur | `admin@cadm.dz` |

## 6. Critères d'entrée

- Le code à tester est sur une branche poussée (jamais sur `main`).
- Chaque correction ou ajout a son test (`CONSIGNES.md`).
- La base de test démarre vide et se remplit par le jeu de démonstration (fixtures `demo`, `client`, `db`).
- Pour les tests manuels : application lancée en local avec le jeu de démonstration.

## 7. Critères de sortie

- CI verte sur la branche : tous les tests du serveur réussis (seuls les tests qui demandent un modèle absent sont
  sautés, avec leur raison), lint sans erreur (seuls restent les 2 avertissements d'`AssistantPage`), build réussi.
- Aucun test échoué dans le rapport de tests publié par la CI (artefact `rapport-tests`).
- Tests manuels du chapitre 8 passés (à compléter par l'équipe : qui les passe et quand).
- Points à faire valider des rapports relus par l'équipe (à compléter par l'équipe).

## 8. Cas de test

Type « Auto » : le test indiqué tourne dans la CI. Type « Manuel » : à passer à l'écran. Les fichiers de tests sont
dans `backend/tests/`.

### 8.1 L1 (EQ02-450) : renforts, engagement des modules, gravité

| N° | Objectif | Préconditions | Étapes | Résultat attendu | Type | Lien |
|---|---|---|---|---|---|---|
| L1-01 | La demande de renfort du PCO attend son PCF | PCO et PCF du module 1, plan déclenché | Le PCO demande un renfort ; le PCF valide | La demande attend la validation, puis part au module demandé | Auto : `test_circuit_renfort_pcf.py::test_la_demande_du_pco_attend_la_validation_de_son_pcf`, `::test_validation_transmet_au_module_et_previent_son_pcf` | L1 |
| L1-02 | Refus motivé du PCF | Idem | Le PCF refuse avec un motif prédéfini | Refus enregistré, le PCO prévenu | Auto : `test_circuit_renfort_pcf.py::test_refus_motive_du_pcf` | L1 |
| L1-03 | Seul le bon PCF valide | PCF d'un autre module ou territoire | Valider la demande | 403 ou 404 | Auto : `test_circuit_renfort_pcf.py::test_seul_le_pcf_du_module_demandeur_et_du_territoire_valide` | L1 |
| L1-04 | Modules « en attente » puis « engagés » | P/APC déclenche un plan | Déclencher ; le PCF engage son module | Protection civile engagée d'office, les autres modules en attente ; le PCF engage son module avec un motif prédéfini | Auto : `test_engagement_modules.py` (11 tests) | L1 |
| L1-05 | Délais selon la gravité | Plan déclenché | Passer en gravité critique | Rythme des points plus rapide ; motif obligatoire | Auto : `test_gravite_plusieurs_plans.py::test_plan_critique_rythme_plus_rapide`, `::test_l_autorite_change_la_gravite_avec_un_motif` | L1 |
| L1-06 | Plusieurs plans, un par type | P/APC | Déclencher deux types différents puis un doublon | Deux plans séparés ; doublon refusé (409) ; données non mélangées | Auto : `test_gravite_plusieurs_plans.py::test_deux_plans_de_types_differents_et_doublon_refuse`, `::test_les_donnees_des_deux_plans_ne_se_melangent_pas` | L1 |
| L1-07 | Écran du circuit de renfort | PCO puis PCF connectés | Demander, valider, refuser à l'écran, en fr puis en ar | Boutons, motifs et notifications lisibles dans les deux langues | Manuel | L1 |

### 8.2 L2 (EQ02-451) : représentant, visa, suppléant

| N° | Objectif | Préconditions | Étapes | Résultat attendu | Type | Lien |
|---|---|---|---|---|---|---|
| L2-01 | Seule l'autorité délègue, à un compte de son territoire | P/APC, SG | Créer une délégation | Créée ; refusée pour un autre compte ou territoire | Auto : `test_delegation_autorite.py::test_seule_l_autorite_cree_et_le_delegue_est_un_compte_pro_de_son_territoire` | L2 |
| L2-02 | Le représentant conduit la crise, l'autorité est prévenue | Délégation en cours | Le SG agit sur le plan | Actes permis sur son territoire ; P/APC informé | Auto : `test_delegation_autorite.py::test_le_representant_conduit_la_crise_de_son_territoire_seulement`, `::test_l_autorite_est_prevenue_des_actes_de_son_representant` | L2 |
| L2-03 | Plus rien après la révocation | Délégation révoquée ou expirée | Le SG agit | Refusé | Auto : `test_delegation_autorite.py::test_plus_rien_apres_revocation_ou_expiration` | L2 |
| L2-04 | Visa du wali sans refus | Plan ORSEC communal approuvé | Le wali vise | Plan en vigueur, plus modifiable | Auto : `test_visa_wali.py` (6 tests) | L2 |
| L2-05 | Suppléant n° 1 prend le commandement | Directeur indisponible | Le P/APC bascule | Le suppléant n° 1 de la fiche commande | Auto : `test_bascule_suppleant.py` (7 tests) | L2 |

### 8.3 L3 (EQ02-452) : alerte et évacuation

| N° | Objectif | Préconditions | Étapes | Résultat attendu | Type | Lien |
|---|---|---|---|---|---|---|
| L3-01 | Mise en alerte sans déclencher le plan | P/APC | Mettre en alerte, puis lever | Alerte créée puis levée, sans plan | Auto : `test_alerte_evacuation_l3.py::test_mise_en_alerte_sans_declencher_le_plan_puis_levee` | L3 |
| L3-02 | Alerte d'exercice : rien au public | P/APC, citoyen | Mettre en alerte d'exercice | Aucune notification aux citoyens | Auto : `test_l3_relecture.py::test_alerte_d_exercice_aucune_notification_aux_citoyens` | L3, choix validé |
| L3-03 | Choix validé : alerte d'exercice refusée par un plan ou une alerte du même type | Plan ou alerte réel en cours | Mettre en alerte d'exercice | Refusé | Auto : `test_l3_relecture.py::test_pas_d_alerte_d_exercice_par_dessus_une_alerte_reelle`, `::test_plan_reel_bloque_les_deux_alertes` | Choix validé (`taches/SUITE.md`) |
| L3-04 | Choix validé : alerte réelle refusée seulement par du réel | Exercice en cours | Mettre en alerte réelle | Acceptée | Auto : `test_l3_relecture.py::test_alerte_d_exercice_ne_bloque_pas_l_alerte_reelle`, `::test_plan_d_exercice_ne_bloque_pas_l_alerte_reelle` | Choix validé |
| L3-05 | Zone d'évacuation obligatoire pour C1, C2, C4, C5, C6, C9 | P/APC | Déclencher sans zone | Refusé | Auto : `test_l3_relecture.py::test_declenchement_sans_zone_d_evacuation_refuse_pour_les_types_a_evacuer` | L3 |
| L3-06 | Anomalie « évacuation non faite » | Protection civile, P/APC | Signaler puis traiter | Signalée par la Protection civile, traitée par l'autorité, reprise au rapport de levée | Auto : `test_alerte_evacuation_l3.py::test_evacuation_non_faite_signalee_puis_traitee`, `::test_anomalie_reprise_au_rapport_de_levee` | L3 |
| L3-07 | Écran de mise en alerte et de déclenchement | P/APC | Mettre en alerte, déclencher avec zone, en fr puis en ar | Motifs prédéfinis, carte de la zone, textes dans les deux langues | Manuel | L3 |

### 8.4 L4 (EQ02-453) : postes, PCF à PCF, réquisitions

| N° | Objectif | Préconditions | Étapes | Résultat attendu | Type | Lien |
|---|---|---|---|---|---|---|
| L4-01 | La Protection civile installe la tente du PCO | Plan déclenché, PCO module 1 | Installer, déplacer, rejoindre, fermer | Tout est tracé ; GPS seulement avec accord | Auto : `test_postes_commandement.py` (11 tests) | L4 |
| L4-02 | Renfort de PCF à PCF | PCF des deux modules | Le PCF demandé choisit ses agents par leur nom | Agents envoyés ; un agent n'a qu'une mission | Auto : `test_circuit_pcf_a_pcf.py` (9 tests) | L4 |
| L4-03 | Registre des réquisitions et contrôle des moyens | Autorité, PCO | Réquisitionner, restituer ; contrôler un moyen | Registre tracé ; rappel après le délai réglable | Auto : `test_requisitions_moyens.py` (9 tests) | L4 |
| L4-04 | Corrections de la relecture du lot | — | — | Voir le fichier | Auto : `test_l4_corrections_revue.py` (8 tests) | L4 |
| L4-05 | Carte des postes à l'écran | Autorité | Ouvrir la carte d'un plan réel et d'un exercice | Postes visibles, exercice marqué | Manuel | L4 |

### 8.5 L5 (EQ02-454) : plan ORSEC et citoyen

| N° | Objectif | Préconditions | Étapes | Résultat attendu | Type | Lien |
|---|---|---|---|---|---|---|
| L5-01 | Approbation avec délibération et scan signé | SG, P/APC | Approuver sans puis avec scan | Refusé sans, accepté avec | Auto : `test_plan_citoyen_l5.py::test_approbation_exige_la_deliberation_et_le_scan_signe` | L5 |
| L5-02 | Les 4 mesures du relèvement | Plan en relèvement | Lire les mesures | Les 4 mesures des textes | Auto : `test_l5_relecture.py::test_les_quatre_mesures_sont_celles_des_textes` | L5 |
| L5-03 | Choix validé : reprise des activités économiques suivie par le module 13 | Plan en relèvement | Lire le suivi des mesures | Mesure suivie par le module 13 | Auto : `test_plan_citoyen_l5.py::test_suivi_des_mesures_de_releve_par_module`, `test_l5_relecture.py::test_les_quatre_mesures_sont_celles_des_textes` | Choix validé (`taches/SUITE.md`) |
| L5-04 | Risques de ma commune (page publique) | Citoyen | Ouvrir la page | Risques de la commune, sans compte | Auto : `test_plan_citoyen_l5.py::test_risques_de_ma_commune_route_publique` | L5 |
| L5-05 | Document du plan ORSEC toujours en arabe | SG | Ouvrir la consultation du plan, écran en fr | Document en arabe | Manuel | L5, `CONSIGNES.md` |

### 8.6 L6 (EQ02-455) : exercices, veille, hébergement

| N° | Objectif | Préconditions | Étapes | Résultat attendu | Type | Lien |
|---|---|---|---|---|---|---|
| L6-01 | Exercice programmé, avis de la Protection civile, arrêt, lancement | P/APC, PCF module 1 | Programmer, donner l'avis, arrêter, lancer | Plan d'exercice lancé ; rapport relié | Auto : `test_exercices_veille_l6.py::test_exercice_programme_rappele_puis_lance_en_plan_d_exercice`, `::test_avis_de_la_protection_civile_puis_arret_et_rapport_de_l_exercice` | L6 |
| L6-02 | Bulletin de veille | Cellule de veille | Publier un bulletin | Autorités concernées prévenues ; zones citées sous surveillance | Auto : `test_exercices_veille_l6.py::test_bulletin_de_veille_previent_les_autorites_concernees`, `::test_bulletin_de_veille_met_des_zones_citees_sous_surveillance` | L6 |
| L6-03 | Sites d'hébergement | PCF module 7 | Recenser, ouvrir un site | Occupation reprise dans le point de situation | Auto : `test_hebergement_l6.py` (2 tests) | L6 |

### 8.7 Suite, tâches 1 à 13

| N° | Objectif | Préconditions | Étapes | Résultat attendu | Type | Lien |
|---|---|---|---|---|---|---|
| S-01 | Scénario complet réel, exercice, représentant | Comptes d'El Kseur | Jouer le scénario par l'API | Chaque étape réussit ; droits et notifications vérifiés | Auto : `test_scenario_complet_l1_l6.py` (3 tests) | Tâche 1 |
| S-02 | Relecture L1, L2, L4 | — | — | Marqueur d'exercice, pas de double traitement | Auto : `test_relecture_suite2.py` (5 tests) | Tâche 2 |
| S-03 | Le wali décide sur les plans rattachés | Plan de wilaya et plan communal du même type | Le wali agit sur le plan communal | Permis ; P/APC prévenu ; autre type reste au P/APC | Auto : `test_wali_plans_rattaches.py` (5 tests) | Tâche 3 |
| S-04 | Suite complète et CI | — | Lancer la CI | Tests sautés seulement faute de modèle | Auto : CI | Tâche 4 |
| S-05 | Écrans L1 à L6 en fr et en ar | — | — | Chaque texte existe dans les deux langues | Auto : `test_traductions_suite5.py` (7 tests) | Tâche 5 |
| S-06 | Documentation exacte | — | — | Routes, tables, événements documentés existent | Auto : `test_documentation_lots.py` (6 tests) | Tâche 6 |
| S-07 | Notifications en temps réel | Compte connecté | Ouvrir le flux | Seules ses notifications, fermeture si compte désactivé | Auto : `test_notifications_flux.py` (7 tests) ; Manuel : cloche qui sonne sans recharger | Tâche 7 |
| S-08 | Registre des décisions des PCF | PCF d'un module mobilisé | Enregistrer une décision | Motif prédéfini, journal, notification, rapport de levée | Auto : `test_decisions_pcf.py` (3 tests) | Tâche 8 |
| S-09 | Mémoire des modèles | — | — | Modèle libéré après le délai, jamais pendant un calcul | Auto : `test_memoire_modeles.py` (10 tests) ; Manuel : dictée réelle en local | Tâche 9 |
| S-10 | KPI pendant une crise | Autorité | Ouvrir le tableau de bord pendant un plan | Crise signalée, rafraîchi toutes les 30 s | Auto : `test_kpi_crise.py` (4 tests) ; Manuel : écran | Tâche 10 |
| S-11 | Lint du front | — | `npm run lint` | Seuls les 2 avertissements d'AssistantPage | Auto : `test_lint_suite11.py` (5 tests) et CI | Tâche 11 |
| S-12 | Intégration | — | CI sur `integration-suite` | Verte | Auto : CI | Tâche 12 |
| S-13 | Suivi GPS en direct | PCO, PCF, agent en service | Envoyer des positions, lire la carte | Accord révocable, droits du serveur, exercice séparé | Auto : `test_suivi_gps.py` (10 tests) ; Manuel : carte sur téléphone | Tâche 13 |

### 8.8 Suite 2, tâche 14 : décisions du 14/12

| N° | Objectif (décision) | Préconditions | Étapes | Résultat attendu | Type | Lien |
|---|---|---|---|---|---|---|
| D-01 | Un exercice ne bloque jamais le vrai plan du même type | Exercice en cours | Déclencher le plan réel du même type | Plan réel déclenché ; l'autorité est invitée à arrêter l'exercice | Auto : `test_suite2_decisions.py::test_d1_le_plan_reel_se_declenche_pendant_un_exercice_du_meme_type`, `::test_d1_un_plan_reel_sans_exercice_n_invite_personne` | Décision 1 |
| D-02 | La levée d'un plan rattaché reste au P/APC | Plan communal rattaché | Le wali lève | Refusé ; le P/APC lève | Auto : `::test_d2_la_levee_du_plan_communal_rattache_reste_au_p_apc` | Décision 2 |
| D-03 | Le PCO voit les agents d'une autre commune en renfort | Renfort accepté | Lire la carte | Agents visibles | Auto : `::test_d3_le_pco_voit_les_agents_d_une_autre_commune_pendant_le_renfort` | Décision 3 |
| D-04 | Positions de plus de 30 min ignorées | Agents avec positions | Lire les agents proches | L'agent à la position ancienne reste listé, sans distance, avec l'heure de sa position ; le plus proche est en tête | Auto : `::test_d4_agents_proches_sans_les_positions_de_plus_de_30_minutes` | Décision 4 |
| D-05 | Le wali télécharge les traces d'un plan rattaché | Plan rattaché ou non | Télécharger | Permis si rattaché ; sinon lecture seule | Auto : `::test_d5_le_wali_telecharge_les_traces_d_un_plan_communal_rattache`, `::test_d5_sans_rattachement_le_wali_lit_la_carte_sans_telecharger` | Décision 5 |
| D-06 | Dictée : garder la tâche 9 | — | — | Aucun changement | Aucun test nouveau (rapport tâche 14) | Décision 6 |
| D-07 | Exercice d'un autre territoire : 404 partout | Autre territoire | Annuler, avis, arrêter, lancer | 404 | Auto : `::test_d7_exercice_d_un_autre_territoire_404_partout` | Décision 7 |
| D-08 | Anomalies lues par l'autorité et la Protection civile, pas les agents | Anomalie signalée | Lire en agent | Liste vide | Auto : `::test_d8_anomalies_lues_par_l_autorite_et_la_protection_civile_pas_par_les_agents` | Décision 8 |
| D-09 | Marqueur d'exercice quand le seul plan actif est un exercice | Exercice seul, plan réel, aucun plan | Notifier | Marqueur seulement dans le premier cas | Auto : `::test_d9_*` (3 tests) | Décision 9 |
| D-10 | Un exercice ne prend jamais de signalement réel | Exercice en cours | Signalement réel | Pas dans l'exercice | Auto : `::test_d10_un_exercice_ne_prend_jamais_de_signalement_reel` | Décision 10 |
| D-11 | Avis de levée à tous les modules mobilisés | Module libéré avant | Lever | Le module est prévenu | Auto : `::test_d11_avis_de_levee_aux_modules_liberes_avant` | Décision 11 |
| D-12 | Décisions du PCF aux PCO concernés | Décision d'un PCF | Enregistrer | PCO concernés prévenus | Auto : `::test_d12_les_pco_des_modules_concernes_sont_prevenus` | Décision 12 |
| D-13 | KPI : 30 s pendant un exercice ; période qui glisse | Exercice, crise | Ouvrir le KPI | Rafraîchi ; période avancée | Auto : `::test_d13_*` (2 tests) ; Manuel : changement de jour | Décision 13 |
| D-14 | Journaux du suivi dans la main courante ; carte sur le flux | Plan avec suivi | Lire la main courante, la carte | Catégorie `suivi` selon les droits ; carte sur le flux | Auto : `::test_d14_*` (3 tests) | Décision 14 |
| D-15 | Délégation : « responsable de module (PCO) » | — | Lire le message d'erreur | Nouveau libellé | Auto : `::test_d15_delegation_dit_responsable_de_module` | Décision 15 |

### 8.9 Suite 2, tâche 15 : tout le reste en arabe

| N° | Objectif | Préconditions | Étapes | Résultat attendu | Type | Lien |
|---|---|---|---|---|---|---|
| A-01 | Chaque message du serveur a sa version arabe | — | — | Aucun message sans arabe, mêmes valeurs insérées | Auto : `test_suite2_arabe.py::test_chaque_message_du_serveur_a_sa_version_arabe_avec_les_memes_trous` | Tâche 15 |
| A-02 | Erreurs 404, 403, 422 en arabe | — | Appeler l'API | `detail` français, `detail_ar` arabe | Auto : `::test_erreurs_404_403_422_ont_leur_version_arabe` | Tâche 15 |
| A-03 | Anciennes notifications traduites | Notification déjà en base | Lire les notifications | `message_ar` calculé | Auto : `::test_notification_deja_en_base_est_traduite_a_la_lecture` | Tâche 15 |
| A-04 | Raison de levée et contrôles CC en arabe | Plan en relèvement ; plan en rédaction | Lire la console ; lever ; lire les contrôles | `levee_raison_ar`, `detail_ar` du 409, `details_ar` | Auto : `::test_raison_de_la_levee_en_arabe_dans_la_console_et_dans_le_refus`, `::test_details_des_controles_cc_en_arabe`, `::test_fiche_incomplete_refusee_avec_sa_liste_en_arabe` | Tâche 15 |
| A-05 | Menu et écrans sans texte français en dur | — | — | Menu traduit ; dictionnaires complets | Auto : `::test_menu_pro_entierement_en_arabe`, `::test_dictionnaires_de_la_tache_15_complets_et_branches`, `::test_ecrans_de_la_tache_15_sans_texte_francais_en_dur` | Tâche 15 |
| A-06 | Écrans en arabe à l'œil | Admin, PCO, PCF, citoyen ; écran en arabe | Ouvrir menu, alertes du module, administration, comptes, connexion (comptes de démonstration), contacts ; provoquer une erreur | Tout en arabe, écriture de droite à gauche, noms de communes et numéros d'urgence inchangés | Manuel | Tâche 15 |

## 9. Matrice de traçabilité

| Ticket ou tâche | Cas de test | Fichiers de tests |
|---|---|---|
| L1 (EQ02-450) | L1-01 à L1-07 | `test_circuit_renfort_pcf.py`, `test_engagement_modules.py`, `test_gravite_plusieurs_plans.py` |
| L2 (EQ02-451) | L2-01 à L2-05 | `test_delegation_autorite.py`, `test_visa_wali.py`, `test_bascule_suppleant.py` |
| L3 (EQ02-452) | L3-01 à L3-07 | `test_alerte_evacuation_l3.py`, `test_l3_relecture.py` |
| L4 (EQ02-453) | L4-01 à L4-05 | `test_postes_commandement.py`, `test_circuit_pcf_a_pcf.py`, `test_requisitions_moyens.py`, `test_l4_corrections_revue.py` |
| L5 (EQ02-454) | L5-01 à L5-05 | `test_plan_citoyen_l5.py`, `test_l5_relecture.py` |
| L6 (EQ02-455) | L6-01 à L6-03 | `test_exercices_veille_l6.py`, `test_hebergement_l6.py` |
| Choix validés (`taches/SUITE.md`) | L3-03, L3-04, L5-03 | `test_l3_relecture.py`, `test_plan_citoyen_l5.py`, `test_l5_relecture.py` |
| Suite, tâches 1 à 13 | S-01 à S-13 | `test_scenario_complet_l1_l6.py`, `test_relecture_suite2.py`, `test_wali_plans_rattaches.py`, `test_traductions_suite5.py`, `test_documentation_lots.py`, `test_notifications_flux.py`, `test_decisions_pcf.py`, `test_memoire_modeles.py`, `test_kpi_crise.py`, `test_lint_suite11.py`, `test_suivi_gps.py` |
| Suite 2, tâche 14 (décisions 1 à 15) | D-01 à D-15 | `test_suite2_decisions.py` |
| Suite 2, tâche 15 | A-01 à A-06 | `test_suite2_arabe.py` |
| Suite 2, tâche 17 (rapport de tests) | — | `test_rapport_tests.py` |

## 10. À compléter par l'équipe

- Numéros Jira des tâches de la suite et de la suite 2.
- Qui passe les tests manuels, quand, et sur quelle machine.
- Résultats des tests manuels (passé, échoué, remarque).
