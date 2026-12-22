# Suite 14, tâche 106 : une adresse HTTPS pour les trois équipes

Branche `suite14-106-chemins-equipes`, partie de `main` (`0d01fb1`). `main` et la station ne sont pas touchés.

Demande du professeur : un chemin par équipe sur la même adresse. CADM (équipe 2) reste à la racine, les équipes 1 et 3
ont `/equipe1/` et `/equipe3/`, et une page mène vers les trois.

## Ce qui est fait
- **`deploiement/equipes/Caddyfile`** : le Caddyfile actuel de la station, plus `/equipe1/` (5173), `/equipe3/` (8020),
  `/equipes/` (la page) ; tout le reste va à CADM (8090). Sans la barre finale, on est renvoyé vers la bonne adresse.
- **`deploiement/equipes/page/index.html`** : page des équipes en français et en arabe, liens relatifs, sans script.
- **`frontend/public/sw.js`** : le mode hors ligne de CADM ignore `/equipe1…`, `/equipe3…` (tout numéro) et `/equipes`.
  Avant, la dernière page ouverte, même celle d'une autre équipe, était gardée à la place de CADM. La copie passe en
  `cadm-app-v4` : une page gardée par erreur est effacée.
- **`deploiement/equipes/INSTALLATION.md`** : installation sur la station, vérification, retour en arrière.
- Aucune route d'API, table, colonne ni dépendance ajoutée.

## Tests
- `tests/test_suite14_chemins_equipes.py` (5) et `tests/test_suite12_pwa.py` (7) : **12 réussis**.
- Le vrai `sw.js` est exécuté dans Node avec un faux navigateur, coupure du réseau comprise. Avec l'ancien `sw.js`, le
  test principal échoue ; avec le nouveau, il passe.

## Pas testé
- **Caddy lui-même** : le programme n'a pas pu être installé dans l'environnement de travail. Le Caddyfile a été écrit
  d'après la documentation de Caddy et contrôlé par des tests de texte. `caddy validate` sur la station est donc
  obligatoire avant le rechargement (étape 3 de la fiche).
- Les trois chemins ensemble, dans un vrai navigateur ou sur un téléphone en mode avion ; l'aspect de la page.
- Les applis des équipes 1 et 3 : leur code n'a pas été vu. L'étape 2 de la fiche dit comment vérifier.
- `tsc`, `lint` et `build` : non lancés (`npm ci` non fait). Aucun fichier TypeScript n'est modifié.

## Points à valider
1. **Sécurité : une seule adresse veut dire un seul espace dans le navigateur.** CADM garde la clé de connexion dans le
   navigateur (`cadm-token`, `localStorage`). Sur la même adresse, une page des équipes 1 ou 3 peut techniquement la
   lire : une faille chez elles deviendrait une faille pour les comptes CADM. Un port HTTPS par équipe, ou un nom de
   domaine par équipe, sépare vraiment les applis. À dire au professeur avant de choisir.
2. Le nom `/equipes/` pour la page.
3. Les noms des projets des équipes 1 et 3 : la page dit seulement « Équipe 1 » et « Équipe 3 ».
4. `handle_path` ou `handle` pour chaque équipe, selon la vérification de l'étape 2.
5. La page est servie depuis `~/cadm/deploiement/equipes/page` : elle suit les mises à jour de CADM.
