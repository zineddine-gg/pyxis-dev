# Suite 12, tâche 97 : audit de sécurité de CADM et corrections

Demande de Zineddine (21/12, après la remarque de l'enseignant : « plusieurs failles de sécurité », dont du XSS).
Branche `suite12-97-securite`, partie de `suite12-96-guide` (la plus récente : tâches 92 à 96, elle contient
`deploiement-2112`). `main` et `deploiement-2112` ne sont pas touchés. Rien n'est poussé sur GitHub.

## Deux branches
- `suite12-97-securite` : partie de `suite12-96-guide` (tâches 92 à 96 comprises). L'envoyer sur GitHub envoie aussi
  la tâche 96 (guide), pas encore envoyée.
- `suite12-97-securite-station` : les mêmes corrections posées directement sur `deploiement-2112` (ce qui tourne sur la
  station), sans les tâches 92 à 96. Pour corriger la station tout de suite sans changer le reste. Mêmes tests verts
  (170, sans les fichiers des tâches 94 et 95 qui n'y sont pas), écrans construits sans erreur.

## En bref

- **11 failles ou faiblesses trouvées** : 3 critiques, 4 hautes, 4 moyennes.
- **6 corrigées dans le code** de cette branche (dont 2 critiques), avec 26 tests nouveaux et 3 tests mis à jour.
- **Les autres** dépendent de la station de la fac (compte partagé, base, HTTPS) ou du pôle IA : commandes et
  propositions plus bas.
- **Le XSS** : les écrans n'ont aucune injection de HTML (pas de `innerHTML`, pas de `dangerouslySetInnerHTML`,
  React 19 bloque les liens `javascript:`). Mais rien n'empêchait d'enregistrer du code (`<script>…`) dans un texte,
  et le site n'avait **aucune protection** (pas de CSP) : un seul défaut d'affichage, aujourd'hui ou plus tard,
  aurait suffi pour voler la session d'un wali ou d'un PCO (le jeton est dans le navigateur). Les deux sont corrigés.

Méthode : lecture du code (écrans, API, déploiement), relance des 68 tests de sécurité existants (tâches 21 et 29 :
310 routes, matrice des rôles, jetons, téléversements, CORS ; tous verts), essais locaux (construction du site,
`vite preview`, en-têtes, adresse du visiteur). La plateforme publique (41.111.207.117) n'a pas pu être sondée d'ici
(réseau refusé) : les vérifications sur la station sont des commandes à taper (fin du rapport).

## Failles, de la plus grave à la moins grave

| # | Gravité | Faille | État |
|---|---|---|---|
| C1 | Critique | Mot de passe initial des agents devinable : `nomprenom` + année, et e-mail `nomprenom@cadm.dz`. Connaître le nom d'un agent suffisait pour entrer dans son compte. | **Corrigé** (nouveaux comptes) |
| C2 | Critique | Mots de passe de démo et **administrateur** écrits en clair dans le JavaScript public s'ils étaient dans `frontend/.env.local` au moment de `npm run build`, même liste de démo cachée (essai : retrouvés dans `landing-*.js`). | **Corrigé** ; vérifier la station (commande 2) |
| C3 | Critique | Station partagée : toutes les équipes utilisent le compte `iot`. Elles peuvent lire `backend/.env` (le secret des jetons permet de fabriquer un jeton administrateur), entrer dans la base (PostgreSQL en `trust`, prise par `/tmp`) et appeler le service d'IA. | **Station** : compte dédié + mot de passe de la base |
| H1 | Haute | Site servi par `vite preview` sans aucun en-tête de sécurité : pas de CSP (un script injecté s'exécuterait et pourrait envoyer le jeton ailleurs), pas de refus d'encadrement (une autre page peut afficher CADM en dessous d'un faux bouton). | **Corrigé** |
| H2 | Haute | Tout passe en clair (HTTP) : mots de passe et jetons lisibles sur le Wi-Fi. De plus, sur téléphone, le navigateur refuse caméra, micro (dictée) et position hors HTTPS. | **HTTPS** (fiche `HTTPS_SANS_SUDO.md`) |
| H3 | Haute | Blocage de la connexion pour tous : derrière `vite preview`, l'API voyait l'adresse 127.0.0.1 pour chaque visiteur. 20 mots de passe faux, d'où que ce soit, bloquaient la connexion de **tout le monde** 15 minutes ; le journal n'avait aucune vraie adresse. | **Corrigé** |
| H4 | Haute | Comptes de démonstration aux mots de passe simples sur une plateforme publique. | **Station** : outil `changer_mdp_demo.py` (tâche 92) |
| M1 | Moyenne | Du code HTML (`<script>`, `<img onerror=…>`) était accepté et enregistré dans les textes (signalements, noms, motifs…). Sans effet dans les écrans, mais actif dans tout autre outil qui relirait ces textes. C'est très probablement ce que l'enseignant a essayé. | **Corrigé** |
| M2 | Moyenne | Injection de formule dans les fichiers CSV (un nom commençant par `=` devient une formule dans Excel). | **Corrigé** |
| M3 | Moyenne | Service d'IA (8004) sans mot de passe : protégé seulement parce qu'il écoute sur 127.0.0.1, ce qui ne protège pas d'une autre équipe sur la même machine (ajout ou suppression de documents de l'assistant). | **Pôle IA** (règle : ne pas toucher à l'IA) |
| M4 | Moyenne | Changement du mot de passe initial conseillé mais pas obligatoire à la première connexion. | Proposé (point 3) |

Vérifié et sain : injections SQL (paramètres liés), droits par rôle et par territoire sur les 310 routes, accès aux
données d'un autre (404), envoi de fichiers (type et premiers octets, noms tirés au hasard, chemins enfermés),
jetons (secret obligatoire, 8 h, invalidés au changement de mot de passe), limite des connexions, CORS, en-têtes de
l'API, actions différées de la tâche 95 (réponse rejouée seulement au même compte, même route), dépendances
(`npm audit` : 0 vulnérabilité ce jour), écrans en français et en arabe, guide `/guide`.

## Ce qui est corrigé

### C1. Mot de passe initial impossible à deviner
- `backend/app/modules/redaction/demandes_comptes.py` : `nomprenom` + année + `-` + **code de 6 caractères** propre à
  chaque compte, tiré du secret du serveur (HMAC-SHA256 de l'e-mail et de l'année). Ex. `haddadamine2026-k3x9qa`.
  Le serveur le retrouve à l'identique pour le fichier CSV de la demande, sans jamais garder le mot de passe en clair.
- Les lignes créées portent `mdp_code` ; les comptes créés avant gardent l'ancienne règle (voir point 2).
- Notification au PCF, texte de l'écran « Demande de comptes » et confirmation : nouvelle règle, en français et en
  arabe (`sprint3.ts` : `dc.rule`, `dc.confirmCreate` ; `messages_ar.py`).

### C2. Mots de passe de démo jamais dans le JavaScript hors mode démo
- `frontend/src/presentation/pages/auth/DemoAccounts.tsx` : `VITE_DEMO_PASSWORD` et `VITE_ADMIN_PASSWORD` ne sont lus
  que si `VITE_MODE_DEMO=true`. Essai : construction avec les mots de passe dans l'environnement et le mode démo
  éteint, aucune trace dans `dist/`.

### H1. En-têtes de sécurité sur toutes les pages du site
- `frontend/vite.config.ts` (`preview.headers`, ce qui tourne sur la station) et les trois nginx
  (`frontend/nginx.production.conf`, `deploiement/nginx-cadm.conf`, `deploiement/nginx-cadm-https.conf`) :
  - `Content-Security-Policy` : seuls les scripts, polices, images et appels du site lui-même ; aucun script en ligne,
    pas d'`eval`, aucun objet, aucun encadrement (`frame-ancestors 'none'`) ;
  - `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`,
    `Cross-Origin-Opener-Policy: same-origin`, `Permissions-Policy` (caméra, micro, position : le site seulement).
- Vérifié sur le site construit : aucun script en ligne, aucun `eval`, rien chargé d'un autre site (cartes, polices,
  vidéo sont locales). Essai `vite preview` : les en-têtes sont posés, l'API garde les siens.
- Pas en développement (`npm run dev`) : le rechargement à chaud de Vite a besoin de scripts en ligne.

### H3. Adresse réelle du visiteur transmise à l'API
- `frontend/vite.config.ts` : `xfwd: true` sur le relais `/api`. L'API (uvicorn, `--forwarded-allow-ips 127.0.0.1`)
  prend l'adresse ajoutée par le relais, la plus à droite : une adresse inventée par le visiteur
  (`X-Forwarded-For: 6.6.6.6`) n'est pas prise (essai fait). Fonctionne aussi derrière Caddy plus tard.

### M1. Aucun code HTML accepté dans les textes
- `backend/app/core/securite_http.py` (`installer_filtre_balises`, posé dans `main.py`) : toute écriture sur `/api`
  (JSON ou formulaire, signalements avec photo compris) dont un texte contient `<` suivi d'une lettre, `</`, `<!`,
  `javascript:`, `vbscript:` ou `data:text/html` est refusée (422), avec un message en français et en arabe.
- Accepté comme avant : `< 5 km`, `<3`, `->`, `5 < 10`, tout l'arabe. Les mots de passe ne sont jamais contrôlés.
- Les en-têtes de sécurité et CORS s'appliquent aussi à ce refus.

### M2. Fichiers CSV sans formule
- `backend/app/core/csv_sur.py` (nouveau) : une apostrophe devant un texte qui commence par `= + - @`, tabulation ou
  retour. Utilisé dans le CSV des demandes de comptes et le CSV du suivi GPS (fonction, nom, référence ; pas pour les
  coordonnées). Même règle dans les CSV faits par le navigateur (`frontend/src/presentation/csv.ts`).

## Tests
- Nouveau : `backend/tests/test_suite12_securite.py` (26 tests) : 10 attaques détectées, 6 textes normaux (fr, ar)
  acceptés, mots de passe libres, signalement et inscription refusés avec message arabe, connexion avec un mot de passe
  contenant `<script>`, cellules CSV, en-têtes du site (Vite et les 3 nginx), mots de passe de démo.
- Mis à jour : `test_demandes_comptes.py` (nouvelle règle, ancienne refusée, CSV), `test_designations.py` (2
  connexions avec le mot de passe rendu par la réponse), `test_suite2_arabe.py` (3 messages ajoutés au dictionnaire).
- Lancés (fichiers touchés et voisins, moins de 300 par lancement) : sécurité (4 fichiers), demandes de comptes,
  désignations, signalements, suivi GPS, hors ligne (3 fichiers), cachets, arabe, pages légales, Docker, kit serveur,
  dictée darija, données personnelles : **tout passe** sauf 2 échecs **déjà présents sur la base** (vérifié en retirant
  mes changements) : `test_lint_suite11::test_ai_assistant_is_untouched` (fichier de l'IA modifié à la tâche 93) et
  `test_pages_legales` (`LEG_FR` en dernier).
- Écrans : `tsc` sans erreur, `oxlint` 2 avertissements anciens (AssistantPage), construction OK.

## Points à valider
1. **Filtre des balises** (M1) : refuser plutôt que nettoyer. Un texte légitime avec `<` suivi d'une lettre
   (ex. `a<b`) est refusé ; le message dit comment le réécrire.
2. **Comptes créés avant cette tâche** avec l'ancienne règle : leur mot de passe reste devinable. Leur faire changer
   le mot de passe (ou le réinitialiser par l'administrateur). Sur la station, a priori aucun (comptes de démo).
3. **Changement obligatoire à la première connexion** (M4) : je propose une tâche suivante (colonne
   `mot_de_passe_a_changer`, l'API refuse tout sauf « changer mon mot de passe » tant qu'il n'est pas changé, écran fr/ar).
4. **Code secret et `JWT_SECRET`** : si le secret change, les codes des comptes déjà créés changent aussi dans le CSV
   (le mot de passe enregistré, lui, ne change pas). Ne pas changer `JWT_SECRET` sans prévenir.
5. **CSP** : à essayer à l'écran une fois installé (carte, photo, dictée, vidéo d'accueil, appli installée). Si un
   élément manque, la console du navigateur dit « Content-Security-Policy » et ce qui est bloqué.
6. **Pôle IA** (M3) : jeton partagé entre l'API et le service d'IA (en-tête vérifié par le service) ; à leur proposer.
7. **Jeton dans le navigateur** (localStorage) : gardé ; la CSP limite le risque. Un cookie `HttpOnly` serait plus
   sûr mais change toute la connexion : à décider après le HTTPS.

## Sur la station (compte `iot`, sans sudo), une commande à la fois
1. Ports ouverts : `ss -tlnp | grep -E ':(8090|8091|8004|5433|11434) '`
   Attendu : 8090 sur `0.0.0.0` ; 8091, 8004, 5433, 11434 sur `127.0.0.1` seulement.
2. Mots de passe compilés dans le site (C2) : `grep -so '^VITE_[A-Z_]*' ~/cadm/frontend/.env*`
   Si `VITE_DEMO_PASSWORD` ou `VITE_ADMIN_PASSWORD` apparaît : les mots de passe ont été publics, les changer (étape 4).
3. Installer les corrections (après leur envoi sur GitHub) : la station suit `deploiement-2112` ; il faut passer sur la
   branche corrigée (`git -C ~/cadm fetch origin <branche> && git -C ~/cadm checkout <branche>`), relancer
   (`bash ~/cadm-outils/relancer_tout.sh`), puis vérifier depuis le PC :
   `curl -sI http://41.111.207.117:8090/ | grep -i content-security`
4. Mots de passe de démo : `~/cadm/backend/.venv/bin/python ~/cadm-outils/changer_mdp_demo.py` (tâche 92).
5. Base : mettre un mot de passe au rôle de la base, puis passer `trust` en `scram-sha-256` dans
   `~/pgdata/pg_hba.conf` et recharger (`pg_ctl -D ~/pgdata reload`), avec le même mot de passe dans
   `DATABASE_URL` de `~/cadm/backend/.env`. À faire ensemble, pas à pas, pour ne pas couper l'API.
6. Compte dédié (C3) : demandé à l'enseignant ; tant que les équipes partagent `iot`, aucun réglage de fichier ne
   protège `backend/.env`.
