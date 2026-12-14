# Suite 3, tâche 21 : audit de sécurité

Branche : `suite3-21-securite`, partie de la base de la suite 3 (`suite2-17-documents` + `origin/references-textes`,
commit `04b0f63`). Rien n'est poussé sur `main`. L'IA n'est pas touchée (`assistant_ia`, `rag`, `AssistantPage` sans
changement). Les 13 modules, les 2 phases et le circuit des renforts sont inchangés.

Le détail de l'audit est dans `docs-projet/AUDIT_SECURITE.md`. Toutes les limites chiffrées ajoutées sont des
**choix de l'application** (aucun texte ne les fixe), sauf la longueur minimale du secret, qui suit la RFC 7518
(section 3.2, clé HS256 d'au moins 256 bits).

## Ce qui est fait

1. **Test de toutes les routes** (`backend/tests/test_suite3_securite.py`) :
   - inventaire des 310 routes (y compris `/metrics`, hors du schéma) et du contrôle déclaré par chacune ;
   - les routes sans contrôle sont exactement les 8 routes publiques listées et le flux des notifications ;
   - les 302 routes protégées répondent 401 sans jeton et avec 6 sortes de jetons faux (illisible, expiré, autre
     secret, non signé, compte inconnu, sans identifiant) ;
   - matrice des rôles (citoyen, agent, responsable de module, président de l'APC, administrateur) : 403 sur toute
     route dont le compte n'a pas la permission ;
   - les 73 routes ouvertes à tout compte connecté sont listées une par une, avec la raison ;
   - balayage d'un citoyen avec des corps de requête valides : il n'atteint que les routes d'une liste relue.
2. **`/metrics`** était ouvert sans connexion : réservé à l'administrateur ou au jeton `METRICS_TOKEN` du collecteur.
3. **Secret des jetons** : le serveur refuse de démarrer avec un secret d'exemple ou de moins de 32 caractères
   (`JWT_SECRET_FAIBLE_AUTORISE=true` pour un poste de développement seulement).
4. **Limite des connexions** : 5 échecs par e-mail, 20 par adresse IP, sur 15 minutes, puis 429 (fr et ar) ; une
   réussite efface les échecs de l'e-mail ; une adresse inconnue coûte le même calcul qu'un mauvais mot de passe.
5. **En-têtes de sécurité** sur chaque réponse (nosniff, refus d'encadrement, CSP stricte hors `/docs` et `/redoc`,
   `Referrer-Policy`, `Permissions-Policy`, HSTS si `HSTS=true`). **CORS** vérifié : origine non listée refusée.
6. **Photos des signalements** : les premiers octets doivent correspondre au type annoncé (un fichier renommé est
   refusé), comme pour les scans du plan. Chemins hors du dossier refusés (test).
7. **SQL** : test qui analyse le code ; seuls `ALTER TABLE` (colonnes fixes) et `CREATE DATABASE` (configuration)
   sont composés à la main.
8. **Journaux** : plus d'adresse e-mail dans deux messages du serveur ; GPS, recherches, e-mail, téléphone et jetons
   masqués dans le journal d'accès d'uvicorn ; test qui analyse tous les appels au journal.
9. **Dépendances** : `pip-audit` sans vulnérabilité connue (4 fichiers de dépendances et l'environnement) ;
   `npm audit` : react-router 8.4.0 (élevée) corrigé en 8.5.4 dans `package-lock.json`, puis 0 vulnérabilité.
10. `backend/.env.example` et `backend/README.md` expliquent le secret obligatoire et les nouveaux réglages.

## Vérifications

- Suite complète du serveur : voir « Résultat final ».
- Frontend (seul `package-lock.json` change) : `tsc -b` sans erreur, `npm run lint` (seulement les 2 avertissements
  connus d'AssistantPage), `npm run build` réussi.

## Points à faire valider

1. **Durée des jetons** (8 h) sans révocation après un changement de mot de passe : garder, raccourcir avec
   renouvellement, ou ajouter une liste de révocation ?
2. **Limite des connexions** (5 par e-mail, 20 par IP, 15 minutes : choix de l'application) : un tiers peut bloquer un
   compte 15 minutes. Derrière un proxy, l'IP vue est celle du proxy ; avec plusieurs instances, il faudrait un
   compteur partagé (Redis).
3. **Secret obligatoire au démarrage** : change l'habitude des postes de développement (mettre un vrai `JWT_SECRET`
   dans `backend/.env`).
4. **`/metrics`** : le collecteur (Prometheus) doit être configuré avec `METRICS_TOKEN`.
5. **Traduction et dictée ouvertes à tout compte connecté** (citoyen compris) : faut-il une limite d'usage par compte ?
6. **Traces du suivi** : un format inconnu répond 422 avant le contrôle des droits (rien n'est révélé) ; à garder ?
7. **Adresse IP** gardée dans le journal d'accès : durée de conservation à fixer.
8. **HSTS** désactivé par défaut : à activer quand l'API est en HTTPS, ou à poser sur le proxy.

## Résultat final

CI (exécution 49339820208, commit 0089ab3) : jobs `backend` et `frontend` au vert ; 790 tests réussis,
5 sautés.
