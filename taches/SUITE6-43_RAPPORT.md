# Suite 6, tâche 43 : file d'attente des conseils

Branche `suite6-43-file`, partie de `suite6-42-conseiller`.

Une demande de conseil ne fait plus attendre la page. Elle est enregistrée (droits vérifiés tout de suite) et mise
dans une file. La page reçoit aussitôt les faits du dossier et les anomalies des règles. Les conseils arrivent ensuite,
quand le calcul est fini.

## Ce qui a été fait (`backend/app/modules/conseil_ia/file.py`)

**Une seule file, un seul calcul lourd à la fois.**
- La file est la table `conseil_calculs` (tâche 42), avec deux colonnes en plus : `tentatives` et `vu_le` (dernier
  signe de vie). Elles sont dans `_ADDED_COLUMNS`.
- La boucle tourne dans un seul processus : verrou consultatif de PostgreSQL `VERROU_CONSEILS`, même méthode que
  l'analyse des photos. Avec Celery, la tâche `cadm.traiter_conseils` prend le même verrou pendant son tour.
- `prendre()` ne prend rien si un calcul est déjà en cours. Sinon il fait une mise à jour conditionnelle
  (`en_attente` → `en_cours`) : deux processus ne prennent jamais le même calcul.

**Ordre.** Priorité 1 évacuation, 2 plan en cours (première heure, oublis, et si, point de situation), 3 le reste
(après levée, plan ORSEC, après exercice). À priorité égale, la plus ancienne demande passe d'abord.

**Pas de double calcul.** Une demande identique du même compte (même cas, même plan, même hypothèse et précision,
même langue, même situation) déjà en attente ou en cours renvoie la première. Rien n'est enregistré deux fois.

**Limite par compte.** 3 demandes en attente ou en cours au plus (`CONSEIL_IA_LIMITE_PAR_COMPTE`). Au-delà : 429 avec
un message en français et en arabe, et rien n'est enregistré.

**Arrêter.** `POST /api/conseil/calculs/{id}/arreter`, pour le demandeur seulement (404 sinon), journalisé
(`CONSEIL_ARRETE`).
- Un calcul en attente s'arrête tout de suite.
- Un calcul en cours s'arrête à l'étape suivante. La réponse du modèle, si elle arrive après, est jetée.
- L'appel en cours au service IA n'est pas coupé : il finit ou atteint son délai, puis le calcul suivant passe.

**Reprise après un arrêt du serveur.** Un calcul en cours sans signe de vie depuis le délai du conseiller plus une
minute revient dans la file, une fois (`CONSEIL_IA_REPRISES`). Après cela, il finit en erreur `abandonne` avec le
message « Le calcul a été interrompu. Vous pouvez le relancer. ». Une erreur imprévue sur un calcul ne bloque pas la
file (erreur `erreur_serveur`, le suivant passe).

**Conseiller éteint ou trop lent.** La demande est enregistrée et finit tout de suite en erreur `eteint`, avec « Le
conseiller est éteint. Les faits et les règles restent affichés. ». Les autres pannes (`trop_lent`, injoignable…)
donnent un message simple du même genre. Tous les messages existent en français et en arabe.

## Routes

| Route | Ce qu'elle rend |
|---|---|
| `POST /api/conseil/plans/{id}/conseils` (et plan ORSEC, après exercice) | **202** : le calcul (`etat`, `position` dans la file, `situation`), plus `immediat` = dossier et anomalies des règles |
| `GET /api/conseil/calculs/{id}/flux` | Flux SSE : `etat` à chaque changement (étape, position, libellés), puis `fin` |
| `GET /api/conseil/calculs/{id}` | Le calcul, sa position, et `situation_changee` une fois fini |
| `POST /api/conseil/calculs/{id}/arreter` | Le calcul arrêté |

- Le flux suit la même méthode que celui des notifications. Le jeton passe dans l'en-tête Authorization, jamais dans
  l'adresse, et aucune connexion à la base n'est gardée pendant le flux. Il se ferme quand le calcul est fini ou
  arrêté, quand la page se ferme, ou après trois fois le délai du conseiller.
