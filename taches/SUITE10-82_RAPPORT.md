# Suite 10, tâche 82 : déploiement sur le serveur partagé de la faculté (ports, dépendances, essai réseau)

Branche `suite10-82-deploiement`, partie de `suite10-80-integration`. Demande des enseignants pour le 20/12 :
tester sur le réseau local, préparer les dépendances, changer les ports pour ne pas gêner l'équipe 01.

## Ce qui est fait
- **Ports** : écran 8090 (ouvert au réseau), API 8091 (127.0.0.1 seulement). L'équipe 01 occupe 5173, 8080 et 8000
  (son guide, § 11). `deploiement/nginx-cadm.conf` écoute sur 8090 et transmet à 8091 ; `cadm-api.service` sur 8091 ;
  guide `INSTALLATION_SERVEUR_FAC.md` mis à jour ; `vite.config.ts` lit `FRONT_PORT`.
- **`deploiement/demarrer_sans_nginx.sh`** : lance l'API et l'écran sans sudo ni nginx (comme l'équipe 01 avec ses
  serveurs de développement), refuse un port déjà pris, s'arrête avec `arreter` sans toucher aux autres programmes.
- **`DEPLOIEMENT.md`** (racine) : la fiche que demande la check-list de l'équipe 01 : ports, dépôt et branche,
  dépendances et versions, base, réglages à modifier sans mot de passe, commandes, critères de réussite.

## Essai complet sur une machine neuve (19/12)
Clone de `suite10-80-integration` depuis GitHub, Python 3.12, Node 22, PostgreSQL 16 :
`donnees_serveur.py`, `plan_serveur.py`, `verifier_serveur.py` → « Conforme. » (216 comptes, plans d'El Kseur et de la
wilaya en vigueur ; services d'IA éteints, pages légales à remplir par l'administrateur). Depuis l'adresse réseau de la
machine (pas localhost), sur le port 8090 : page d'accueil et pages de l'application, connexion de l'administrateur,
connexion d'un PCO et lecture de ses alertes, inscription d'un citoyen, envoi d'un signalement, flux temps réel des
notifications. L'API n'est pas joignable sur le réseau (8091 fermé). Script : démarrage, refus d'un port pris.

## Tests
`test_suite8_kit_serveur`, `test_documentation_lots` : **29 réussis**.

## Points à valider
1. **PostgreSQL sur le serveur** : l'équipe 01 utilise le MySQL partagé ; CADM a besoin de PostgreSQL 16. À demander à
   l'infrastructure s'il n'est pas installé (sinon : `sudo apt install postgresql`).
2. **Modèles d'IA** : éteints par défaut. Les allumer demain demande le service d'IA de l'équipe et un modèle Ollama ;
   ne pas réinstaller Ollama (partagé), seulement télécharger le modèle qui manque.
3. Les ports 8090 et 8091 sont libres d'après le guide de l'équipe 01 ; à confirmer sur place avec `ss -tlnp`.
