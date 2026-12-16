# Suite 7, tâche 50 : l'IA prépare la réponse (agents, tâches, renforts), le PCO décide

Branche : `suite7-50-ia-propose-moyens` (partie de `suite7-51-cachet-signature`, elle-même partie de `suite7-49-type-photo`).

## Ce qui est fait

- **Panneau « Proposition de l'IA »** dans la fiche d'une alerte (page Alertes du module), avec le bandeau
  « Aide à la décision : c'est vous qui décidez ». Il s'affiche pour le PCO quand le signalement est confirmé ou en
  intervention, et seulement si le PCO peut faire partir son module (Protection civile, intervention déjà ouverte par
  son module, ou alerte qu'il a prise en charge). L'ancien bloc « Mesures proposées par l'IA » (phrases tirées des
  documents) reste visible avant la confirmation seulement.
- **Contenu de la proposition** :
  1. *Agents de mon module* : un nombre donné par le modèle ; le **serveur** met les noms, parmi les agents **libres**
     (disponibles, sans mission ouverte, même module, même commune), les plus proches d'abord quand leur dernière
     position GPS date de moins de 30 min (sinon après, sans distance).
  2. *Tâches* : codes pris dans les missions types du module (référentiel existant `MISSIONS_TYPE`, traduit en arabe
     par l'application), avec une priorité (Tout de suite / Ensuite / Quand c'est possible).
  3. *Renforts d'autres modules* : module, nombre d'agents, types et quantités de moyens pris dans l'inventaire
     disponible du module (commune, puis wilaya).
- **Le modèle ne reçoit aucun nom ni numéro** de personne : seulement les faits (type, gravité, personnes concernées,
  éléments de la photo en listes fermées, numéro de mon module, nombre d'agents libres, tâches possibles, modules
  possibles de l'OC-11, quantités de moyens, exercice). La description écrite par le citoyen n'est pas envoyée.
- **Contrôles serveur** sur chaque ligne rendue par le modèle : module inexistant, module non prévu pour ce type
  (table OC-11), nombre supérieur aux agents libres, nombre invalide, tâche inexistante, priorité invalide, moyen
  inexistant ou non disponible, doublon, ligne illisible → ligne **retirée et comptée** par motif (affiché à l'écran).
  Rien de valable : statut « pas assez d'éléments », avec ce qui manque (type, gravité, agents libres, position,
  photo, tâches).
- **Le PCO coche ou décoche** chaque ligne, change un nom d'agent (liste des agents libres), une priorité, un nombre
  d'agents de renfort ou une quantité de moyen (listes), ajoute un agent libre, puis **valide**. La validation appelle
  les **mêmes services** que l'envoi à la main, dans une seule transaction : `InterventionService.lancer` (ou
  `affecter` si l'intervention est déjà ouverte) puis `RenfortService.demander`. Donc : un agent = une mission (409),
  droits du PCO (403), circuit des renforts L1/L4 (demande soumise au PCF, qui la transmet au PCF du module demandé,
  qui choisit ses agents). **Aucun envoi sans ce clic.**
- **IA éteinte, trop lente, injoignable ou réponse illisible** : la même proposition par règles simples (choix de
  l'application : agents selon la gravité 1 à 4, toutes les missions types du module, renforts de l'OC-11 dès la
  gravité 3), marquée « Sans IA » avec la raison.
- **Exercice** : la proposition porte le marqueur « EXERCICE » de l'objet (même règle que le reste de l'application) ;
  seules les positions GPS d'exercice servent en exercice, seules les réelles en réel ; une proposition ne se valide
  pas si le marqueur a changé entre-temps (409).
- **Avis [Utile] / [Pas utile]** avec motif prédéfini et précision dictée facultative (500 caractères), comme à la
  tâche 34.
- Tout est journalisé (`PROPOSITION_MOYENS_DEMANDEE`, `_VALIDEE` avec « modifiée par le PCO » oui/non, `_AVIS`).
- Textes de l'écran et du serveur en français et en arabe.

Routes :

| Route | Qui |
|---|---|
| `POST /api/signalements/{id}/proposition-moyens` | PCO du module dans la commune (ou à qui l'alerte a été routée) |
| `GET /api/signalements/{id}/proposition-moyens` | idem (dernière proposition de son module) |
| `POST /api/propositions-moyens/{id}/valider` | le PCO de ce module |
| `PUT /api/propositions-moyens/{id}/avis` | idem |
| `GET /api/propositions-moyens/referentiel` | comptes qui gèrent les interventions |

Nouvelle table `propositions_moyens` (créée par `create_all`, pas de colonne ajoutée à une table existante).

## Écarts entre la consigne et le code

1. **`CONSIGNES.md` dit de ne pas coder les parties IA.** Je n'ai rien touché dans `assistant_ia`, `rag` ni
   `AssistantPage`. J'ai écrit un client séparé (`proposition_ia/modele.py`) avec le **contrat** de la route
   `POST /proposer-moyens` que le pôle IA doit ajouter à ai-service (ce qu'elle reçoit, ce qu'elle rend). Tant qu'elle
   n'existe pas, `PROPOSITION_IA_ACTIVE` reste à `false` (défaut) et la proposition se fait par les règles.
2. **Seule la Protection civile demande des renforts dans le code** (`_exiger_protection_civile`). Une ligne de
   renfort proposée au PCO d'un autre module est retirée (motif « renfort réservé à la Protection civile »).
3. **Les tâches n'ont pas de route pour être attribuées aux agents.** Les tâches validées sont gardées dans la
   proposition et le journal, pas envoyées aux agents.
4. **Une demande de renfort n'a pas de champ « moyens ».** Le nombre d'agents et les moyens souhaités partent dans le
   message de la demande (« Agents souhaités : 2. Moyens souhaités : … ») ; le PCF du module demandé choisit les vrais
   moyens.
5. Il n'y a pas de suite 6 dans le dépôt, ni de tâche 44 : l'avis reprend le modèle de la tâche 34 (analyse photo).

## Points à faire valider

- Envoyer au modèle les **numéros de modules** (1 à 13) : ce ne sont pas des données personnelles, mais c'est un
  « numéro ». Je les ai gardés, sinon le modèle ne peut pas proposer de renfort.
- Les **règles sans IA** (nombre d'agents selon la gravité, renforts dès la gravité 3, 2 ou 4 agents par renfort) sont
  un choix de l'application, à confirmer par le chef de projet.
- Les tâches validées doivent-elles être envoyées aux agents (nouvelle route) ?
- Un PCO d'un autre module que la Protection civile doit-il pouvoir demander des renforts ?
- Délai donné au modèle : 20 s (`PROPOSITION_IA_DELAI_SECONDES`).

## Vérifications ici

- `tests/test_suite7_proposition_moyens.py` : **18 tests** avec un faux modèle (droits : seul le PCO du module ;
  signalement non confirmé 409 ; aucun nom ni numéro envoyé au modèle ; lignes retirées et comptées ; moyens de
  l'inventaire ; pas assez d'éléments ; renfort réservé à la Protection civile ; rien sans validation ; validation qui
  lance l'intervention et suit le circuit L1/L4 ; un agent = une mission ; validation vide ou fausse 422 ; repli
  éteinte / trop lente / illisible ; les plus proches d'abord ; exercice ; avis ; référentiel fr/ar ; écran).
- `test_suite2_arabe` et `test_suite3_securite` : verts (les routes demandent le droit « gérer les interventions »).
- Frontend : `tsc -b` sans erreur, `oxlint` sans nouvel avertissement.
- Suite complète : voir la tâche 53 (CI GitHub bloquée par la facturation du compte).
