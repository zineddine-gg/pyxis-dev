# Préparation des tests à l'écran (suite 4, tâche 25)

Un script Python par thème. Chaque script passe seulement par l'API, part d'une base de démonstration propre et
laisse l'application prête à regarder. Les étapes à l'écran sont dans le fichier `consignes_<n>.txt` du thème.

| Thème | Script | Consignes |
|---|---|---|
| 1. Crise en direct | `theme1_crise.py` | `consignes_1.txt` |
| 2. Temps réel et suivi GPS | `theme2_temps_reel.py` (option `--en-direct MINUTES`) | `consignes_2.txt` |
| 3. Relèvement (art. 18, art. 80, comptes rendus) | `theme3_releve.py` | `consignes_3.txt` |
| 4. Exercice et cellule de veille | `theme4_exercice_veille.py` | `consignes_4.txt` |
| 5. Plan ORSEC de la commune et de la wilaya | `theme5_plan_orsec.py` | `consignes_5.txt` |
| 6. KPI | `theme6_kpi.py` | `consignes_6.txt` |
| 7. Interface en arabe | `theme7_arabe.py` | `consignes_7.txt` |
| 8. Analyse des photos par l'IA locale | `theme8_analyse_photo.py` (avec `faux_modele_vision.py` sans carte graphique) | `consignes_8.txt` |
| 9. Suite 7 : type corrigé, proposition de l'IA, cachet et signature | scripts des thèmes 8 et 5 | `consignes_9.txt` |
| 10. Recherche dans la base et dialogue de l'assistant | `theme10_recherche_dialogue.py` | `consignes_10.txt` |
| 11. Conseiller de l'IA | `theme11_conseiller.py` (avec `faux_modele_conseil.py` sans carte graphique) | `consignes_11.txt` |

## Avant chaque thème (PC Windows)

1. Remettre la copie de la base de démonstration. Les scripts ne vident pas la base : s'ils trouvent un plan déjà
   déclenché (ou, pour le thème 5, un plan ORSEC déjà ouvert), ils s'arrêtent sans rien modifier.
2. Lancer l'API sur le port 8123 et Vite sur le port 5186.
3. Lancer le script depuis la racine du dépôt :

```
set TEST_API=http://127.0.0.1:8123
py tests-ecran\theme1_crise.py
```

`TEST_API` vaut `http://127.0.0.1:8123` par défaut. Python 3.10 ou plus suffit : rien à installer.

Thème 8 : l'API doit avoir `ANALYSE_PHOTO_ACTIVE=true`. Sans carte graphique, lancer d'abord
`py tests-ecran\faux_modele_vision.py` (port 8124) et mettre
`ANALYSE_PHOTO_URL=http://127.0.0.1:8124/vision/analyser` dans `backend\.env` (détails dans `consignes_8.txt`).
Ses images sont dessinées par `images_essai.py` (aucune photo réelle, aucune personne).

Thème 11 : sans carte graphique, lancer d'abord `py tests-ecran\faux_modele_conseil.py` (port 8125) et mettre
`CONSEIL_IA_ACTIVE=true` et `CONSEIL_IA_URL=http://127.0.0.1:8125/conseil` dans `backend\.env` (détails dans
`consignes_11.txt`). Le thème 10 marche service IA éteint.

## Mots de passe

Ce sont ceux de l'écran de connexion (DemoAccounts.tsx) ; les scripts n'en changent aucun et n'en affichent aucun.
Ils les lisent, dans cet ordre :

- comptes de démonstration : `TEST_MOT_DE_PASSE`, sinon `DEMO_PASSWORD`, sinon la ligne `DEMO_PASSWORD` de
  `backend\.env` ;
- administrateur (thème 4 seulement, pour créer le compte de la cellule de veille `veille.bejaia@cadm.dz` avec le
  mot de passe des comptes de démonstration) : `TEST_MOT_DE_PASSE_ADMIN`, sinon `SEED_ADMIN_PASSWORD`, sinon
  `backend\.env` ; adresse : `TEST_ADMIN_EMAIL`, sinon `SEED_ADMIN_EMAIL`, sinon `admin@cadm.dz`.

## Résultat

Le script affiche chaque étape, puis « Prêt. » et ce qu'il a créé (numéros de plan, de signalement…). En cas de
problème il affiche la raison en une ligne et rend le code 1.

## Vérification automatique

Le job `tests-ecran` de la CI lance chaque script contre un vrai serveur, chacun sur une base neuve, et échoue si un
script s'arrête en erreur. Les tests `backend/tests/test_suite4_tests_ecran.py` vérifient en plus ce que chaque
script laisse dans la base.
