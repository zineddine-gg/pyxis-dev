# Suite 14, tâche 107 : le dépôt reprend les adresses HTTPS de la station

Branche `suite14-107-equipes-station`, partie de `main` (`a51bee6`). `main` et la station ne sont pas touchés.

Les 22 et 23/12, AMAN (8446), ORSEC Platform (8447) et Crizia, équipe 7 (8448) ont été ajoutés directement sur la
station, et la page des équipes est passée dans `~/page-equipes`. Le Caddyfile du dépôt ne les avait pas : le recopier
les aurait effacés.

## Ce qui est fait
- **`deploiement/equipes/Caddyfile`** : les six adresses, et la page servie depuis `/home/iot/page-equipes`.
- **Adresses à ne pas annoncer** : elles vont dans `~/caddy-prive/` sur la station, que le Caddyfile lit à la fin. Le
  dépôt est public, donc elles n'y sont pas écrites, et une copie du Caddyfile ne les efface plus.
- **`deploiement/equipes/page/index.html`** : les six projets avec leur nom, et le numéro d'équipe quand il est connu.
  Les titres et les numéros d'équipe sont aussi en arabe.
- **`deploiement/equipes/INSTALLATION.md`** : remise à jour (déjà installé, comparer avant de copier, ajouter un projet).
  Le redémarrage est corrigé : c'est le crontab de root qui relance Caddy, pas un service.
- Aucun changement dans CADM lui-même : ni route, ni table, ni écran, ni dépendance.

## Tests
- `tests/test_suite14_chemins_equipes.py` (5) et `tests/test_suite12_pwa.py` (7) : **12 réussis**.
- Le fichier a été comparé à celui de la station, affiché le 23/12 à 11h30 puis suivi commande par commande jusqu'à
  11h48 : mêmes adresses et mêmes réglages, hors commentaires et espaces, une fois l'adresse réservée mise à part.

## Pas testé
- `caddy validate` sur ce fichier, surtout la ligne `import` (étape 3 de la fiche).
- L'aspect de la page dans un navigateur.

## Points à valider
1. Le dossier `~/caddy-prive/` : il n'existe pas encore sur la station. L'adresse réservée doit y être copiée **avant**
   de remplacer le Caddyfile, sinon elle disparaît (étape 1 de la fiche).
2. Resilia est notée « équipe 3 » parce que son réglage utilise le port 8020, celui que le professeur a donné pour
   l'équipe 3. À confirmer.
3. Les numéros d'équipe d'AMAN et d'ORSEC Platform.
4. La page du dépôt ajoute l'arabe pour les numéros d'équipe, que la page de la station n'a pas : la copier est au choix.
