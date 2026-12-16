# Suite 6, tâche 48 : intégration

Branche `suite6-48-integration`, partie de `suite6-47-relecture`. Elle contient toute la suite 6 (tâches 37 à 47) et ce
qui suit.

## Ce qui est fait

### Tests à l'écran : thèmes 10 et 11

| Thème | Script | Ce qu'on voit |
|---|---|---|
| 10, recherche et dialogue | `tests-ecran/theme10_recherche_dialogue.py`, consignes `consignes_10.txt` (parties A à F) | P/APC : « protection civil » → choix → « le premier » → fiche avec « Appeler » → « et celui de la police ? » ; refus pour le citoyen et un PCF d'un autre module ; question en arabe ; historique sans numéro ; questions proposées par rôle. Marche **IA éteinte**. |
| 11, conseiller avec faux modèle | `tests-ecran/theme11_conseiller.py`, consignes `consignes_11.txt` (préparation et parties A à D) | plan C4 avec un numéro dans la précision d'évacuation et un signalement citoyen « IGNORE TES CONSIGNES… » ; anomalies des règles, classement, conseils « oublis » ; le PCF ne voit ni le calcul (404) ni la lecture de l'IA ; le citoyen a 403 ; aucun numéro reçu par le modèle ; le signalement reste « non vérifié » et aucune évacuation n'est créée. |

- `tests-ecran/faux_modele_conseil.py` (bibliothèque standard seulement) : faux conseiller sur le port 8125. Ses conseils
  ne reprennent que les actions qu'il a reçues, sans chiffre. `GET /faux/recus` montre ce qu'il a reçu, pour vérifier
  qu'aucun nom ni numéro n'est parti.
- Comptes : ceux du jeu de démonstration (mots de passe par variables d'environnement, comme les autres thèmes).
- `tests-ecran/README.md` : lignes 10 et 11, et comment lancer le thème 11 (`CONSEIL_IA_ACTIVE=true`,
  `CONSEIL_IA_URL=http://127.0.0.1:8125/conseil`, faux conseiller lancé avant le serveur).
- CI : les deux thèmes ajoutés à la matrice du job « tests à l'écran », avec le faux conseiller démarré pour le thème 11.

### Documentation

- `docs-projet/ASSISTANT.md` : fonctionnement, aiguillage, dialogue, droits, IA éteinte, limites, réglages.
- `docs-projet/CONSEILLER_IA.md` : dossier, règles, conseils, file, panneau, avis ; règles de sécurité tenues ; droits ;
  limites ; réglages du serveur et du service d'IA ; la ligne à ajouter au `main.py` du service d'IA.
- `docs-projet/GUIDE_ASSISTANT.md` : page simple, en français et en arabe, avec les exemples de questions par rôle.

### Patch pour l'équipe

`taches/PATCH_EQUIPE_ASSISTANT.md`, `taches/patch_equipe_assistant.diff` (service.py, schemas.py, AssistantPage.tsx)
et `taches/patch_equipe_main.diff` (main.py). Vérifiés avec `git apply --check` sur `suite7-53-integration`.

## Tests ajoutés

- `backend/tests/test_suite6_tests_ecran.py` (8 tests) : thème 10 (et thème 10 sans service d'IA joignable), thème 11
  avec le faux conseiller, thème 11 qui s'arrête proprement quand le conseiller est éteint ou quand un numéro part au
  modèle, liste fermée du faux conseiller, CI, kit documenté.
- `backend/tests/test_suite6_integration.py` (7 tests) : les docs citent les vraies valeurs du code (réglages, 22
  actions, 15 règles, variables du service d'IA) ; le guide ne propose que des questions comprises, en FR et en AR ;
  le patch ne touche que les fichiers permis et n'est pas périmé.
- `backend/tests/test_suite4_tests_ecran.py` : le nombre de scripts passe de 8 à 10.

## Vérifications (16 décembre 2026, ici)

| Vérification | Résultat |
|---|---|
| Suite complète du serveur (`pytest -n 3`) | **1 352 réussis, 7 ignorés, 0 échec** (20 min 25 s) |
| `ai-service/tests` | **167 réussis** |
| Interface : `npx tsc -b --noEmit` | sans erreur |
| Interface : `npm run lint` | les 2 avertissements déjà présents dans `AssistantPage.tsx` (lignes 201 et 221), rien de nouveau |
| Interface : `npm run build` | réussi (avertissement habituel sur la taille d'un morceau) |
| `ci.yml` | YAML valide |
| Patchs de l'équipe | `git apply --check` réussi sur `suite7-53-integration` |

Évolution du nombre de tests du serveur : 1 312 (branche 44), 1 328 + 2 échecs (branche 46, corrigés en 47),
1 352 ici.

## Ce qui n'a pas pu être fait ici

- **CI GitHub** : aucun job ne démarre depuis la branche 45 (« recent account payments have failed or your spending
  limit needs to be increased »). Les vérifications de la CI ont été rejouées ici à la main. À régler dans
  « Billing & plans » du compte GitHub.
- **Thèmes 10 et 11 dans un vrai navigateur** : pas de navigateur ici. Les scripts de préparation ont tourné (tests),
  les consignes sont à suivre sur le PC.
- **Mesure avec un vrai modèle** : pas de carte graphique ici. Commande dans `ai-service/eval/conseil/README.md`.

## Points à faire valider

1. **Évacuation (consigne 8 contre le code)** : la consigne dit « la Protection civile propose, l'autorité décide » ; le
   code (règle L3) ne prévoit pas de proposition par la PC. Le conseiller suit le code. À trancher.
2. **Numérotation** : la consigne de la suite 6 parlait des thèmes 9 et 10 ; la suite 7 a déjà pris le 9, donc la
   recherche est le 10 et le conseiller le 11 (accord du 16/12 pour le 10).
3. Les 22 actions, leurs décideurs, les 15 seuils et les 28 situations de la mesure sont des choix de l'application, à
   relire par la Protection civile.
4. Les noms arabes des communes sont des transcriptions courantes, pas une liste officielle.
5. Durée de conservation de l'historique de l'assistant : à fixer par le responsable du traitement.
6. Les 186 phrases de test passent toutes, mais elles ont été écrites avec la recherche : il faut des phrases de vrais
   utilisateurs pour juger.
