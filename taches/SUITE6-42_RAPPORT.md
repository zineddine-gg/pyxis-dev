# Suite 6, tâche 42 : le conseiller (aide à la décision)

Branche `suite6-42-conseiller`, partie de `suite6-41-anomalies`.

L'IA conseille, l'humain décide. Un conseil ne change rien dans l'application : il propose une action et un lien vers la
page où l'humain la fait lui-même.

## Service IA (nouveaux fichiers seulement)

`ai-service/app/conseil/` (config, schema, consignes, client, controle, service) et `ai-service/app/api/conseil.py`. Le
modèle est celui de `app/vision`.

**Schéma JSON imposé.** Il est donné à Ollama (« format ») puis relu en mode strict. Un champ en trop, une valeur hors
liste ou un texte trop long donne une erreur 502, et rien n'est deviné.

**Réglages par l'environnement** :
- `CONSEIL_MODEL` (défaut `qwen2.5:7b`) ;
- `OLLAMA_HOST` ;
- `CONSEIL_TIMEOUT` (240 s) ;
- `CONSEIL_KEEP_ALIVE` (5m) ;
- `CONSEIL_RELECTURE` (1) ;
- `CONSEIL_ATTENTE` ;
- `CONSEIL_NUM_CTX` (8192).

**Routes** (à brancher par une ligne, comme la vision) :
- `POST /conseil/conseiller` : 7 cas ;
- `POST /conseil/anomalies` : classement de la tâche 41 ;
- `POST /conseil/apres-exercice` : route à part, qui juge le contenu de l'exercice.

`/ask`, `/scenarios/exercice`, `/anomalies/evacuation` et `/scenarios/evaluer-simulation` ne sont pas touchés.

**Réflexion par étapes** : proposer, contrôler, relire, garder.
1. **Proposer** : un appel au modèle. Il remplit d'abord « lecture » (les faits qui comptent), puis propose.
2. **Contrôler** : le serveur retire ce qui ne passe pas.
3. **Relire** : un second appel. Le modèle relit ses conseils contre le dossier et dit lesquels garder, avec un motif
   prédéfini.
4. **Garder** : ce qui reste est rendu.

Chaque étape est chronométrée. La relecture peut être coupée par `CONSEIL_RELECTURE=0`, ou par demande pour l'évaluation.
La tâche 45 mesure avec et sans relecture ; si la relecture n'aide pas, elle sera coupée par défaut.

**Une seule demande à la fois** par processus, comme la vision (verrou), car la carte graphique est partagée.

## Serveur de l'application (`backend/app/modules/conseil_ia/`)

### Les 8 cas

| Cas | Route | Qui |
|---|---|---|
| évacuation, première heure, est-ce que j'oublie, et si…, point de situation | `POST /api/conseil/plans/{id}/conseils` | autorité, PCF, PCO (droits du tableau de situation) |
| après la levée | même route, `cas=apres_levee` (plan levé seulement) | idem |
| plan ORSEC du semestre avant soumission | `POST /api/conseil/plans-orsec/{id}/conseils` | droits de la rédaction (SG…) |
| après exercice | `POST /api/conseil/plans/{id}/apres-exercice` (exercice levé seulement) | autorité du plan |

**« Et si… »** : l'hypothèse est choisie dans une liste de 10 (vent qui tourne, pluie qui continue, route coupée, pont
coupé, renforts en retard, victimes en hausse, réseau coupé, réplique, nuit, autre). « Autre » demande une précision
dictée, dont les numéros sont masqués avant l'envoi. Le conseiller rend 2 ou 3 options, sans chiffre inventé.

