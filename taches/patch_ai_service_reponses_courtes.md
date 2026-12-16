# Correctif à reporter à la main : réponses courtes de « CADM IA » (suite 7, tâche 52)

Fichier concerné : `ai-service/app/llm/generator.py` (code de l'équipe IA).

**Ce fichier n'est pas dans le dépôt `pyxis-dev`** : `.gitignore` exclut tout `ai-service/` sauf le module de vision.
Je n'ai donc pas pu le lire. Les lignes « avant » ci-dessous sont celles que le chef de projet a relevées
(consigne du système avec « Rédige une réponse claire, structurée (avec des points si utile) » et `num_predict=320`).
Avant de reporter, retrouve-les sur le PC :

```bash
grep -n "structurée\|num_predict\|QA_SYSTEM_PROMPT" ai-service/app/llm/generator.py
```

Si une ligne n'est pas écrite exactement comme ci-dessous (guillemets, numéro de la règle, `num_predict=320` ou
`"num_predict": 320`), garde la forme du fichier et change seulement le contenu indiqué.

## 1. Règle 5 du `QA_SYSTEM_PROMPT`

Avant (la règle 5, telle que relevée) :

```text
5. Rédige une réponse claire, structurée (avec des points si utile).
```

Après :

```text
5. Réponds en 2 ou 3 phrases courtes. Une liste seulement si la question demande une liste, 6 lignes au plus. Pas d'introduction ni de conclusion.
```

Les autres règles du `QA_SYSTEM_PROMPT` ne changent pas (en particulier celles qui demandent de s'appuyer seulement
sur les documents et de répondre dans la langue de la question). Si une autre règle parle aussi de longueur ou de
« points », dis-le-moi : il ne faut pas deux règles qui se contredisent.

## 2. `num_predict` : 160 sans liste, 320 avec liste

En haut de `generator.py`, après les imports, ajoute :

```python
# Suite 7, tâche 52 : une question qui demande une liste garde 320 jetons, les autres 160.
MOTS_LISTE = (
    "liste", "énumère", "enumere", "étapes", "etapes", "quels sont", "quelles sont", "lesquels", "lesquelles",
    "قائمة", "ما هي", "ماهي", "خطوات", "مراحل", "اذكر",
)


def demande_une_liste(question: str) -> bool:
    q = " ".join(question.lower().split())
    return any(mot in q for mot in MOTS_LISTE)
```

Puis, dans la fonction qui répond aux questions (celle qui utilise `QA_SYSTEM_PROMPT`, appelée par `/ask` et
`/ask/stream`) :

Avant :

```python
num_predict=320
```

(ou `"num_predict": 320` dans le dictionnaire `options` envoyé à Ollama)

Après :

```python
num_predict=320 if demande_une_liste(question) else 160
```

(ou `"num_predict": 320 if demande_une_liste(question) else 160`)

`question` est la variable qui porte la question de l'utilisateur dans cette fonction : si elle s'appelle autrement
(`query`, `user_question`…), mets ce nom-là.

Ne change pas le `num_predict` des autres fonctions (par exemple celle de la route `/actions`, « Mesures proposées
par l'IA ») : seule la réponse aux questions est visée.

Pourquoi cette détection : elle ne coûte rien (pas d'appel au modèle), elle se lit en une ligne, et une erreur est
sans danger. Une question prise à tort pour une liste garde seulement l'ancien budget de 320 jetons. Les mots sont
choisis par l'application, en français et en arabe ; on peut en ajouter dans `MOTS_LISTE` sans rien changer d'autre.

### Réponse coupée au milieu d'une phrase (facultatif)

Avec 160 jetons, une réponse en arabe (plus de jetons par mot qu'en français) peut être coupée. Ollama le signale par
`done_reason == "length"`. Si la mesure ci-dessous montre des réponses coupées, ajoute après la génération :

```python
if reponse_ollama.get("done_reason") == "length":
    fin = max(texte.rfind(c) for c in ".!?؟")
    if fin > 0:
        texte = texte[: fin + 1]
```

(adapter `reponse_ollama` et `texte` aux noms du fichier ; en flux, ne le faire que sur le texte final).

## 3. Mesurer avant / après sur le PC

Le script `taches/mesure_reponses_ia.py` (dans le dépôt, bibliothèque standard seulement) pose 10 questions au
service IA et note pour chacune le nombre de mots, les lignes de liste et le temps d'attente. 7 questions ne
demandent pas de liste, 3 en demandent une.

1. Service IA lancé avec le modèle habituel (`LLM_MODEL=qwen2.5:7b` dans `.env`) :
   `docker compose --profile ia up -d`.
2. Vider le cache des réponses du serveur (10 minutes de cache, sinon la mesure « après » relit les anciennes
   réponses) :
   `docker compose exec redis sh -c "redis-cli -n 1 --scan --pattern 'assistant:v1:*' | xargs -r redis-cli -n 1 del"`.
   Le script appelle ai-service directement, sans passer par ce cache ; ce vidage sert pour l'essai à l'écran.
3. Mesure avant :
   `python taches/mesure_reponses_ia.py --url http://localhost:8004 --sortie avant.json`
   (une première question « à vide » peut être plus lente : le modèle se charge sur la carte graphique ; relancer si
   la première ligne est nettement plus longue que les autres).
4. Reporter les changements 1 et 2, puis `docker compose --profile ia restart ai-service`.
5. Mesure après : même commande avec `--sortie apres.json`.
6. Comparer : `python taches/mesure_reponses_ia.py --comparer avant.json apres.json`.

Ce qu'on attend (à vérifier, pas un résultat mesuré) : sans liste, environ 40 à 70 mots par réponse ; avec liste,
6 lignes au plus ; le temps baisse à peu près comme le nombre de jetons écrits, donc de moitié environ pour les
questions sans liste. Le temps de recherche dans les documents ne change pas.

Pour l'arabe, refaire la mesure avec `--questions questions_ar.txt` (10 questions en arabe, une par ligne) et
regarder si des réponses finissent au milieu d'une phrase (voir le correctif facultatif).
