# Rapport des tests automatisés du sprint 8 (brouillon)

Brouillon tiré du dépôt `pyxis-dev` et des résultats de la CI GitHub. Ce qui ne se vérifie pas dans le dépôt est marqué
« à compléter par l'équipe ».

## 1. Exécution de référence

| Élément | Valeur |
|---|---|
| CI | GitHub Actions, `.github/workflows/ci.yml` |
| Run | n° 4 (identifiant 49270671807) |
| Branche | `suite2-16-integration` (tâches 1 à 15 réunies) |
| Commit | `17feb8c` |
| Date | 14/12/2026, de 10 h 59 à 11 h 38 (UTC) |
| Résultat | Verte (serveur et écrans) |

Run de contrôle : n° 5 (identifiant 49272246245), branche `suite2-17-documents`, commit `7c8d1f9`, même code plus le
rapport de tests de la tâche 17. Verte : 754 réussis, 5 sautés, 0 échec (28 min 25 s). C'est le premier run qui
publie le rapport détaillé (voir 6).

## 2. Totaux (run n° 4)

| Partie | Tests | Réussis | Échoués | Sautés | Taux de réussite (hors sautés) | Durée |
|---|---|---|---|---|---|---|
| Serveur (`pytest`) | 754 | 749 | 0 | 5 | 100 % | 38 min 44 s (un seul processus) |

| Partie | Commande | Résultat |
|---|---|---|
| Écrans : lint | `npm run lint` (oxlint, 280 fichiers) | 0 erreur, 2 avertissements (les deux dans `AssistantPage.tsx`, partie IA non touchée) |
| Écrans : types et build | `npm run build` (`tsc -b` puis Vite) | Réussi (460 modules) ; Vite signale un fichier de plus de 500 ko (avertissement de taille, pas une erreur) |

Sur la machine locale (4 processus), la même branche donne 750 réussis et 4 sautés : le test du lint tourne en local,
alors qu'il est sauté dans le travail serveur de la CI (voir 4).

## 3. Détail par lot (run n° 4)

