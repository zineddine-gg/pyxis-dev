# Tâche 101 : la position cachée dans les photos

Branche `suite13-101-photos-sans-position`, partie de `main` (`0d01fb1`). `main` n'est pas touché. Loi 25-11.

## Ce qui change

- Toute photo de signalement est **réécrite par le serveur avant d'être rangée** : position GPS, heure, marque et modèle du
  téléphone, commentaires, vignette et images ajoutées à la suite sont retirés. Rien de tout cela ne touche le disque.
- La photo **reste à l'endroit** : l'orientation notée par le téléphone est d'abord appliquée à l'image.
- Même règle pour les **scans du plan envoyés en image** (plan signé, délibération, arrêtés, visa), souvent pris au
  téléphone. Un PDF est gardé tel quel.
- Une photo abîmée ne peut pas être nettoyée : elle est refusée, avec un message en français et en arabe. Le citoyen peut
  envoyer son signalement sans photo.
- Le code est dans un seul fichier : `backend/app/core/photos.py`. Aucun nouveau paquet (Pillow est déjà là).

## Tests

- Nouveau : `tests/test_suite13_photos.py` (11 tests) : JPEG, PNG et WebP, quatre orientations, photo double, photo abîmée,
  signalement complet par l'API, fichier relu sur le disque.
- Lancés avec les 14 fichiers voisins : **240 réussis, 0 échec**. L'analyse des photos y est testée de bout en bout, avec le
  faux service d'IA des tests. Pas essayé avec le vrai modèle, absent d'ici.
  Puis les tests de l'écran des photos (`test_suite5_tests_ecran.py`, `test_suite5_vision_ci.py` : 13 réussis) : le faux modèle
  de vision reconnaissait ses dessins à un texte caché, que le serveur retire maintenant ; il les reconnaît à leur largeur.
- L'image de test commune (`tests/conftest.py`) était abîmée sans que rien ne le voie : remplacée par une vraie.

## Points à valider

1. **Photos déjà reçues** : celles qui sont sur la station gardent leur position cachée jusqu'à leur effacement prévu. Je
   n'y ai pas touché. Dis-moi si tu veux un petit script à lancer une fois pour les nettoyer aussi.
2. **Limites choisies par l'application** : 60 millions de pixels au plus ; qualité 92 pour les JPEG.
3. **Fichiers donnés à l'assistant** : pas touchés, comme demandé.

## Fichiers partagés modifiés

`backend/app/core/messages_ar.py` (à la fin), `backend/tests/conftest.py` (l'image de test).
