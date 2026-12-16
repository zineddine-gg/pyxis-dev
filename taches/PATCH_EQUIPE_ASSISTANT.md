# Petit patch pour l'équipe : assistant (recherche dans les données) et conseiller

Ce qui touche au code de l'équipe tient en **trois fichiers modifiés** (et quelques lignes de `main.py`). Tout le reste
est en fichiers nouveaux, à copier tels quels. Les deux patchs ont été vérifiés avec `git apply --check` sur
`suite7-53-integration`.

## Fichiers du patch

| Fichier | Contenu |
|---|---|
| `taches/patch_equipe_assistant.diff` | `backend/app/modules/assistant_ia/service.py` (1 import, 2 points d'appel : 5 lignes, aucune retirée) ; `backend/app/modules/assistant_ia/schemas.py` (champs ajoutés, longueur minimale 3 → 1) ; `frontend/src/presentation/pages/citizen/AssistantPage.tsx` (affichage seulement : 45 lignes ajoutées, 5 changées) |
| `taches/patch_equipe_main.diff` | `backend/app/main.py` : routes `assistant_base_router` et `conseil_router`, boucle `boucle_conseils` de la file des conseils |

## Étapes

1. Partir d'une copie propre du code de l'équipe, à jour de `suite7-53-integration`.
2. Copier les fichiers nouveaux (aucun ne remplace un fichier existant) :
   - `backend/app/modules/assistant_ia/base/` (tout le dossier, avec `vocabulaire.json`) ;
   - `backend/app/modules/conseil_ia/` (tout le dossier, avec `articles.json`) ;
   - `frontend/src/data/assistantBaseApi.ts` ;
   - `frontend/src/presentation/components/assistant/` (tout le dossier) ;
   - `frontend/src/presentation/pro/ConseilsIA.tsx` et les textes `frontend/src/application/i18n/suite6.ts`,
     `suite6Conseil.ts` ;
   - côté service d'IA : `ai-service/app/conseil/`, `ai-service/app/api/conseil.py`.
3. Appliquer les patchs :
   ```bash
   git apply taches/patch_equipe_assistant.diff
   git apply taches/patch_equipe_main.diff
   ```
4. Reporter à la main les petites lignes hors patch (elles sont dans la branche `suite6-48-integration`) :
   - `backend/app/core/messages_ar.py` : les messages arabes de l'assistant et du conseiller ;
   - `backend/app/core/config.py` : les réglages `CONSEIL_*` ;
   - `backend/app/core/database.py` : `VERROU_CONSEILS` et les colonnes `conseil_calculs` et `conseil_anomalies` dans
     `_ADDED_COLUMNS` ;
   - `backend/app/tasks.py` et `backend/app/worker.py` : la boucle et la tâche `cadm.traiter_conseils` ;
   - `frontend/src/application/i18n/index.ts` : les deux imports `S6` et `CIA` ;
   - la place du panneau `ConseilsIA` dans les pages (console du plan, évacuations, tableau de situation, rédaction,
     rapports) : quelques lignes par page, déjà dans la branche.
5. Dans le `main.py` du service d'IA (pas dans ce dépôt), ajouter :
   ```python
   from app.api.conseil import router as conseil_router
   app.include_router(conseil_router)
   ```
6. Laisser `CONSEIL_IA_ACTIVE=false` au premier démarrage : la recherche dans les données, le dossier et les règles
   marchent sans IA. Allumer ensuite, une fois le modèle téléchargé (`ollama pull qwen2.5:7b`).
7. Vérifier :
   ```bash
   cd backend && pytest -q tests/test_suite6_*.py tests/test_assistant_ia.py tests/test_lint_suite11.py
   cd ../ai-service && pytest -q tests
   cd ../frontend && npx tsc -b --noEmit && npm run lint && npm run build
   ```
   Puis les tests à l'écran des thèmes 10 et 11 (`tests-ecran/README.md`).

## Ce que le patch ne change pas

- Le RAG de l'équipe, `assistantApi.ts` et le routeur de l'assistant : inchangés.
- Une question sur un texte suit le même chemin qu'avant.
- Aucune migration Alembic : les tables nouvelles sont créées au démarrage, les colonnes passent par `_ADDED_COLUMNS`.
