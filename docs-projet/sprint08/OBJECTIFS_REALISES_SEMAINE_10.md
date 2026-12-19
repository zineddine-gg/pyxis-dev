# Objectifs réalisés, semaine 10 (sprint 8) (brouillon)

Sprint 8 : du jeudi 10 au mercredi 16 décembre 2026. Revue de sprint le 16 décembre.

Brouillon tiré du dépôt `pyxis-dev`. Seuls des faits vérifiables dans le dépôt sont écrits ici (code, tests, CI,
rapports `taches/*.md`). Ce qui ne se vérifie pas dans le dépôt (Jira, décisions du Product Owner, travail des
autres membres, autres dépôts) est marqué « à compléter par l'équipe ».

Remarque sur les codes : la plupart des codes des objectifs (N11, Q10, Q11, N3, N12, D51, D52, D54, D55, D45, R13, R15,
D33, D35, N20, N1, N13 à N19, R11, R12, R14, G4, G5, OC-14) ne sont cités nulle part dans le dépôt. Seuls D5, D9,
D32, D38, D44 et D48 y sont cités. Le lien entre un code et le travail est donc à confirmer par l'équipe.

## 1. État des objectifs

| Objectif | Échéance | État | Preuve dans le dépôt | Écart | Prochaine étape |
|---|---|---|---|---|---|
| O1. Lot OC-12 / OC-13 envoyé au dépôt de l'équipe et testé (N11, Q10, Q11, N3, N12) | Vendredi 11 | À compléter par l'équipe | Le dépôt de l'équipe n'a pas été consulté. Dans `pyxis-dev`, OC-13 est cité par D48 (`backend/app/modules/redaction/router.py`). | Envoi et tests dans le dépôt de l'équipe non vérifiables ici. | L'équipe confirme l'envoi et le résultat des tests. |
| O2. Plan ORSEC entièrement visible comme le canevas, et verrouillé une fois approuvé (D48, D51, D52, D54, D55) | Lundi 14 | Partiel (à confirmer par l'équipe) | D48 : route du plan entier dans l'ordre du canevas (`redaction/router.py`), écran `ConsultationPlanPage.tsx`, test `test_consultation_plan.py::test_document_gives_the_whole_plan_in_one_call_with_rights` (fiches 01 à 11). Verrou : `test_visa_wali.py::test_plan_vise_n_est_plus_modifiable_par_personne`. | D51, D52, D54, D55 introuvables dans le dépôt. Affichage identique au canevas non vérifié à l'écran. | Test manuel L5-05 du plan de test ; l'équipe dit ce que couvrent D51 à D55. |
| O3. Finir le suivi de crise OC-13 (D38, D44, D45) | Lundi 14 | Partiel (à confirmer par l'équipe) | D38 : tableau de situation du PCF (`plans/service.py`, `TableauSituationPage.tsx`), `test_d38_tableau_situation.py` (3 tests). D44 : carte et tableaux relus toutes les 15 s pendant un plan actif (`application/live.ts`, `PlanConsolePage.tsx`, `SituationPage.tsx`). Suivi GPS en direct (tâche 13, `test_suivi_gps.py`). | D45 introuvable dans le dépôt. D44 n'a pas de test automatique dédié. | L'équipe dit ce que couvre D45 ; test manuel du rafraîchissement. |
| O4. Budget OC-14 et SMS (R13, R15, D32) | Samedi 12 (SMS lundi 14) | Non atteint d'après le dépôt (à confirmer par l'équipe) | OC-14, R13 et R15 introuvables. « Budget » n'apparaît que dans `ConsultationPlanPage.tsx`. D32 (SMS) : `evacuations/service.py` dit que le SMS n'est pas fait ici. | Aucun module budget ni envoi de SMS dans le dépôt. | L'équipe dit si ce travail est ailleurs ; sinon, report au sprint suivant. |
| O5. Alléger les écrans (D53) | — | Abandonné | D53 désigne l'ancien allègement des écrans, abandonné le 11/12 par décision de l'utilisateur. D53 introuvable dans le dépôt. Les menus allégés du 17/12 sont une autre tâche (D70, EQ02-483, terminée) : ils ne relèvent pas de D53. | — | Aucune. |
| O6. Aide IA et documentation (D9, D5, D33, D35, N20, doc L1 à L5) | — | À compléter par l'équipe | L'IA n'est pas dans ce dépôt. Documentation des lots : `docs-technique/LOTS_L1_L6.md`, vérifiée par `test_documentation_lots.py` (6 tests). D5 (fiche consultée hors ligne par l'agent) et D9 (comptes sans rôle) existent dans le code, avec `test_hors_ligne.py` et `test_comptes_sans_role.py`. | D33, D35, N20 introuvables. Partie IA non vérifiable ici. | Le pôle IA complète cette ligne. |
| O7. Installation, suivi, reports (N1, N13 à N19, R11, R12, R14, G4, G5) | Mardi 15 | À compléter par l'équipe | Aucun de ces codes n'est cité dans le dépôt. `docker-compose.yml` et les scripts de `backend/scripts/` (modèles, carte) existent. | Rien de vérifiable relié à ces codes. | L'équipe complète. |

