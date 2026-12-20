# Suite 12, tâche 91 : CADM installable sur le téléphone (PWA)

Branche `suite12-91-pwa`, partie de `suite11-90-integration` (`a380606`, la dernière intégration). `main` n'est pas touché.

## Ce qui existait déjà
Un manifeste, un service worker (`public/sw.js`) et son enregistrement (`main.tsx`) étaient là depuis BF22 (hors ligne
de l'agent). Cette tâche les complète pour que l'appli s'installe proprement sur Android et sur iPhone.

## Ce qui est fait
- **Manifeste** (`public/manifest.webmanifest`) : `id`, `start_url` et `scope` à `/`, `display: standalone`, couleurs
  alignées sur la page (`#b3261e`), icônes séparées « any » et « maskable » (192 et 512), 3 raccourcis par appui long
  sur l'icône : Alertes, Signaler, Espace professionnel.
- **Icônes** (`public/icons/`) : `cadm-maskable-192.png` et `cadm-maskable-512.png` (logo réduit à 78 % sur fond
  blanc, pour qu'Android ne le rogne pas), `apple-touch-icon.png` 180×180 pour l'iPhone. Faites à partir de
  `cadm-512.png`, rien d'inventé.
- **Balises** (`index.html`) : icône Apple 180×180, `apple-mobile-web-app-capable`, titre « CADM », barre d'état,
  `mobile-web-app-capable`, `theme-color` corrigé (il différait du manifeste).
- **Service worker** : copie `cadm-app-v2` (l'ancienne est effacée), enveloppe gardée à l'installation (page, manifeste,
  icônes). Inchangé sur le fond : réseau d'abord ; l'API, les envois et les autres sites ne passent jamais par lui,
  donc jamais d'alerte périmée affichée.
- **Bandeau « Installer l'appli »** (`presentation/components/BandeauInstallation.tsx`, logique dans
  `application/installation.ts`), en français et en arabe (`application/i18n/suite12Pwa.ts`) :
  - Android (Chrome, Edge, Samsung Internet) : bouton « Installer » qui ouvre la fenêtre du navigateur ;
  - iPhone et iPad (Safari) : « Touchez « Partager », puis « Sur l'écran d'accueil » » ;
  - rien si l'appli est déjà installée, si l'installation est impossible (pas de HTTPS) ou après « Plus tard » ;
  - « Plus tard » est gardé dans le navigateur (`cadm-installer-masque`), décrit sur la page « Cookies » (réglages).
- **nginx** (`deploiement/nginx-cadm.conf`, `frontend/nginx.production.conf`) : manifeste servi avec son type
  `application/manifest+json` et relu à chaque ouverture.

## Tests
- `backend/tests/test_suite12_pwa.py` : **7 réussis** (manifeste, tailles réelles des icônes, raccourcis, balises
  Android et iPhone, service worker sans API, textes FR/AR, conditions du bandeau).
- `test_pages_legales.py` : nouvelle clé ajoutée à `STOCKAGE_DECRIT` ; la vérification des clés « cadm-… » rejouée
  à part : conforme. Le fichier complet n'a pas été lancé ici (dépendances du serveur non installées).
- Écran, après `npm ci` (accord de Zineddine) : `tsc -b --noEmit` sans erreur ; `oxlint` : les 2 avertissements déjà
  présents d'`AssistantPage` ; `vite build` réussi (icônes, manifeste et `sw.js` copiés dans `dist/`).
- `vite preview` : manifeste servi en `application/manifest+json`, `sw.js` et les nouvelles icônes répondent 200.

## HTTPS : ce que ça implique pour le serveur de la fac
Les navigateurs n'installent une appli web (et n'activent le hors ligne) qu'en **HTTPS**, ou sur `localhost`.
Aujourd'hui le serveur de la fac sert `http://ADRESSE:8090` : le site marche, mais le bandeau ne s'affiche pas et
« Installer » n'est pas proposé. Il faut un nom de domaine qui pointe vers le serveur et un certificat (celui de la
fac, ou Let's Encrypt par Caddy comme dans le kit Headscale), puis le port 443 ouvert. Le commentaire « HTTPS » de
`deploiement/nginx-cadm.conf` dit où mettre le certificat.

Pour essayer avant le HTTPS, sur un téléphone Android : dans Chrome, `chrome://flags`, réglage « Insecure origins
treated as secure », y mettre `http://ADRESSE:8090`, relancer Chrome. Réglage de test seulement.

## Installer sur le téléphone
- **Android (Chrome)** : ouvrir le site, toucher « Installer » sur le bandeau (ou menu ⋮ puis « Installer
  l'application ») ; l'icône CADM arrive sur l'écran d'accueil.
- **iPhone (Safari)** : ouvrir le site, « Partager », puis « Sur l'écran d'accueil ».

## Points à valider
1. L'appli installée s'ouvre sur l'accueil citoyen (`/`) et non plus sur `/pro` : un agent passe par le raccourci
   « Espace professionnel » (appui long sur l'icône) ou par le menu. Revenir à `/pro` ?
2. Le bandeau s'affiche en bas de tous les écrans tant que l'appli n'est ni installée ni refusée. À garder partout, ou
   seulement sur l'accueil ?
3. Icônes « maskable » et Apple faites à partir du logo : à regarder sur un vrai téléphone.
4. Firefox sur Android n'envoie pas l'événement d'installation : pas de bandeau, mais « Installer » reste dans son menu.
5. Pas vu dans un navigateur, en français ni en arabe, ni installé sur un vrai téléphone : à regarder sur la démonstration.