**Chaque conseil** contient :
- l'action, prise dans une liste fermée de 22 actions (`actions.py`), avec le décideur prévu et la page où agir ;
- le module, l'urgence, la raison ;
- les faits cités (F.., avec leur texte à l'heure du calcul) ;
- le texte officiel : seulement un article de `references/textes` (`articles.json`, 246 articles tirés des PDF), sinon
  « choix de l'application » ;
- ce qu'il faut vérifier, et la confiance.

**Contrôles refaits par le serveur, avec les règles de l'application.** Tout retrait est compté dans le journal
(`CONSEIL_CALCULE`, `retires.serveur` et `retires.service_ia`). Motifs :
- action, fait, module ou article inconnu ;
- chiffre absent du dossier (les chiffres arabes sont aussi lus) ;
- numéro de téléphone ;
- mauvais décideur (par exemple une évacuation décidée par un PCF : règle L3) ;
- module non mobilisé (ou déjà mobilisé pour « mobiliser ») ;
- module manquant ou en trop ;
- module hors de la portée du compte ;
- doublon.

Quand rien n'est valide : « Je n'ai pas assez d'éléments pour conseiller. », avec ce qui manque (ce que dit le modèle,
plus ce que le dossier ne sait pas).

**Ce qui part au modèle** : le dossier de la tâche 40 (sans nom ni téléphone, textes saisis cités comme données), les
anomalies de règles ouvertes (ajoutées comme faits), les listes fermées et les nombres du dossier. Rien d'autre. Un PCF ou
un PCO ne reçoit que les actions de son rôle et son module.

**Calculs enregistrés** (`conseil_calculs`) : chacun garde l'heure de la situation, une empreinte pour voir si la
situation a changé, le résultat contrôlé, les retraits, le modèle et la durée. Seul le demandeur relit son calcul
(`GET /api/conseil/calculs/{id}`), car il a été fait avec les droits de son compte. Pour l'instant le calcul est fait tout
de suite ; la tâche 43 le met en file d'attente.

**Mention EXERCICE** : le dossier commence par « EXERCICE », et chaque conseil porte `exercice`.

**Français et arabe** : libellés (actions, décideurs, urgences, confiance, cas, hypothèses, bandeau, message « pas assez
d'éléments ») et messages d'erreur. Le modèle écrit la raison dans la langue demandée.

## Tests

- `ai-service/tests/test_conseil.py` : **15 tests verts**, faux modèle. Ils couvrent le schéma strict, chaque contrôle,
  les chiffres arabes, la relecture et sa coupure, le « et si », une demande à la fois, les routes et les codes d'erreur,
  et le client Ollama. Avec la vision : **126 tests verts** dans `ai-service/tests`.
- `backend/tests/test_suite6_conseiller.py` : **16 tests verts**. Ils couvrent :
  - un conseil complet, les 11 motifs de retrait du serveur, « pas assez d'éléments » en FR et AR ;
  - l'IA éteinte ;
  - aucun nom ni téléphone envoyé, et l'instruction cachée restée dans les textes cités ;
  - le « et si », la portée du PCF, les droits, le plan levé, après exercice, EXERCICE, le plan ORSEC du semestre sans nom ;
  - la liste d'articles à jour et les libellés arabes.

## Points à faire valider

1. **Évacuation** : le conseiller suit le code (L3, seule l'autorité décide). La consigne 8 (« la PC propose ») n'existe
   pas dans le code ; il n'y a donc pas d'action « proposer une évacuation » pour la Protection civile.
2. **Articles** : les articles 4 et 9 du décret 19-59 et l'article 3 de la loi 24-04 ne sont pas lus dans les PDF (mise en
   page en deux colonnes). Ils ne sont donc pas citables par le conseiller. L'extrait affiché est en français (le Journal
   officiel arabe n'est pas dans `references`).
3. **Contrôle des chiffres** : il refuse un chiffre absent du dossier, mais le dossier contient des heures et des numéros.
   Un petit chiffre inventé qui se trouve déjà dans le dossier passe. La relecture et le « à vérifier » restent
   nécessaires.
4. **Liste des 22 actions et décideurs** : c'est un choix de l'application, à faire valider par la Protection civile.