## 2. Travail ajouté pendant le sprint

Travail présent dans le dépôt mais absent de la liste O1 à O7.

| Travail | Contenu | Preuve |
|---|---|---|
| L1 (EQ02-450) | Renforts validés par le PCF, modules en attente ou engagés, gravité, plusieurs plans | `test_circuit_renfort_pcf.py`, `test_engagement_modules.py`, `test_gravite_plusieurs_plans.py` |
| L2 (EQ02-451) | Représentant de l'autorité, visa du wali, suppléant n° 1 | `test_delegation_autorite.py`, `test_visa_wali.py`, `test_bascule_suppleant.py` |
| L3 (EQ02-452) | Mise en alerte, évacuation au déclenchement, anomalies | `taches/L3_RAPPORT.md`, `test_alerte_evacuation_l3.py`, `test_l3_relecture.py` |
| L4 (EQ02-453) | Postes de commandement, PCF à PCF, réquisitions, contrôle des moyens | `test_postes_commandement.py`, `test_circuit_pcf_a_pcf.py`, `test_requisitions_moyens.py` |
| L5 (EQ02-454) | Plan ORSEC et citoyen | `taches/L5_RAPPORT.md`, `test_plan_citoyen_l5.py`, `test_l5_relecture.py` |
| L6 (EQ02-455) | Exercices, veille, hébergement | `taches/L6_RAPPORT.md`, `test_exercices_veille_l6.py`, `test_hebergement_l6.py` |
| Suite, tâches 1 à 12 | Scénario complet, relecture, wali, CI, traductions, documentation, notifications en temps réel, décisions des PCF, mémoire des modèles, KPI, lint, intégration | `taches/SUITE-1_RAPPORT.md` à `SUITE-12_RAPPORT.md` |
| Suite, tâche 13 : suivi GPS | Positions des agents en direct, accord révocable, droits du serveur, exercice séparé | `taches/SUITE-13_RAPPORT.md`, `test_suivi_gps.py` |
| Suite 2, tâche 14 | 15 décisions du 14/12 | `taches/SUITE2-14_RAPPORT.md`, `test_suite2_decisions.py` (21 tests) |
| Suite 2, tâche 15 | Tout le reste en arabe | `taches/SUITE2-15_RAPPORT.md`, `test_suite2_arabe.py` (12 tests) |
| Suite 2, tâche 16 | Intégration des tâches 14 et 15 | `taches/SUITE2-16_RAPPORT.md` |
| Suite 2, tâche 17 | Rapport des tests dans la CI ; ces trois documents | `taches/SUITE2-17_RAPPORT.md`, `test_rapport_tests.py` |

Les numéros de tickets suivent la liste confirmée le 14/12/2026 : L1 EQ02-450 à L6 EQ02-455, OC-15 EQ02-456.

## 3. Indicateurs

| Indicateur | Valeur | Source |
|---|---|---|
| Suite complète à 100 % au moins une fois | Oui : aucun test échoué ; seuls des tests qui demandent un outil ou un modèle absent sont sautés | CI de `integration-suite` (run n° 3, commit `4499e1d`) et de `suite2-16-integration` (run n° 4) ; suite locale de `suite2-16-integration` : 750 réussis, 4 sautés |
| CI verte | Oui : run n° 4 de `suite2-16-integration` (commit `17feb8c`, 14/12/2026), 749 réussis, 5 sautés, 0 échec ; lint et build des écrans réussis | `RAPPORT_TESTS_AUTOMATISES_SPRINT8.md` |
| Toutes les fiches du canevas affichées | Fiches 01 à 11 données en un appel (test automatique) ; affichage à l'écran à vérifier à la main | `test_consultation_plan.py::test_document_gives_the_whole_plan_in_one_call_with_rights` |
| Vélocité, points réalisés, burndown | À compléter par l'équipe | Jira |
| Tickets fermés et reportés | À compléter par l'équipe | Jira |
