# Suite 7, tâche 52 : réponses de « CADM IA » trop longues

Branche : `suite7-52-reponses-courtes` (partie de `suite7-49-type-photo`).

## Ce qui est fait

- `taches/patch_ai_service_reponses_courtes.md` : correctif à reporter à la main dans
  `ai-service/app/llm/generator.py` :
  - règle 5 du `QA_SYSTEM_PROMPT` : « Réponds en 2 ou 3 phrases courtes. Une liste seulement si la question demande
    une liste, 6 lignes au plus. Pas d'introduction ni de conclusion. » ;
  - `num_predict` : 160 pour une question sans liste, 320 si elle demande une liste, avec une fonction
    `demande_une_liste` de quelques lignes (mots « liste », « étapes », « quels sont »… en français et en arabe) ;
  - un correctif facultatif si des réponses (surtout en arabe) sont coupées au milieu d'une phrase ;
  - la façon de mesurer avant / après sur le PC.
- `taches/mesure_reponses_ia.py` : script de mesure (10 questions, mots, lignes de liste, secondes, comparaison
  avant / après). Bibliothèque standard seulement, il appelle ai-service directement.
- `backend/tests/test_suite7_reponses_courtes.py` : 7 tests (texte du correctif, même liste de mots dans le correctif
  et le script, détection des listes en français et en arabe, mesure et comparaison avec un faux service).
- Aucun fichier d'ai-service n'est modifié.

## Écarts entre la consigne et le code

1. **`generator.py` n'est pas dans le dépôt.** `.gitignore` exclut `ai-service/*` sauf le module de vision. Les lignes
   « avant » du correctif sont donc celles que le chef de projet a relevées, pas une copie du fichier. Le correctif
   donne la commande `grep` pour les retrouver et dit quoi faire si la forme diffère.
2. **La « recherche dans la base de la tâche 38 » n'existe pas dans le dépôt.** Aucune branche `suite6-*` n'a été
   poussée ; aucun code de recherche dans la base n'est appelé par « CADM IA » (le serveur ne fait que relayer
   `/ask` et `/ask/stream` vers ai-service). Rien n'a été codé pour ce point ; il sera à faire quand la suite 6 sera
   dans le dépôt.
3. Le serveur garde chaque réponse 10 minutes en cache (Redis, base 1, clés `assistant:v1:*`). Après le correctif,
   une question déjà posée peut encore afficher l'ancienne réponse longue pendant 10 minutes. Le correctif donne la
   commande pour vider ce cache.
4. `docker-compose.yml` met `LLM_MODEL=qwen2.5:3b` par défaut ; l'essai du chef de projet était avec `qwen2.5:7b`
   (réglé dans son `.env`, je suppose). La mesure doit être faite avec le même modèle avant et après.

## Points à faire valider

1. La liste des mots qui font une « question avec liste » (choix de l'application, à compléter si besoin).
2. 160 jetons pour l'arabe : à vérifier par la mesure ; si des réponses sont coupées, appliquer le correctif
   facultatif ou passer à 200 pour l'arabe.
3. Les 10 questions par défaut du script sont générales (rôle du PCO, phases, renforts…) ; le chef de projet peut
   donner les siennes avec `--questions`.

## À lancer sur le PC

Voir la section 3 de `patch_ai_service_reponses_courtes.md` : mesure avant, report du correctif, redémarrage
d'ai-service, mesure après, comparaison.

## Vérifications ici

- `pytest tests/test_suite7_reponses_courtes.py` : 7 réussis.
- `pytest tests/test_suite3_corrections.py tests/test_suite5_integration.py tests/test_suite7_reponses_courtes.py`
  (tests qui lisent `taches/`) : 24 réussis.
- CI GitHub : pas lancée, les jobs sont refusés par GitHub (paiement ou limite de dépenses du compte).