Le nombre de tests vient de la collecte de `pytest` sur le même commit. Tous ces tests ont réussi dans le run n° 4
(aucun n'est parmi les 5 sautés).

| Lot ou tâche | Fichiers de tests | Tests | Résultat |
|---|---|---|---|
| L1 (EQ02-450) | `test_circuit_renfort_pcf.py` (11), `test_engagement_modules.py` (11), `test_gravite_plusieurs_plans.py` (8) | 30 | Tous réussis |
| L2 (EQ02-451) | `test_delegation_autorite.py` (13), `test_bascule_suppleant.py` (7), `test_visa_wali.py` (6) | 26 | Tous réussis |
| L3 (EQ02-452) | `test_alerte_evacuation_l3.py` (27), `test_l3_relecture.py` (10) | 37 | Tous réussis |
| L4 (EQ02-453) | `test_postes_commandement.py` (11), `test_circuit_pcf_a_pcf.py` (9), `test_requisitions_moyens.py` (9), `test_l4_corrections_revue.py` (8) | 37 | Tous réussis |
| L5 (EQ02-454) | `test_plan_citoyen_l5.py` (12), `test_l5_relecture.py` (5), `test_consultation_plan.py` (3) | 20 | Tous réussis |
| L6 (EQ02-455) | `test_exercices_veille_l6.py` (10), `test_hebergement_l6.py` (2) | 12 | Tous réussis |
| Suite, tâches 1 à 13 | `test_scenario_complet_l1_l6.py` (3), `test_relecture_suite2.py` (5), `test_wali_plans_rattaches.py` (5), `test_traductions_suite5.py` (7), `test_documentation_lots.py` (6), `test_notifications_flux.py` (7), `test_decisions_pcf.py` (3), `test_memoire_modeles.py` (10), `test_kpi_crise.py` (4), `test_lint_suite11.py` (5), `test_suivi_gps.py` (10) | 65 | 64 réussis, 1 sauté (lint, voir 4) |
| Suite 2, tâche 14 | `test_suite2_decisions.py` | 21 | Tous réussis |
| Suite 2, tâche 15 | `test_suite2_arabe.py` | 12 | Tous réussis |
| Autres tests du dépôt (sprints précédents, dictée, traduction) | 51 autres fichiers | 494 | 490 réussis, 4 sautés (voir 4) |
| **Total** | 81 fichiers | **754** | **749 réussis, 5 sautés** |

La tâche 17 ajoute `test_rapport_tests.py` (5 tests), réussis dans le run de contrôle n° 5.

Le classement des fichiers par lot suit les rapports `taches/*.md` et l'en-tête des fichiers de tests. Le lot L4 est
noté « EQ02-454 » dans plusieurs fichiers de tests : à vérifier dans Jira (à compléter par l'équipe).

## 4. Tests sautés et pourquoi

Les 5 tests sautés sont retrouvés par leur place dans la sortie de `pytest` (même ordre que la collecte).

| Test | Raison |
|---|---|
| `test_dictee_kabyle.py::test_real_kabyle_model_on_silence` | Modèle kabyle non installé |
| `test_dictee_kabyle.py::test_real_kabyle_model_on_a_recorded_sentence` | Modèle kabyle ou enregistrement d'essai absent |
| `test_dictee_metrics.py::test_real_engine_returns_no_text_for_silence` | Moteur de dictée (modèle) non installé |
| `test_traduction.py::test_real_model_keeps_the_end_of_a_safety_instruction` | Modèle de traduction non installé |
| `test_lint_suite11.py::test_oxlint_only_warns_on_the_untouched_ai_assistant` | oxlint non installé dans le travail serveur de la CI. Le lint est lancé par le travail écrans (0 erreur). |

## 5. Défauts trouvés et corrigés pendant le sprint

Tirés des rapports `taches/*.md`. Chaque correction a son test.

| Où | Défaut | Correction et test |
|---|---|---|
| Suite, tâche 1 | Le rapport de levée d'un exercice comptait une intervention réelle faite pendant l'exercice | `plans/perimetre.py` ; `test_scenario_complet_l1_l6.py` |
| Suite, tâche 1 | Les citoyens recevaient les consignes et l'avis de levée d'un exercice | `plans/service.py` ; `test_scenario_complet_l1_l6.py` |
| Suite, tâche 1 | Marqueur d'exercice absent du journal pour la levée, la phase, la gravité et l'évacuation décidée | `plans/service.py`, `evacuations/service.py` ; `test_scenario_complet_l1_l6.py` |
| Suite, tâche 2 | Marqueur d'exercice absent pour une vingtaine d'autres actions | Correction centrale dans `journaliser` ; `test_relecture_suite2.py::test_toute_action_sur_un_plan_d_exercice_porte_le_marqueur` |
| Suite, tâche 2 | Renfort traité deux fois (deux réponses en même temps) | `renforts/service.py` (409) ; `test_validation_du_pcf_pendant_la_transmission_d_office`, `test_deux_reponses_au_meme_renfort` |
| Suite, tâche 2 | Demande interne servie deux fois | `demandes_pcf/service.py` ; `test_deux_reponses_a_la_meme_demande_interne` |
| Suite, tâche 2 | Réquisition restituée deux fois | `requisitions/service.py` ; `test_deux_restitutions_de_la_meme_requisition` |
| Suite, tâche 4 | 6 tests échouaient au lieu d'être sautés sans les bibliothèques de dictée et de traduction | Marqueurs `skipif` |
| Suite, tâche 4 | La CI ne se lançait que sur une branche qui n'existe pas | Déclencheurs de `ci.yml` |
| L3, relecture du 12/12 | Alerte d'exercice visible du public ; alerte d'exercice qui bloquait l'alerte réelle ; évacuation non exigée par le serveur au déclenchement | `test_l3_relecture.py` (10 tests) |
| L5, relecture du 12/12 | Mesures de relèvement différentes des 4 mesures des textes ; module en attente qui déclarait une mesure | `test_l5_relecture.py` (5 tests) |
| L6, corrections du 11/12 | Zone hors des communes d'un bulletin mise sous surveillance ; exercice lancé sans avis de la Protection civile | `test_exercices_veille_l6.py` |
| Suite 2, tâche 16 | 4 messages de la tâche 14 sans version arabe | `messages_ar.py` ; trouvé par `test_suite2_arabe.py` |
| Suite 2, tâche 16 | La CI ne tournait pas sur les branches `suite2-*` | Déclencheurs de `ci.yml` |

Défauts trouvés par les autres membres de l'équipe ou dans Jira : à compléter par l'équipe.

## 6. Rapport produit par la CI (tâche 17)

Depuis la tâche 17, chaque run de la CI :

1. lance `pytest -q --junitxml=rapport-tests.xml` ;
2. transforme ce fichier en Markdown avec `backend/scripts/rapport_tests.py` : totaux, détail par fichier (réussis,
   échoués, sautés, durée), tests échoués, tests sautés avec leur raison ;
3. affiche ce Markdown dans le résumé du run, même si des tests échouent ;
4. publie `rapport-tests.xml` et `rapport-tests.md` comme artefact `rapport-tests`.

Le script a son test : `backend/tests/test_rapport_tests.py` (5 tests). Le premier artefact est celui du run n° 5. La
durée de chaque fichier et la raison exacte de chaque test sauté s'y lisent directement.

## 7. Limites

- **Dictée et traduction** : les modèles ne sont pas dans la CI. Les tests qui les demandent sont sautés (4 tests). Ils
  se lancent sur la machine locale, une fois les modèles téléchargés par les scripts de `backend/scripts/`.
- **Écrans** : aucun test automatique à l'écran (affichage, carte, arabe de droite à gauche, temps réel). Les tests
  Python lisent les fichiers du front (textes fr et ar, menu, absence de français en dur), mais ne lancent pas le
  navigateur. Les tests manuels sont dans `PLAN_DE_TEST_SPRINT8.md`.
- **Base de données** : les tests utilisent SQLite en mémoire, pas PostgreSQL.
- **IA** : `assistant_ia`, `rag` et `AssistantPage` ne sont pas couverts ici (pôle IA).
- Résultats des tests manuels : à compléter par l'équipe.
