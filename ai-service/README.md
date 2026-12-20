# ai-service — IA locale (RAG + Ollama)

Microservice FastAPI indépendant du backend. Il indexe les documents du dossier `doc-plan-ia/`
(à la racine du projet) dans PostgreSQL/pgvector et utilise Ollama pour générer des scénarios
de crise et répondre à des questions.

## Endpoints

| Méthode | Route | Rôle |
|---|---|---|
| `GET` | `/health` | état du service, de la base et des modèles Ollama |
| `POST` | `/scenarios` | génère un scénario (`theme`, `document_source`, `k`), stocké en `brouillon` |
| `GET` | `/scenarios` | liste paginée (`limit`, `offset`) |
| `GET` | `/scenarios/{id}` | scénario complet |
| `PATCH` | `/scenarios/{id}/statut` | validation humaine (`brouillon` / `valide`) |
| `POST` | `/ask` | question sur le corpus, avec les extraits utilisés |
| `GET` | `/documents` | documents uploadés du rôle, avec leur statut |
| `POST` | `/documents/upload` | enregistre un fichier et lance l'ingestion en tâche de fond |
| `GET` | `/documents/{id}/status` | statut `en_cours`/`pret`/`erreur`, erreur et 5 premiers chunks |
| `DELETE` | `/documents/{source}` | supprime le document et ses chunks |

Documentation interactive : http://localhost:8002/docs

L'upload renvoie immédiatement un `document_id` ; la conversion, le découpage et
les embeddings continuent en arrière-plan. Le frontend interroge ensuite
`/documents/{id}/status` et affiche la progression, l'aperçu des extraits ou
l'erreur lisible.

## Normalisation et synonymes

Le texte indexé (embeddings, plein texte, trigrammes) est normalisé par
`app/rag/arabic.py` : suppression du tatweel et des diacritiques, unification
`إأآ → ا` et `ى → ي`. Le texte original reste stocké pour l'affichage et le
contexte envoyé au LLM.

Les synonymes bilingues sont dans `config/synonyms.yaml`. Ils enrichissent les
chunks de mesure (intitulé officiel + variantes arabe/français) et élargissent
la question avant la recherche lexicale.

## Recherche hybride

La recherche combine trois listes classées : similarité vectorielle pgvector,
plein texte PostgreSQL (`tsvector` généré depuis `content_norm`) et trigrammes
`pg_trgm` (utiles pour l'arabe et les variantes orthographiques). Les listes
sont fusionnées par Reciprocal Rank Fusion (RRF), puis filtrées par
`MAX_DISTANCE` ou par leur rang RRF (`HYBRID_KEEP_TOP`).

Variables principales (voir `.env.example`) :

| Variable | Défaut | Rôle |
|---|---|---|
| `TOP_K` / `RETRIEVAL_K` | `8` | nombre d'extraits renvoyés (`TOP_K` prioritaire) |
| `MAX_DISTANCE` | `0.65` | seuil de distance cosinus |
| `HYBRID_ENABLED` | `true` | `false` = recherche vectorielle seule |
| `HYBRID_TRGM_THRESHOLD` | `0.30` | seuil de similarité trigramme |
| `HYBRID_RRF_K` | `60` | constante de lissage RRF |
| `HYBRID_WEIGHT_VECTOR/LEXICAL/TRIGRAM` | `1.0` | poids de chaque liste |
| `RETRIEVAL_CANDIDATES` | `40` | candidats par liste avant fusion |

La température du LLM est fixée à `0` pour les réponses documentaires.

## Commandes

```bash
docker compose up -d --build ai-service
docker compose run --rm --build ingest   # indexe doc-plan-ia/, relançable sans doublon
```

Formats acceptés : `.pdf`, `.docx`, `.txt`, `.md`. La ré-ingestion remplace les documents
modifiés et supprime les chunks des documents retirés du dossier.

Ollama doit être joignable depuis le conteneur (`OLLAMA_HOST`). Sur une machine où Ollama
tourne déjà, il doit écouter sur `0.0.0.0` : `OLLAMA_HOST=0.0.0.0 ollama serve`.

## Développement sans Docker

```bash
pip install -r requirements.txt
export DATABASE_URL=postgresql+psycopg://cadm:changer-moi@localhost:5433/cadm_ai
uvicorn app.main:app --reload --port 8002
```

Le schéma est créé automatiquement au démarrage (`migrations/001_init.sql`, idempotent).
Les variables sont documentées dans `.env.example`.

## Tests

Deux phases, décrites dans `docs/Tests Sprint5/PLAN_TEST_SPRINT5_IA.md` :

```bash
# Phase 1 : hors ligne (CI), sans Ollama ni PostgreSQL
python -m pytest -m "phase1 or non_regression" -v

# Phase 2 : recette sur le service réellement déployé
CADM_IA_URL=http://localhost:8002 python -m pytest -m phase2 -v
```

Les résultats du Sprint 5 sont consignés dans
`docs/Tests Sprint5/RAPPORT_TEST_SPRINT5_IA.md`.
