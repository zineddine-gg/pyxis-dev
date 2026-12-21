# Audit de sécurité de l'API CADM (suite 3, tâche 21)

Audit fait le 14/12/2026 sur la branche `suite3-21-securite` (partie de la base de la suite 3). Chaque correction a son
test dans `backend/tests/test_suite3_securite.py` (33 tests). Les limites chiffrées qui ne viennent d'aucun texte sont
des **choix de l'application**, à faire valider (fin du document).

## 1. Routes : connexion et rôle

**Méthode.** Le test parcourt les 310 routes de l'application (y compris celles hors du schéma OpenAPI, comme
`/metrics`) et lit, pour chacune, le contrôle d'accès déclaré dans ses dépendances :

| Contrôle | Routes | Ce qui est vérifié automatiquement |
|---|---|---|
| Permission du rôle (`require_permission`) | 200 | sans jeton ou jeton faux : 401 ; compte sans la permission : 403 |
| Permission ou désignation prévue de directeur | 27 | idem |
| Tout compte qui a un rôle (`get_current_user`) | 67 | liste relue, une raison par route ; contrôle fin dans le service |
| Tout compte, même sans rôle (son profil) | 6 | liste relue |
| Administrateur ou jeton du collecteur (`/metrics`) | 1 | 401 / 403 / 200 |
| Aucun contrôle | 9 | doivent être exactement les 8 routes publiques listées + le flux |

- **Routes publiques voulues** (sans compte) : inscription, connexion, santé, situation publique, liste des
  communes, information inondation, zones interdites publiques, risques de ma commune (`tests/test_access.py`).
- **Flux des notifications** : la route lit et vérifie elle-même le jeton (en-tête `Authorization`) ; elle répond 401
  sans jeton ou avec un jeton faux.
- **Jetons faux** : pour chacune des 302 routes protégées, sont refusés (401) : aucun jeton, un jeton illisible,
  expiré, signé avec un autre secret, non signé (`alg: none`), d'un compte inconnu, sans identifiant de compte.
- **Matrice des rôles** : citoyen, agent de module, responsable de module, président de l'APC et administrateur ;
  chaque route réservée à des permissions que le compte n'a pas répond 403 (plus de 500 cas).
- **Balayage d'un citoyen** : chaque route est appelée par un citoyen avec un corps de requête valide, construit à
  partir du schéma. Les routes qu'il atteint (réponse autre que 401, 403 ou 404) doivent toutes être dans une liste
  relue (`CITOYEN_ATTEINTES` : son profil, ses notifications, ses signalements, les listes de référence, la situation
  filtrée par le service, les outils de saisie). L'assistant IA (hors du champ, non modifié) et la traduction (qui
  chargerait un modèle) ne sont pas appelés par ce balayage ; ils restent couverts par les tests 401.

**Constat corrigé.** `/metrics` était ouvert sans connexion : le nombre de requêtes et les durées de chaque route
révélaient l'activité de la plateforme (plans en cours, suivi en direct). Il est maintenant réservé à l'administrateur
connecté, ou à un collecteur (Prometheus) qui présente `METRICS_TOKEN` (`Authorization: Bearer …`).

## 2. Injections

- **SQL** : les requêtes passent par SQLAlchemy avec des paramètres liés. Le test analyse tout le code du serveur :
  les seuls SQL écrits à la main avec une f-string sont `ALTER TABLE` (noms de colonnes fixes de `_ADDED_COLUMNS`) et
  `CREATE DATABASE` (nom de la base lu dans la configuration du serveur). Aucune valeur venant d'une requête.
