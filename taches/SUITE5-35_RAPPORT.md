# Suite 5, tâche 35 : mesurer avant de faire confiance

Branche : `suite5-35-evaluation`, partie de `suite5-34-ecran`. Rien n'est poussé sur `main`. Aucun modèle n'est
entraîné. **Aucun résultat de précision n'est écrit** : je n'ai ni carte graphique ni le modèle ; la vraie mesure
se fera sur le PC du chef de projet avec les scripts ci-dessous.

## Ce qui est fait

1. **`ai-service/eval/vision/evaluer.py`** : lit un dossier d'images et un fichier CSV d'étiquettes, envoie chaque
   image à la route `POST /vision/analyser`, écrit `rapport.md` et `rapport.json`.
   - Par défaut, la route est appelée dans le même processus (même code que le service, Ollama local) ; `--url`
     appelle un service déjà lancé ; `--faux-modele` sert sans carte graphique (le rapport dit alors en gras que
     ses chiffres ne mesurent rien).
   - **Reprise** : chaque réponse est écrite et forcée sur le disque tout de suite (`resultats-<modèle>.jsonl`) ;
     relancer la même commande ne renvoie pas les images déjà faites ; une ligne coupée par un arrêt brutal est
     ignorée et la suite repart sur une ligne neuve ; `--reessayer-erreurs` renvoie les erreurs passagères (pas les
     images illisibles).
   - **Comparaison de modèles** : `--modele` répété (`--modele qwen3-vl:4b-instruct --modele qwen2.5vl:7b`), un
     passage par modèle, le modèle déchargé de la carte entre deux passages, un tableau de comparaison en tête du
     rapport.
2. **`mesures.py`** : lecture stricte des étiquettes (valeur hors liste = arrêt), calculs et rapport :
   **catastrophes manquées** (en premier), fausses alertes (et celles avec une confiance moyenne ou forte),
   précision et rappel par élément (seulement sur les images étiquetées à la main) et par type de MEDIC, matrice
   des dégâts, passage, personnes en danger manquées, temps par photo (moyenne, médiane, p95, max), erreurs.
3. **`preparer_medic.py`** : tire 300 images de la partie `test` de MEDIC (50 par type : séisme, feu, inondation,
   ouragan, glissement de terrain, pas de catastrophe), toujours les mêmes (graine fixe), les copie **hors du dépôt**
   (le script refuse un dossier suivi par git), écrit `etiquettes.csv`, `A_ETIQUETER_A_LA_MAIN.md` (ce que MEDIC ne
   mesure pas) et `LICENCE_MEDIC.txt`.
4. **`faux_modele.py`** : réponses fixes selon le nom du fichier, pour la CI et le kit d'essai (tâche 36).
5. **`etiquettes_exemple.csv`** : exemples d'étiquetage à la main (oued en crue, barbecue, coucher de soleil,
   travaux, fissure, neige), sans image.
6. **`docs-projet/ANALYSE_PHOTO.md`** : fonctionnement, limites, droits et loi 18-07 (avec une fiche du traitement),
   réglages, installation du modèle, façon de mesurer, licence de MEDIC, commandes.
7. **Aucune image dans le dépôt** : `.gitignore` bloque images, archives et résultats sous `ai-service/eval/vision/` ;
   deux tests le vérifient (côté serveur avec `git check-ignore` et `git ls-files`, côté service IA en parcourant le
   dossier).

## Licence de MEDIC (vérifiée)

Le fichier `LICENSE_CC_BY_NC_SA_4.0.txt` du dépôt `github.com/firojalam/medic` est le texte de la licence *Creative
Commons Attribution-NonCommercial-ShareAlike 4.0 International*. Sa section 1(k) définit « NonCommercial » comme
« not primarily intended for or directed towards commercial advantage or monetary compensation ». Le site de MEDIC
indique que chacun peut utiliser le jeu pour la recherche non commerciale. Donc : aucune image dans le dépôt, mesure
sur le PC du chef de projet dans le cadre universitaire, citation de MEDIC, pas de redistribution.

## Ce que MEDIC ne permet pas de mesurer

MEDIC donne un type de catastrophe et un niveau de dégâts par image, pas les éléments visibles. Il ne mesure pas :
le passage (route coupée, gênée, libre), les personnes en danger, les éléments précis (fissure ou effondrement, fumée
seule), les éléments absents de MEDIC (route effondrée ou bloquée, pont, accident, arbre ou poteau tombé, pollution,
neige ou verglas), ni les pièges (barbecue, coucher de soleil, brouillard, travaux). Ils sont à étiqueter à la main,
de préférence sur des photos prises en Algérie et libres de droits.

## Tests

`ai-service/tests/test_vision_eval.py` (28 tests, ajoutés au job `ai-service` de la CI par `pytest tests`) :
réponses du faux modèle conformes au schéma, mêmes listes que le service, lecture des étiquettes (7 valeurs hors
liste refusées, doublon refusé), catastrophe manquée, piège vu comme un feu (fausse alerte), hors sujet compté comme
manqué, précision et rappel seulement sur les images jugées (pas de chiffre inventé pour un élément jamais vu),
familles MEDIC et dégâts, erreurs non comptées comme « rien vu », passage et danger, rapport du faux modèle,
évaluation complète par la route (image illisible, image absente, image avec « ignore tes consignes »), reprise après
une coupure, réessai des seules erreurs passagères, comparaison de deux modèles, `--url` avec un seul modèle, service
éteint, échantillon MEDIC stratifié et reproductible, refus d'un dossier du dépôt, fichier d'exemple valide, aucune
image dans le dossier.
`backend/tests/test_suite5_vision_ci.py` : fichiers autorisés du service IA et aucune image ni résultat suivis par
git. Tous les tests du service IA passent (111).

## Ce qui n'est pas fait

- La mesure elle-même (pas de carte graphique ni de modèle ici) : aucun chiffre de précision n'existe encore.
- Les photos à étiqueter à la main (Algérie, pièges, éléments absents de MEDIC).
- Pas de service `docker compose` pour télécharger le modèle de vision : la commande `ollama pull` est dans la
  documentation (je n'ai pas touché aux services IA de `docker-compose.yml`).

## Points à faire valider

1. **Catastrophe manquée** = photo d'une catastrophe où le modèle ne voit aucun élément ou dit « hors sujet ». Une
   erreur (trop lent, illisible) est comptée à part, pas comme manquée.
2. **Fausse alerte** = photo sans catastrophe où le modèle voit au moins un élément, même avec une confiance faible
   (le nombre avec une confiance moyenne ou forte est donné à côté).
3. **Familles MEDIC → éléments** (`FAMILLES` dans `mesures.py`) et **dégâts MEDIC → `degats_visibles`** (peu ou
   pas → aucun, moyens → légers, graves → importants) : choix de l'application. Les familles se recouvrent
   (ouragan : eau, arbres, bâtiments) ; la précision par type est indicative.
4. **Échantillon** : 50 images par type, partie `test` de MEDIC, « autre catastrophe » écarté, graine 2026.
5. **Appel dans le même processus par défaut** : plus simple sur le PC (pas besoin de lancer le service), et c'est
   bien la route `POST /vision/analyser` qui est appelée. Si le service IA complet ne s'importe pas hors de Docker,
   utiliser `--url`.
6. **Usage commercial** : si CADM devenait un produit commercial, MEDIC ne pourrait plus servir sans l'accord de ses
   auteurs.
7. **`qwen2.5vl:7b` sur une carte de 6 Go** : le modèle fait environ 6 Go et risque de déborder sur le processeur ;
   la mesure du temps le dira.
