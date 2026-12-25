# Textes de l'assistant

L'assistant répond à partir de ces fichiers (`app/rag/textes_cadm.py`). Une ligne = `[référence] texte`.

| Fichier | Contenu | Source |
| --- | --- | --- |
| `Decret_19-59`, `Loi_24-04`, `Loi_25-11` | les textes officiels, un numéro d'article sur chaque ligne | Journal officiel ; mêmes fichiers que `backend/app/modules/assistant_ia/textes_officiels/` |
| `Guide_modules`, `Guide_comptes` | le guide de l'application, étape par étape | `frontend/src/presentation/guide/` |
| `Consignes_citoyens` | les consignes par catastrophe et les numéros utiles | `backend/app/seed.py`, `frontend/src/data/mock/consigne.ts`, page « Numéros utiles » |

`_ar` = la version arabe, lue pour une question en arabe. La loi 25-11 n'a pas encore de texte arabe.

## Changer un texte

- **Guide, consignes, numéros** : les changer dans l'application, puis `cd backend && python scripts/textes_assistant.py --ecrire`.
  Le test `backend/tests/test_textes_assistant.py` échoue si on l'oublie.
- **Loi** : changer les deux copies (ici et dans `textes_officiels/`).
- **Autre texte** : ajouter son nom dans `FICHIERS` et `NOMS` (`textes_cadm.py`).

Au lancement, le service calcule les vecteurs des textes nouveaux et les garde dans `index/` (hors du dépôt). Pendant ce
temps, l'assistant cherche dans la base, comme avant. `GET /health` donne l'état : `"textes": "prêt"`.

## Réglages (`.env` du service)

- `LLM_NUM_CTX` : 8192 par défaut ; 4096 sur une carte de 6 Go (l'assistant lit alors deux fois moins de texte).
- `TEXTES_RECHERCHE=false` : revient à la recherche dans la base.

Les documents déposés par un compte restent lus en plus de ces textes. Les scénarios, les actions et les comptes rendus
gardent la recherche dans la base.