- **Chemins de fichiers** : les fichiers déposés sont enregistrés sous un nom tiré au hasard (UUID) ; le nom envoyé par
  le navigateur n'est jamais utilisé comme chemin. À la lecture, le chemin est résolu et doit rester dans son dossier
  (`../`, chemin absolu, `..\` et `sous/../../` refusés : test).

## 3. Envois de fichiers

| Envoi | Types | Taille | Nom et chemin | Accès |
|---|---|---|---|---|
| Photo d'un signalement | JPEG, PNG, WebP : type annoncé **et** premiers octets | 5 Mo (`MAX_PHOTO_MB`) | UUID, dossier `uploads` | mêmes droits que le signalement |
| Scan signé du plan / visa | PDF, JPEG, PNG : type annoncé et premiers octets | 10 Mo (`MAX_SCAN_MB`) | UUID, dossier `uploads/plans_orsec` | dépôt par l'autorité ; lecture avec les droits du plan |
| Import CSV d'une fiche | CSV (décodé, lu en texte) | 512 Ko | non enregistré | PCF de la fiche |
| Dictée | son, décodé par le serveur | 5 Mo, 60 s | non enregistré | compte connecté |

**Constat corrigé.** La photo d'un signalement n'était contrôlée que par le type annoncé par le navigateur : un fichier
quelconque renommé en `.png` était accepté. Les premiers octets doivent maintenant correspondre (JPEG `FF D8 FF`, PNG,
WebP `RIFF….WEBP`), comme pour les scans.

## 4. Jetons et secret

- Durée : 8 heures (`ACCESS_TOKEN_MINUTES=480`), vérifiée par test ; algorithme HS256 seul (un jeton `alg: none` est
  refusé).
- Le secret est lu dans l'environnement (`JWT_SECRET`, ou `SECRET_KEY` dans Docker Compose).

**Constat corrigé.** Sans `JWT_SECRET`, le serveur démarrait avec un secret écrit dans le code
(`change-moi-en-production-avec-une-valeur-longue`) : n'importe qui pouvait fabriquer un jeton administrateur. Le
serveur **refuse maintenant de démarrer** avec une valeur d'exemple (celles du code, de `backend/.env.example` et de
`.env.example`) ou un secret de moins de 32 caractères (HS256 : clé d'au moins 256 bits, RFC 7518, section 3.2). Sur
un poste de développement seulement, `JWT_SECRET_FAIBLE_AUTORISE=true` laisse démarrer avec un avertissement.
Générer un secret : `python -c "import secrets; print(secrets.token_hex(32))"`.

## 5. Tentatives de connexion

**Constat corrigé.** Aucune limite : un mot de passe pouvait être essayé sans fin. Maintenant (choix de
l'application, réglable) :

- 5 échecs pour une même adresse e-mail en 15 minutes : réponse 429 (message en français et en arabe) jusqu'à la fin
  de la fenêtre, même avec le bon mot de passe ;
- 20 échecs depuis une même adresse IP en 15 minutes : 429 ;
- une connexion réussie efface les échecs de son adresse e-mail.

Les compteurs sont gardés en mémoire du processus (un compteur par instance de l'API). Une adresse inconnue coûte le
même calcul bcrypt qu'un mauvais mot de passe : la durée de la réponse ne révèle plus quelles adresses ont un compte.

## 6. CORS

Seules les origines de `CORS_ORIGINS` reçoivent l'en-tête `Access-Control-Allow-Origin` (test avec une origine
étrangère, requête simple et requête préalable). Pas de `Access-Control-Allow-Credentials` : le jeton voyage dans
l'en-tête `Authorization`, pas dans un cookie. En production, `CORS_ORIGINS` doit contenir l'adresse réelle des écrans.

## 7. En-têtes de sécurité

**Constat corrigé.** Aucun en-tête de sécurité. Chaque réponse porte maintenant `X-Content-Type-Options: nosniff`,
`X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cross-Origin-Opener-Policy: same-origin`,
`Permissions-Policy` et, hors des pages de documentation (`/docs`, `/redoc`, qui chargent leurs scripts),
`Content-Security-Policy: default-src 'none'; frame-ancestors 'none'…`. `Strict-Transport-Security` est ajouté quand
`HSTS=true` (API servie en HTTPS).

## 8. Dépendances

| Outil | Date | Résultat |
|---|---|---|
| `pip-audit` (requirements.txt, requirements-deploy.txt, requirements-dictee.txt, requirements-dictee-gpu.txt, environnement installé) | 14/12/2026 | aucune vulnérabilité connue |
| `npm audit` (frontend) | 14/12/2026 | 1 élevée : react-router 8.4.0 (GHSA-2rq8-3rm6-2w8f, GHSA-qhgm-jj2j-75wj) |

- **Corrigé** : `npm audit fix` passe react-router à 8.5.4 dans `package-lock.json` (sans changer `package.json`) ;
  `npm audit` : 0 vulnérabilité. Un test vérifie que le verrou n'a plus une version touchée.
- **Reste** : rien de connu à cette date. Les fichiers `requirements*.txt` donnent des versions minimales (`>=`) :
  l'audit vaut pour les versions installées ce jour ; à relancer avant chaque mise en service.

## 9. Journaux

**Constats corrigés.**

- Deux messages du serveur écrivaient une adresse e-mail : la reprise des désignations (`bascule.py`) et la migration
  OC-04 (`migrations.py`). Ils donnent maintenant le numéro du compte. Le rapport de migration rendu à
  l'administrateur garde l'adresse.
- Le journal d'accès d'uvicorn écrit l'adresse de chaque requête, paramètres compris : la position GPS
  (`/api/suivi/agents-proches?latitude=…&longitude=…`) et les recherches (`q=` sur les comptes) y apparaissaient en
  clair. Ces valeurs sont maintenant masquées (`latitude=***`), ainsi que `lat`, `lon`, `lng`, `email`,
  `telephone`, `token`, `access_token`, `mot_de_passe`.
- Un test analyse tout le code du serveur : aucun appel au journal ne reçoit un e-mail, un téléphone, un nom, une
  position ou un mot de passe.
- Suite 4, tâche 26 : le journal métier non plus ne garde aucune adresse électronique (loi 25-11 (texte consolidé), art. 9) ; le compte
  y est désigné par son identifiant. `journaliser` retire toute adresse des détails et un test analyse tous ses
  appels.

Le journal métier (table `journal`, ajout seul) garde l'auteur de chaque action, comme demandé par les règles de
l'application ; il n'est lisible qu'avec la permission correspondante.

## 10. Points à faire valider

1. **Durée des jetons** (8 h) et **pas de révocation** : un jeton reste valable jusqu'à sa fin après un changement de
   mot de passe (la désactivation d'un compte, elle, est vérifiée à chaque requête). Une liste de révocation ou des
   jetons plus courts avec renouvellement : à décider.
   **[Fait, suite 4, tâche 29]** Version de jeton par compte : un changement ou une réinitialisation du mot de passe
   et un bannissement rendent invalides les jetons déjà donnés ; la durée de 8 h est gardée.
2. **Limite des connexions** (5 par e-mail, 20 par IP, 15 min) : un tiers peut bloquer un compte 15 minutes en
   échouant exprès 5 fois. Derrière un proxy, l'IP vue est celle du proxy (lire `X-Forwarded-For` seulement d'un proxy
   de confiance) ; avec plusieurs instances de l'API, un compteur partagé (Redis) serait nécessaire.
3. **Secret obligatoire** : le serveur ne démarre plus sans un vrai `JWT_SECRET` ; les postes de développement doivent
   en mettre un dans `backend/.env` (ou `JWT_SECRET_FAIBLE_AUTORISE=true`).
4. **`/metrics`** : réservé à l'administrateur ou à `METRICS_TOKEN` ; le collecteur doit être configuré avec ce jeton.
   **[Suite 4, tâche 29]** Gardé, ainsi que le secret obligatoire (point 3) ; expliqué dans `INSTALLATION.md` § 11 (§ 10 au moment de la tâche 29).
5. **Traduction et dictée** ouvertes à tout compte connecté (citoyen compris) : chaque appel consomme du calcul du
   serveur ; une limite par compte est à décider.
   **[Fait, suite 4, tâche 29]** Limite par compte réglable (`DICTEE_LIMITE_DEMANDES`, `TRADUCTION_LIMITE_DEMANDES`,
   `USAGE_FENETRE_MINUTES`), réponse 429 au-delà.
6. **Ordre des contrôles** sur `/api/plans/{id}/suivi/traces.{format_}` : un format inconnu répond 422 avant le contrôle
   des droits (aucune donnée révélée).
7. **Adresse IP** dans le journal d'accès : gardée (utile en cas d'abus) ; sa durée de conservation est à fixer.
8. **HSTS** : désactivé par défaut ; à activer (`HSTS=true`) ou à poser sur le proxy HTTPS.
   **[Fait, suite 4, tâche 29]** Posé par le nginx du profil Docker « production » (`frontend/nginx.production.conf`).

## 11. Suite 12, tâche 97 (21/12/2026) : site, mots de passe initiaux, station

Deuxième audit après la remarque de l'enseignant (XSS). Détail, gravités et points à valider :
`taches/SUITE12-97_RAPPORT.md`. Corrigé : CSP et refus d'encadrement sur les pages du site (`vite preview` et nginx),
adresse réelle du visiteur transmise à l'API (limite des connexions), aucun texte avec une balise HTML accepté par
l'API, mot de passe initial des agents avec un code tiré du secret du serveur, mots de passe de démo jamais compilés
hors mode démo, cellules CSV sans formule. Tests : `backend/tests/test_suite12_securite.py`.
