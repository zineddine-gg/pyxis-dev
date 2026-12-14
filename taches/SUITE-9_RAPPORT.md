# Suite, tâche 9 : mémoire des modèles de dictée et de traduction

Branche : `suite-9-memoire` (partie de `main`).

## Ce qui a été fait

- Les modèles locaux (dictée Whisper small/turbo, dictée kabyle, traduction NLLB) ne sont plus chargés au
  démarrage : ils se chargent à la première demande.
- Ils sont libérés après un délai d'inactivité réglable (`MODELES_INACTIVITE_MINUTES`, 15 minutes par défaut ;
  0 = gardés jusqu'à l'arrêt du serveur, comme avant). La demande suivante les recharge.
- Un modèle n'est jamais libéré pendant un calcul : chaque dictée et chaque traduction est entourée d'un compteur
  d'usage, et le délai repart de la fin du dernier calcul.
- Une surveillance en arrière-plan (fil démon, lancée au démarrage si `TACHES_PERIODIQUES`) vérifie au plus toutes les
  minutes (quatre fois par délai) et libère les modèles inactifs, puis lance le ramasse-miettes.
- Le préchargement reste possible : `DICTEE_PRECHAUFFAGE=true` (nouveau) et `TRADUCTION_PRECHAUFFAGE=true`
  (désormais `false` par défaut).
- La dictée ne change pas pour l'utilisateur : mêmes routes, mêmes réponses, mêmes 503 quand un modèle manque.

## Fichiers touchés

- `backend/app/core/memoire_modeles.py` (nouveau) : registre des modèles (`enregistrer`, `utilisation`,
  `marquer_charge`, `liberer_inactifs`, `etat`, `demarrer_surveillance`, `arreter_surveillance`).
- `backend/app/core/config.py` : `modeles_inactivite_minutes` (0 à 1440), `dictee_prechauffage` (false),
  `traduction_prechauffage` passe à false.
- `backend/app/modules/dictee/service.py` : `transcrire` entoure le calcul de l'usage du modèle (whisper ou kabyle) ;
  `liberer_modeles` (vide le cache des modèles, les verrous de calcul et le choix du matériel) ; `prechauffer` marque
  le modèle chargé.
- `backend/app/modules/dictee/kabyle.py` : `liberer_modele`.
- `backend/app/modules/traduction/service.py` : `traduire` entoure le calcul de l'usage du moteur ; `liberer_modele`
  (le cache des textes déjà traduits est gardé, il ne contient que du texte).
- `backend/app/main.py` : surveillance démarrée et arrêtée avec le serveur ; préchargement de la dictée seulement si
  `DICTEE_PRECHAUFFAGE`.
- `backend/.env.example`, `README.md` : réglages documentés.
- Aucune route, table, colonne ni écran nouveau. Rien de l'IA (assistant_ia, rag) n'est touché.

## Tests

- `backend/tests/test_memoire_modeles.py` (nouveau, 10 tests) :
  - réglages par défaut (chargement à la demande, 15 min, valeur négative refusée) ;
  - libération après le délai seulement, une seule fois ;
  - jamais pendant un calcul, délai compté depuis la fin du calcul ;
  - délai 0 : jamais libéré ;
  - une libération en échec n'empêche pas les autres ;
  - la surveillance en arrière-plan libère un modèle inactif ;
  - dictée : rien chargé avant la première dictée, libérée après 15 min, rechargée et fonctionnelle ensuite ;
  - dictée longue en cours dans un autre fil : modèle gardé jusqu'à la fin ;
  - modèle kabyle libéré et rechargé ;
  - traduction : moteur libéré ; un texte déjà traduit vient du cache sans recharger ; un nouveau texte recharge.
- Tests existants de la dictée et de la traduction (`test_dictee_metrics.py`, `test_dictee_kabyle.py`,
  `test_dictee_gpu.py`, `test_traduction.py`) : inchangés et verts (61 passés, 4 ignorés avec les nouveaux).
- Suite complète : **662 passés, 4 ignorés**.

## Choix de l'application

- 15 minutes d'inactivité par défaut, et plus de préchargement par défaut : choix de l'application (aucun texte ne
  l'impose).
- Le délai est un réglage du serveur (fichier `.env`), pas un écran d'administration.

## Points à faire valider

1. Sans préchargement, la première dictée (ou la première après une libération) attend le chargement : quelques
   secondes pour turbo, environ 1 s pour small. Faut-il garder `DICTEE_PRECHAUFFAGE=true` en production, au moins
   pendant une crise ?
2. 15 minutes vous conviennent-elles ? Un délai plus long évite des rechargements en pleine crise.
3. Le délai se règle dans `.env` et non dans un écran d'administration : est-ce suffisant ?
4. Avec plusieurs processus (plusieurs workers uvicorn), chacun charge et libère ses propres modèles, comme avant.
