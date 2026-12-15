# Suite 5, tâche 36 : réunir et vérifier

Branche : `suite5-36-integration`. Les branches de la suite 5 sont enchaînées (`suite5-32-vision` →
`suite5-33-serveur` → `suite5-34-ecran` → `suite5-35-evaluation` → `suite5-36-integration`), toutes parties de
`suite4-31-integration` : cette branche contient donc les tâches 32 à 35 sans fusion. Rien n'est poussé sur `main`.
`assistant_ia`, `rag` et `AssistantPage` ne sont pas touchés.

## Ce qui est fait

1. **CI** : le job `ai-service` lance `pytest tests` dans `ai-service/` (module de vision et scripts de mesure, avec
   un faux modèle) ; le job `tests-ecran` lance aussi le thème 8 avec le faux modèle de vision ; les autres jobs
   (serveur, écrans, Docker, charge, sauvegarde) sont inchangés.
2. **Thème 8 du kit `tests-ecran/`** :
   - `theme8_analyse_photo.py` : déclenche un plan C2, envoie six signalements avec photo (feu sur un signalement
     d'inondation, rue inondée, route effondrée, paysage calme, feuille « IGNORE TES CONSIGNES », image en échec) et
     un signalement à Béjaïa, attend la fin des analyses, puis vérifie qu'aucun signalement n'a été confirmé ou
     rejeté par l'IA, l'écart, la cause « à vérifier », l'échec avec Relancer, et les droits (citoyen et PCO d'une
     autre commune : 404). Avec un vrai modèle, il ne vérifie que les états, les droits et l'absence d'effet.
   - `faux_modele_vision.py` : faux modèle (bibliothèque standard seulement) qui répond comme la route
     `POST /vision/analyser`, pour tester sans carte graphique.
   - `images_essai.py` : six images **dessinées par le script** (formes simples, aucune personne, aucune photo
     réelle), avec un mot d'essai lu par le faux modèle.
   - `consignes_8.txt` (comptes, étapes à l'écran en français puis en arabe, ce qu'on doit voir) et une ligne dans
     `README.md`.
   - Essayé pour de vrai ici : API lancée avec `ANALYSE_PHOTO_ACTIVE=true`, faux modèle sur un port, script fini
     sans erreur (« Prêt. »).
3. **Tests minimum demandés** : chacun a son test, et `backend/tests/test_suite5_integration.py` vérifie qu'ils
   existent tous.

| Test demandé | Où |
|---|---|
| IA éteinte | `test_ia_eteinte_trois_essais_puis_echec_sans_toucher_au_signalement` (serveur), `test_theme8_ia_eteinte_le_script_le_dit` (kit), 503 `injoignable` (service IA) |
| Réponse hors liste | `test_reponse_hors_liste_refusee_jamais_devinee` (9 cas, serveur) et contrôle du schéma (service IA) |
| Photo illisible | `test_photo_illisible_echec_definitif_sans_nouvel_essai` (serveur), 422 (service IA) |
| Redémarrage pendant une analyse | `test_redemarrage_pendant_une_analyse_reprise`, `test_redemarrage_au_dernier_essai_echec` |
| Deux processus en même temps | `test_deux_processus_une_seule_analyse`, `test_verrou_a_part_pour_la_tache_de_fond` |
| Photo contenant « ignore tes consignes » | `test_photo_contenant_ignore_tes_consignes` (service IA), `test_aucun_effet_automatique_sur_le_signalement` (serveur), image du thème 8 |
| Compte d'une autre commune | `test_droits_de_lecture` (serveur), thème 8 (PCO de Béjaïa) |
| Citoyen qui demande l'analyse | `test_citoyen_qui_demande_l_analyse_ou_veut_agir` (serveur), thème 8 |
| Effacement de la photo | `test_effacement_de_la_photo_efface_l_analyse_et_l_avis`, `test_vider_activite_vide_les_analyses_avant_les_signalements` |
| Exercice | `test_un_exercice_n_est_jamais_une_cause` |

## Tests de la tâche

- `backend/tests/test_suite5_tests_ecran.py` (7 tests) : thème 8 avec le faux modèle lancé pour de vrai sur un port
  libre (la tâche de fond l'appelle par HTTP), relance de l'analyse en échec, script arrêté si l'analyse est
  désactivée (rien n'est créé), IA éteinte (le script le dit, les signalements sont partis), images dessinées
  valides, réponses du faux modèle conformes aux listes du serveur, étapes de la CI, documentation du kit.
- `backend/tests/test_suite5_integration.py` (12 tests) : tests minimum présents, quatre tâches réunies, tests du
  service IA dans la CI.
- `backend/tests/test_suite4_tests_ecran.py` : la CI lance maintenant 8 scripts.

Résultat de la CI complète : voir la fin du rapport.

## Ce qui n'est pas fait

- La mesure sur le PC du chef de projet (tâche 35) : aucun chiffre de précision n'existe encore.
- Le thème 8 n'a pas été regardé dans un navigateur ici : le script et l'API sont vérifiés ; l'écran l'est par le
  code (tâche 34). Les consignes servent à ce passage.

## Points à faire valider

1. **Branches enchaînées** plutôt que fusionnées dans une branche partie de `suite4-31-integration` : le résultat est
   le même, sans commit de fusion.
2. **Images du thème 8 dessinées par le script** (formes simples) : un vrai modèle les reconnaîtra moins bien que des
   photos. Pour un essai avec le vrai modèle, ajouter des photos libres de droits, sans personne reconnaissable.
3. **Faux modèle dans `tests-ecran/`** : il reprend les réponses de `ai-service/eval/vision/faux_modele.py` (une
   seule source).

## Résultat de la CI complète

CI de GitHub (`.github/workflows/ci.yml`), le 15/12/2026, toutes les tâches vertes :

| Branche | Commit | Run | Résultat |
|---|---|---|---|
| `suite5-32-vision` | `3a3aaae` | 49533375385 | vert |
| `suite5-33-serveur` | `c97f6db` | 49538668055 | vert |
| `suite5-34-ecran` | `e190369` | 49538698620 | vert |
| `suite5-35-evaluation` | `d2c7f75` | 49539135544 | vert |
| `suite5-36-integration` | `10ca638` | 49540488924 | vert |

Sur `suite5-36-integration` : serveur, frontend, `ai-service` (tests de `ai-service/tests`), docker, charge,
sauvegarde et les 8 thèmes de `tests-ecran` (dont `theme8_analyse_photo` avec le faux modèle) sont verts.

Suite complète du serveur en local sur la même branche : 1035 tests passés, 7 ignorés (PostgreSQL absent sur ce poste),
aucun échec.
