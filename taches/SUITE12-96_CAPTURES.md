# Suite 12, tâche 96 : captures du guide

Toutes les captures du guide sont prises (EQ02-484). Il n'y a plus de cadre « Capture à venir ».

- `frontend/public/captures-guide/m1` à `m13` : écrans de l'agent, du PCO et du PCF, pris avec les comptes de ce module.
- `frontend/public/captures-guide/comptes` : président de l'APC, wali, secrétaire général, représentant, citoyen,
  ministre, cellule de veille, administrateur et page de connexion.

Règles pour refaire une capture : base de démonstration propre, interface en français, thème clair, largeur 1280,
format WebP, numéros de téléphone masqués, aucun mot de passe, aucune vraie photo. Le nom du fichier est celui de
`cap("…")` dans `frontend/src/presentation/guide/` ; `backend/tests/test_suite12_guide.py` vérifie qu'il n'en manque
aucune et qu'aucune n'est de trop.
