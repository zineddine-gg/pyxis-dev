# Suite 4, tâche 29 : sécurité

Branche : `suite4-29-securite`, partie de `suite3-24-integration`. Rien n'est poussé sur `main`. L'IA n'est pas
touchée ; les 13 modules et les 2 phases ne changent pas. Les nouveaux messages du serveur sont en français et en
arabe. Les valeurs par défaut des limites sont un **choix de l'application** (aucun texte ne les fixe).

## Ce qui est fait

1. **Jetons révoqués (version de jeton par compte).** Nouvelle colonne `utilisateurs.version_jeton` (`_ADDED_COLUMNS`,
   0 par défaut). Chaque jeton porte la version du compte (`ver`) ; le contrôle d'accès (`get_own_account`, donc
   toutes les routes et le flux temps réel) refuse en 401 un jeton dont la version n'est plus celle du compte :
   « Votre mot de passe a changé ou votre compte a été suspendu : reconnectez-vous. » (fr et ar). La version monte :
   - quand la personne change son mot de passe (`PATCH /api/auth/me/mot-de-passe`) : la réponse donne un nouveau
     jeton (200 au lieu de 204), que les écrans gardent au même endroit que l'ancien : la personne reste connectée
     sur l'appareil utilisé, ses autres sessions sont fermées ;
   - quand l'administrateur réinitialise le mot de passe (`PATCH /api/utilisateurs/{id}` avec `mot_de_passe`) ;
   - au bannissement d'un auteur de signalements : un jeton d'avant le bannissement reste refusé après la réactivation.
   Un flux temps réel ouvert avant le changement se ferme au tour suivant. Un jeton sans version (donné avant cette
   tâche) vaut la version 0 : il reste valable tant que rien ne change. La durée de 8 h est gardée.
2. **Limite d'usage de la dictée et de la traduction, par compte.** `POST /api/dictee` et `POST /api/traduction`
   comptent les demandes de chaque compte sur une fenêtre glissante ; au-delà, 429 « Trop de demandes en peu de
   temps. Réessayez dans N seconde(s). » (fr et ar). Réglable dans `.env` : `DICTEE_LIMITE_DEMANDES=40`,
   `TRADUCTION_LIMITE_DEMANDES=30`, `USAGE_FENETRE_MINUTES=1` ; `0` enlève la limite. La dictée en direct envoie un
   morceau à chaque silence : 40 par minute laisse de la marge à une personne qui parle sans arrêt.
3. **Profil Docker « production ».** Nouveau service `frontend-production` (profil `production`) :
   `frontend/Dockerfile.production` construit les écrans (`npm run build`) puis les sert avec nginx
   (`frontend/nginx.production.conf`) : `/api` transmis au serveur sans tampon (flux temps réel), retour à
   `index.html` pour les adresses des écrans, fichiers construits gardés un an par le navigateur. HSTS
   (`max-age=31536000; includeSubDomains`) est posé sur toutes les réponses, y compris les erreurs. Redis, la base et
   le serveur restent des services par défaut. Commande :
   `docker compose --profile production up -d --build db redis backend frontend-production`.
4. **Sauvegardes** : `INSTALLATION.md` § 5 donne un exemple de planification quotidienne (cron sous Linux,
   Planificateur de tâches sous Windows), la suppression des sauvegardes de plus de 30 jours et la copie hors de la
   machine (rsync ou robocopy). Présenté comme un exemple : rien n'est imposé ni ajouté au code.
5. **`JWT_SECRET` obligatoire et `/metrics` avec `METRICS_TOKEN`** : gardés tels quels, expliqués dans
   `INSTALLATION.md` § 10 (avec HTTPS et HSTS, les jetons et les limites). `AUDIT_SECURITE.md` : points 1, 5 et 8
   marqués faits, point 4 marqué gardé.

## Tests

- `backend/tests/test_suite4_securite.py` (11 tests) : durée de 8 h et version dans le jeton ; changement de son mot
  de passe (anciens jetons refusés avec le message fr et ar, nouveau jeton valable, connexion avec le nouveau mot de
  passe) ; mot de passe refusé sans effet sur la version ; réinitialisation par l'administrateur (et modification
  sans mot de passe sans effet) ; bannissement puis réactivation ; jeton sans version ; fermeture du flux temps
  réel ; fenêtre glissante par compte et par usage, 0 sans limite ; 429 sur la traduction (fr et ar, autre compte non
  touché) et sur la dictée ; réglages documentés dans `.env.example`.
- `backend/tests/test_suite4_securite_deploiement.py` (5 tests) : service `frontend-production` et profils ;
  Dockerfile (build puis nginx) ; HSTS dans chaque bloc nginx qui pose des en-têtes, `/api` sans tampon, retour à
  `index.html` ; exemple de sauvegarde (cron, 30 jours, rsync, robocopy, schtasks) ; explications de
  `INSTALLATION.md` § 10 ; écrans qui gardent le nouveau jeton.
- Tests mis à jour : `test_auth.py` (200 au lieu de 204 pour le changement de mot de passe),
  `test_notifications_flux.py` (la fonction d'état reçoit la version).

## Vérifications

- Configuration nginx essayée avec nginx 1.24 sur cette machine (écrans construits par `vite build`) : `nginx -t`
  sans erreur ; une adresse des écrans renvoie `index.html` avec HSTS ; un fichier de `assets/` est servi avec
  HSTS et `Cache-Control: public, immutable` ; `/api` sans serveur répond 502 avec HSTS. L'image Docker elle-même
  n'a pas pu être construite ici (pas de démon Docker) : à essayer sur le serveur.
- `npx tsc -b` sans erreur ; `npx oxlint` : seulement les 2 avertissements connus de `AssistantPage.tsx`.
- Suite complète (`pytest -n 6`) : 877 réussis, 6 ignorés, aucun échec.

## Points à faire valider

1. **Limites par défaut** (40 dictées et 30 traductions par minute et par compte) : choix de l'application, à ajuster
   à l'usage réel et à la puissance du serveur.
2. **Compteurs en mémoire du processus** : avec plusieurs processus du serveur (tâche 30), la limite vaut par
   processus. Un compteur partagé (Redis) est possible si une limite stricte est voulue.
3. **Changement de mot de passe** : la réponse passe de 204 à 200 avec le nouveau jeton. Un autre client de l'API qui
   attendait 204 devra lire la réponse.
4. **Désactivation simple d'un compte** par l'administrateur (sans changer le mot de passe) : déjà refusée à chaque
   requête tant que le compte est inactif ; elle ne change pas la version, donc un jeton encore dans ses 8 h redevient
   valable si le compte est réactivé. Le bannissement, lui, change la version. À confirmer.
5. **HTTPS** : le certificat n'est pas fourni (il dépend de l'établissement). HSTS n'a d'effet qu'en HTTPS.
6. **Flux temps réel** : après un changement de son mot de passe, le flux de la session en cours se ferme et se
   rouvre avec le nouveau jeton à la reprise suivante ; entre-temps, l'interrogation toutes les 10 secondes prend le
   relais.

## CI : déclenchement

La branche partait de `suite3-24-integration`, dont la CI ne suivait pas encore les branches `suite4-*`. Ajout de
`"suite4-*"` aux déclencheurs de `.github/workflows/ci.yml` (même ligne que les tâches 25 et 26), avec un test
(`test_suite4_securite.py::test_la_ci_suit_les_branches_de_la_suite_4`).

## Résultat final

CI au vert sur `03a5441` (exécution 49389518538) : docker success, charge success, frontend success, backend success, sauvegarde success. Branche poussée, pas de push sur `main`.
