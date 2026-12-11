# Consignes pour coder dans ce dépôt (à lire avant chaque tâche)

Application CADM / ORSEC : gestion des plans ORSEC (décret 19-59, loi 24-04) pour une wilaya et ses communes.
Backend FastAPI + SQLAlchemy (`backend/app/modules/<module>/`), frontend React + TypeScript + Vite (`frontend/src`).

## Git
- Partir de `main`. **Une branche par tâche** (`lot-L3`, `lot-L4`…). Ne jamais pousser sur `main`, jamais de force push.
- Commits courts en français : `L3 : mise en alerte par l'autorité`.

## Règles du projet (ne pas renégocier)
- **13 modules** et **2 phases** : libellés « urgence » puis « relèvement », codes `urgence` / `rehabilitation`.
- Types de catastrophe C1 à C10 (`backend/app/seed.py`) : ne pas en ajouter.
- **Aucune donnée inventée** : zones, abris, consignes, numéros viennent des documents des autorités, pas du code.
- **Pas d'Alembic** : nouvelles tables créées au démarrage (`create_all`) ; nouvelles colonnes dans `_ADDED_COLUMNS` de `backend/app/core/database.py`.
- Nouveaux événements de notification (`Evenement`, `backend/app/modules/notifications/service.py`) : **ajoutés à la fin** de l'énumération.
- Chaque action est **journalisée** (`journal`) et porte le marqueur d'exercice du plan quand il y en a un.
- **Droits contrôlés côté serveur** (rôle + territoire), 403 / 404 / 409 explicites. Personnes = comptes existants.
- Écrans : **jamais de texte libre seul** ; motifs prédéfinis (puces) + précision dictée (`PhrasesRapides`). Pas de listes ni de chiffres à l'arrivée sur un accueil.
- **Textes en français ET en arabe** (`frontend/src/application/i18n/*.ts`).
- Ne pas toucher à l'IA (`backend/app/modules/assistant_ia`, rag, AssistantPage). Les parties « IA » d'une tâche sont pour le pôle IA : ne pas les coder.
- Ce qui ne vient pas d'un texte de loi est un **choix de l'application** : l'écrire comme tel dans les commentaires (« choix de l'application, OC-… »), jamais « la loi dit ».

## Avant de pousser
- Tests ciblés : `cd backend && python -m pytest -q tests/<fichiers de la tâche et voisins>` (la CI lance la suite complète).
- Front : `cd frontend && npx tsc -b --noEmit && npm run lint`.
- Mots de passe : seulement par variables d'environnement (`.env.example`), jamais en clair.

## Rapport à la fin
Dans la description du dernier commit ou un fichier `taches/<lot>_RAPPORT.md` : routes ajoutées, tables/colonnes, événements,
écrans, tests (fichiers et résultats), choix faits et points à faire valider.
