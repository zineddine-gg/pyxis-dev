# Correctif à reporter dans le service IA de l'équipe (suite 8, tâche 59)

Ce fichier n'est **pas appliqué** : le code du service IA de l'équipe (assistant, `ai-service`) n'est pas modifié par
la suite 8. Il dit ce qu'il faut régler, et ce qu'il serait utile d'y changer, pour le serveur à carte de 24 Go.

## 1. Ce qui se règle déjà sans toucher au code

| Variable | Lue par | Défaut | Sur le serveur |
|---|---|---|---|
| `OLLAMA_HOST` | conseiller, vision, assistant | `http://localhost:11434` | `http://127.0.0.1:11434` |
| `CONSEIL_MODEL` | `ai-service/app/conseil/config.py` | `qwen2.5:7b` | modèle choisi (ex. `qwen2.5:14b`) |
| `CONSEIL_NUM_CTX` | `ai-service/app/conseil/config.py` | `8192` | inchangé, ou plus si le modèle le permet |
| `CONSEIL_KEEP_ALIVE` | `ai-service/app/conseil/config.py` | `5m` | plus long si la mémoire le permet |
| `VISION_MODEL` | `ai-service/app/vision/config.py` | `qwen3-vl:4b-instruct` | modèle choisi (ex. `qwen3-vl:8b-instruct`) |
| `VISION_KEEP_ALIVE` | `ai-service/app/vision/config.py` | `30s` (choisi pour une carte de 6 Go) | plus long (ex. `10m`) si la mémoire le permet |
| `VISION_COTE_MAX` | `ai-service/app/vision/config.py` | `1024` | inchangé |
| `LLM_MODEL` | assistant (dépôt de l'équipe, d'après `docker-compose.yml`) | `qwen2.5:3b` | modèle choisi (ex. le même que `CONSEIL_MODEL`) |
| `EMBED_MODEL`, `EMBED_DIM` | assistant (dépôt de l'équipe, d'après `docker-compose.yml`) | `bge-m3`, `1024` | inchangés |

Côté API (ce dépôt), seule l'adresse du service compte : `AI_SERVICE_URL`, et les adresses séparées
`ANALYSE_PHOTO_URL`, `PROPOSITION_IA_URL`, `CONSEIL_IA_URL` si un service tourne ailleurs.

## 2. Dans le dépôt de l'équipe (assistant), à vérifier

Le code de l'assistant n'est pas dans ce dépôt : seules ses variables sont connues (`docker-compose.yml`). À vérifier
dans le dépôt de l'équipe :

1. `LLM_MODEL` et `EMBED_MODEL` sont bien lus dans l'environnement, sans nom de modèle écrit en dur ailleurs (appels
   à Ollama, scripts d'indexation, tests). Si un nom est écrit en dur, le remplacer par la variable, avec la valeur
   actuelle par défaut.
2. `EMBED_DIM` doit correspondre au modèle des vecteurs (1024 pour `bge-m3`). Changer de modèle des vecteurs oblige à
   refaire l'indexation (outil `ingest` du profil `ia-outils`) : les anciens vecteurs ne servent plus.
3. Si l'assistant envoie un contexte (`num_ctx`) fixe, en faire une variable, comme `CONSEIL_NUM_CTX`.

## 3. Dans `ai-service` (vision) : taille du contexte

Le conseiller envoie `num_ctx` (`CONSEIL_NUM_CTX`) ; l'analyse des photos n'en envoie pas, Ollama prend donc sa valeur
par défaut. Avec un modèle de vision plus gros ou des images plus grandes, une variable permettrait de la régler sans
toucher au code. Correctif proposé (valeur par défaut : rien d'envoyé, comme aujourd'hui) :

```diff
--- a/ai-service/app/vision/config.py
+++ b/ai-service/app/vision/config.py
@@
 - VISION_TAILLE_MAX_MO : taille maximale du fichier reçu, en Mo (défaut 10).
+- VISION_NUM_CTX : taille du contexte donnée au modèle (défaut : non envoyée, valeur d'Ollama).
 """
@@ class ReglagesVision:
     pixels_max: int = PIXELS_MAX
+    num_ctx: int | None = None
@@ def lire_reglages(env: Mapping[str, str] | None = None) -> ReglagesVision:
+    brut_ctx = (env.get("VISION_NUM_CTX") or "").strip()
     return ReglagesVision(
@@
         taille_max_octets=int(_nombre(env, "VISION_TAILLE_MAX_MO", DEFAUT_TAILLE_MAX_MO) * 1024 * 1024),
+        num_ctx=int(_nombre(env, "VISION_NUM_CTX", 1)) if brut_ctx else None,
     )
--- a/ai-service/app/vision/client.py
+++ b/ai-service/app/vision/client.py
@@
         self._keep_alive = reglages.keep_alive
+        self._options = {"temperature": 0} | ({"num_ctx": reglages.num_ctx} if reglages.num_ctx else {})
@@ def decrire(self, image_jpeg: bytes) -> str:
-                options={"temperature": 0},
+                options=self._options,
```

Test à ajouter avec : sans `VISION_NUM_CTX`, les options envoyées restent `{"temperature": 0}` ; avec
`VISION_NUM_CTX=8192`, elles contiennent `num_ctx: 8192` ; une valeur négative ou non numérique arrête le démarrage
(comme les autres réglages).

Gain non mesuré : à décider après `scripts/mesurer_modeles.py` sur le serveur.
