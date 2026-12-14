# Tâche 7 de la suite : notifications en temps réel (branche `suite-7-temps-reel`)

## Ce qui est fait

Les notifications arrivent maintenant à l'écran dès leur création, par un flux Server-Sent Events. L'interrogation
toutes les 10 secondes reste en place : elle est suspendue tant que le flux est ouvert et reprend dès qu'il est coupé
(réseau, serveur redémarré, proxy qui ne laisse pas passer le flux).

### Serveur
- Nouvelle route `GET /api/notifications/flux` (`backend/app/modules/notifications/router.py`), réponse
  `text/event-stream` avec `Cache-Control: no-cache` et `X-Accel-Buffering: no`.
- Nouveau fichier `backend/app/modules/notifications/flux.py` : le générateur du flux.
  - À l'ouverture : `retry: 5000`, puis un événement `notifications` avec `{"non_lues", "dernier_id"}`.
  - Ensuite, un événement `notifications` à chaque changement du compteur ou d'une nouvelle notification, et une
    ligne de maintien (`: maintien`) toutes les 15 s quand rien ne change.
  - `event: fin` avec `raison` = `compte_inactif` (compte désactivé pendant le flux) ou `trop_de_flux`.
  - Fermeture après 5 min : le navigateur rouvre le flux et le jeton est vérifié de nouveau.
- Aucune table, aucune colonne, aucun événement de notification ajoutés.

### Droits
Les mêmes que pour lire ses notifications : le compte connecté, quel que soit son rôle (`get_own_account`). 401 sans
jeton, avec un jeton invalide ou pour un compte désactivé ; 409 au-delà de 5 flux ouverts par compte. Le flux ne parle
que des notifications du compte et ne transporte jamais leur texte : le texte reste lu par `GET /api/notifications`.
Ouvrir le flux n'est pas journalisé : c'est une lecture, comme `GET /api/notifications/compteur`, qui ne l'est pas non
plus (voir points à faire valider).

### Écrans
- Nouveau fichier `frontend/src/data/fluxNotifications.ts` : lecture du flux avec `fetch` (le jeton part dans l'en-tête
  `Authorization`, jamais dans l'adresse, ce qu'`EventSource` ne permet pas), découpage des événements, nouvel essai
  après 5 s puis de plus en plus espacé jusqu'à 1 min ; 2 min sur 409 ; aucun nouvel essai sur 401.
- `frontend/src/application/notifications.ts` (`useNotifications`) : ouvre le flux, relit le compteur et la liste à
  chaque événement (même alerte sonore et même rechargement des écrans qu'avant), suspend l'interrogation de 10 s
  tant que le flux est ouvert.
- Aucun texte affiché ajouté (pas de traduction à faire).

## Tests

- Nouveau : `backend/tests/test_notifications_flux.py` (7 tests, délais du flux raccourcis) :
  401 sans jeton et avec un jeton invalide ; seul le compteur du compte (les notifications d'un autre compte et les
  notifications lues ne comptent pas, le texte n'est pas envoyé, en-têtes du flux) ; un événement quand une
  notification arrive pendant le flux, et pas de répétition sans changement ; lignes de maintien ; fermeture quand le
  compte est désactivé, puis 401 à la réouverture ; 409 au-delà de la limite, sans toucher un autre compte ; place
  prise puis rendue.
- Front : `npx tsc -b --noEmit` sans erreur, `npm run lint` toujours 20 avertissements (aucun dans les fichiers
  touchés), `npm run build` réussi. Le découpage des événements (`lireEvenements`) a été essayé à la main avec Node
  (événement coupé entre deux morceaux, fins de ligne `\r\n`, ligne de maintien).
- Modifié : `backend/tests/test_comptes_sans_role.py` (le flux fait partie des routes ouvertes à un compte sans rôle,
  comme ses autres notifications) et `backend/tests/conftest.py` (délais du flux raccourcis dans tous les tests, pour
  que les tests qui balaient toutes les routes ne lisent pas un flux de 5 minutes).
- Suite complète : **659 passed, 4 skipped** (7 min).

## Choix de l'application (aucun texte ne règle ces points)

- Le serveur relit la base toutes les 2 s avec une session courte, au lieu d'un service de messages : une
  notification créée par n'importe quel processus (API, worker Celery) est vue, sans rien installer de plus.
- Le flux ne transporte que le nombre de non lues et le numéro de la dernière notification.
- Durée d'un flux : 5 min ; maintien : 15 s ; au plus 5 flux par compte et par processus du serveur.
- Délais de nouvel essai côté navigateur : 5 s à 1 min, 2 min sur 409.

## Points à faire valider

1. Ouvrir le flux n'est pas journalisé, comme la lecture du compteur aujourd'hui. Journaliser chaque ouverture
   ajouterait une ligne toutes les 5 min par onglet ouvert.
2. La limite de 5 flux est comptée par processus du serveur : avec plusieurs processus, un compte peut en ouvrir plus.
3. Un proxy devant l'API (nginx ou autre) doit laisser passer le flux sans le mettre en tampon et sans le couper avant
   5 min ; l'en-tête `X-Accel-Buffering: no` suffit pour nginx. Sinon l'application continue avec l'interrogation de
   10 s.