- Chaque réponse porte `etat_libelle`, `etape_libelle` (« Lecture de la situation », « L'IA prépare ses conseils »,
  « Vérification avec les règles de l'application »), `erreur_message`, `peut_arreter` (pour le bouton Arrêter) et
  `mention` (« EXERCICE » / « تمرين » pour un exercice).
- **« Situation de 18 h 20 »** (heure d'Alger ; en arabe « الوضعية على الساعة 18:20 ») : l'heure du dossier utilisé.
- **`situation_changee`** : le dossier est relu avec les droits du compte et comparé à l'empreinte du calcul. S'il a
  changé, la page peut proposer de recalculer.
- **Citoyen refusé partout dans le conseiller** (403), même pour les listes de choix (`compte_pro`).

## Où ça tourne

- Sans Docker : boucle `boucle_conseils()` dans l'API (comme l'analyse des photos), toutes les 3 s
  (`CONSEIL_IA_INTERVALLE_SECONDES`).
- Avec Docker (`PLANIFICATEUR=celery`) : tâche `cadm.traiter_conseils` du worker.
- Rien ne tourne tant que `CONSEIL_IA_ACTIVE` est faux.
- Les réglages sont dans les deux `.env.example`.

## Proposition : éviter les changements de modèle

Sur le PC, un seul Ollama sert quatre modèles :
- `bge-m3` (recherche de l'assistant) ;
- `qwen2.5:3b` (réponses de l'assistant, `LLM_MODEL`) ;
- `qwen2.5vl:7b` (photos) ;
- `qwen2.5:7b` (conseiller).

Avec une seule carte graphique, chaque changement de modèle décharge et recharge plusieurs gigaoctets. Pendant ce
temps, rien ne répond.

Propositions, de la plus simple à la plus forte :

1. **Modèle de recherche sur le processeur.** `bge-m3` est petit et rapide sur le processeur. Il suffit de passer
   `"options": {"num_gpu": 0}` dans les appels d'embedding de l'ai-service. Il ne chasse alors plus le modèle de
   conseil de la carte graphique.
2. **Un seul modèle de texte.** Prendre `qwen2.5:7b` aussi pour l'assistant (`LLM_MODEL`), si la mesure ci-dessous
   montre que le temps de réponse reste bon. Le chef de projet l'a déjà essayé (rapport SUITE7-52).
3. **Pas de photo pendant un conseil.** La boucle des photos attend qu'aucun calcul de conseil ne soit en cours. C'est
   une ligne dans `analyser_photos`, à ajouter seulement si la mesure le justifie.
4. **Réglages d'Ollama** : `OLLAMA_MAX_LOADED_MODELS=2` si la mémoire de la carte le permet, et `keep_alive` long
   (`CONSEIL_KEEP_ALIVE`) pour le modèle de conseil.

**Comment mesurer sur le PC.** Les réponses d'Ollama (`/api/chat`, `/api/embed`) donnent `load_duration` et
`total_duration`.
1. Jouer le même scénario deux fois, avant et après chaque proposition : 10 recherches, 1 conseil, 3 photos, dans
   cet ordre mélangé.
2. Noter la somme des `load_duration` (temps perdu en changements), le nombre d'appels avec `load_duration` > 1 s, et
   le temps total du conseil.
3. Pendant le scénario, `ollama ps` montre quels modèles sont chargés, et où (CPU ou GPU).

Aucune de ces propositions n'est faite dans le code : il faut d'abord la mesure sur la vraie machine.

## Autres changements

- `tests/test_suite3_securite.py` : les routes du conseiller (tâches 40 à 43) n'étaient pas dans la liste des routes
  relues. Le test échouait déjà sur les branches 41 et 42, que je n'avais vérifiées qu'avec leurs propres tests. Elles
  sont maintenant relues une par une, avec leur contrôle.
- `tests/test_suite6_conseiller.py` : les demandes passent par la file (202), puis un tour de file, puis la lecture
  du calcul.

## Tests

`tests/test_suite6_file.py`, 16 tests :
- dépôt immédiat avec les faits et les anomalies, puis calcul en fond ;
- priorités ;
- pas de double calcul ;
- limite 429 en français et en arabe ;
- Arrêter : en attente, pendant le calcul (réponse jetée), seul le demandeur ;
- un seul calcul à la fois et prise conditionnelle ;
- reprise puis abandon ;
- erreur imprévue qui ne bloque pas la file ;
- conseiller éteint ;
- situation changée ;
- exercice et arabe ;
- flux SSE (fin, arrêt, 401, 404) ;
- citoyen refusé ;
- installation (boucle, worker, `.env.example`).

Passent aussi : conseiller (16), anomalies (21), dossier (11), arabe, lint 11, sécurité suite 3 (33).

## Points à faire valider

- Choix de l'application (aucun texte) : 3 demandes par compte, une reprise, 3 s entre deux tours, le délai du
  conseiller. Ce sont des réglages, modifiables sans toucher au code.
- Arrêter ne coupe pas l'appel déjà parti au modèle : la carte graphique reste occupée jusqu'à la fin de cet appel.
  Couper l'appel demanderait un changement dans l'ai-service (fermer la requête Ollama).
- Un calcul est fait avec les droits du demandeur à l'heure du calcul. Si ses droits ou l'état du plan changent
  pendant l'attente (plan levé par exemple), le calcul finit avec « La situation ou vos droits ont changé : refaites
  la demande. ».
