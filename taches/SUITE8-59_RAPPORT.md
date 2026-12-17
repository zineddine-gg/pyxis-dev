# Suite 8, tâche 59 : des modèles plus gros sur le serveur (carte de 24 Go)

Branche `suite8-59-modeles` (partie de `suite8-58-kit-serveur`). Aucun modèle téléchargé : le chef de projet choisit
et télécharge.

## Variables qui choisissent un modèle ou un matériel

| Fonction | Variable | Où elle est lue |
|---|---|---|
| Dictée : transcription, langue, repli | `DICTEE_MODELE_TURBO_DIR`, `DICTEE_MODELE_PRECIS_DIR`, `DICTEE_MODELE_DIR` | API (ce dépôt) |
| Dictée : matériel | `DICTEE_MATERIEL` (auto, cpu), `DICTEE_TYPE_CALCUL_GPU` (**nouveau**) | API |
| Dictée kabyle | `DICTEE_MODELE_KAB_DIR` (reste sur le processeur) | API |
| Traduction | `TRADUCTION_MODELE_DIR`, `TRADUCTION_MATERIEL` (**nouveau**) | API |
| Analyse des photos | `VISION_MODEL`, `VISION_KEEP_ALIVE` ; côté API `ANALYSE_PHOTO_URL` / `AI_SERVICE_URL` | `ai-service` |
| Conseiller | `CONSEIL_MODEL`, `CONSEIL_NUM_CTX`, `CONSEIL_KEEP_ALIVE` | `ai-service` |
| Assistant | `LLM_MODEL`, `EMBED_MODEL`, `EMBED_DIM`, `OLLAMA_HOST` | dépôt de l'équipe (connu ici par `docker-compose.yml` seulement) |

## Ce qui a changé dans ce dépôt

Écrit en dur avant, réglable maintenant, avec la valeur d'avant par défaut :

- `DICTEE_TYPE_CALCUL_GPU` (`int8_float16` par défaut ; `float16`, `int8`) : type de calcul de Whisper sur la carte,
  pour le chargement et pour l'essai de la carte (`dictee/gpu.py`, `dictee/service.py`).
- `TRADUCTION_MATERIEL` (`cpu` par défaut ; `cuda`) : NLLB sur la carte (int8_float16), avec retour sur le processeur si
  la carte ne se charge pas (`traduction/service.py`). Un NLLB 3.3B sur le processeur serait lent.
- `scripts/telecharger_modele_dictee.py` accepte `large-v3` (Whisper large-v3 complet) et donne la ligne `.env`.
- `scripts/preparer_modeles_langues.py traduction --nllb=SOURCE` : NLLB-200 distillé 1.3B, 1.3B ou 3.3B, chacun dans son
  dossier ; une source inconnue est refusée avant tout téléchargement.
- `scripts/mesurer_modeles.py` : mesure sur le serveur (temps du premier appel, des appels suivants, mémoire de la carte
  par nvidia-smi et, pour Ollama, part du modèle en mémoire vidéo). Un modèle absent est dit « absent », sans
  téléchargement.
- `scripts/verifier_serveur.py` affiche aussi le matériel de la traduction ; `.env.serveur.example` a les deux réglages.
- Guide : tableau « PC 6 Go / serveur 24 Go » dans le § 7 de `docs-projet/INSTALLATION_SERVEUR_FAC.md`, avec les
  commandes de mesure.

Le code du service IA de l'équipe (`ai-service`, assistant) n'est pas modifié : les noms de modèles y sont déjà des
variables. Le correctif utile (variable `VISION_NUM_CTX`) et ce qu'il faut vérifier dans le dépôt de l'équipe sont dans
`taches/patch_modeles_serveur.md`.

## Modèles proposés : vérifiés, mais pas mesurés

| Proposé | Vérifié sur | Taille indiquée | Licence |
|---|---|---|---|
| `qwen2.5:14b` (conseiller, et assistant à la place de `qwen2.5:3b`) | page Ollama du modèle | 9,0 Go | Apache 2.0 (le 3B, lui, est sous licence Qwen) |
| `qwen3-vl:8b-instruct` (photos) | page Ollama du modèle | 6,2 Go (5,0 + projecteur 1,2) | Apache 2.0 |
| Whisper `large-v3` (`Systran/faster-whisper-large-v3`) | liste de faster-whisper installée, page Hugging Face | - | MIT |
| `facebook/nllb-200-3.3B` (ou `nllb-200-distilled-1.3B`) | page Hugging Face | 3,3 milliards de paramètres | CC-BY-NC 4.0 |
| `bge-m3` gardé | page Hugging Face BAAI | dimension 1024 | MIT |

Plus gros, écartés du tableau : `qwen2.5:32b` (≈ 20 Go) et `qwen3-vl:30b-a3b-instruct` (≈ 21 Go) prendraient presque
toute la carte à eux seuls.

## Tests

`backend/tests/test_suite8_modeles.py` (24 tests) : défauts inchangés et valeur inconnue refusée ; Whisper chargé sur la
carte avec le type choisi, essai de la carte avec le même type ; traduction sur le processeur, sur la carte, et retour
sur le processeur ; `large-v3` accepté et connu de faster-whisper ; dossiers NLLB, source inconnue refusée ; mesure
avec un Ollama d'essai (temps, jetons/s, mémoire vidéo), modèle absent sans aucun appel, Ollama éteint, dossiers
absents, nvidia-smi absent ou lu, tableau Markdown ; tableau du guide (variables, licence sur chaque ligne, modèles
actuels = défauts du code, modèles proposés acceptés par les scripts) ; correctif écrit et non appliqué.

## Points à faire valider

1. **Licences** : NLLB est non commercial (CC-BY-NC 4.0), comme le 600M actuel ; `qwen2.5:3b` (actuel de l'assistant)
   est sous licence Qwen. Usage universitaire : à confirmer par le chef de projet.
2. **Mémoire** : tout ensemble approche 24 Go. À mesurer avec `scripts/mesurer_modeles.py` avant de tout garder.
3. **Qualité** : aucun gain mesuré. La dictée garde `whisper-small` pour reconnaître la langue (mesure déjà faite).
4. **`float16` pour Whisper** : proposé « à essayer », sans mesure.
5. **Correctif `VISION_NUM_CTX`** : à reporter par l'équipe du service IA si la mesure montre un besoin.
