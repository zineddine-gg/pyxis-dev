# Patch pour l'équipe IA (Sami) : scénario relié au vrai exercice (suite 9, tâche 68)

Ce patch concerne le service d'IA de l'équipe (`ai-service`, route `POST /scenarios/exercice`, fichier
`ai-service/app/api/exercices.py`). Ce fichier n'est pas dans ce dépôt : rien n'y a été modifié. **Le serveur
fonctionne sans ce patch** : il convertit et filtre le scénario actuel (voir « Sans le patch »). Le patch rend
seulement le scénario plus précis.

## Ce que le serveur envoie déjà (tâche 68)

La requête garde les champs actuels et en ajoute quatre, que le service actuel ignore :

```json
{
  "type_risque": "C4 - Feux de forêts",
  "territoire": "El Kseur",
  "niveau": "commune",
  "duree_heures": 3,
  "modules_cibles": [1, 2, 3, 4, 7, 8, 10, 12, 13],
  "langue": "fr",
  "type_code": "C4",
  "modules_par_phase": {"urgence": [1, 2, 3, 4, 7, 8, 10, 12, 13], "rehabilitation": [4, 7, 8, 12, 13]},
  "phases": ["urgence", "rehabilitation"],
  "natures": ["nouveau_signalement", "aggravation", "axe_coupe", "reseau_coupe"]
}
```

`modules_cibles` (champ qui existait et que personne ne remplissait) contient maintenant les modules de la table du
type (canevas ORSEC 2022, fiche 02), urgence et relèvement réunis.

## Changements demandés dans `exercices.py` (les plus petits possibles)

1. **Modules** : remplacer la liste d'exemples du prompt par `modules_cibles` (ou `modules_par_phase`) reçu, et
   retirer de la réponse tout module qui n'est pas dans cette liste.
2. **Phases** : n'utiliser que `urgence` et `rehabilitation` (au lieu de « Alerte, Mobilisation, Intervention,
   Relèvement ou Clôture »).
3. **Réponse** : ajouter deux clés au JSON rendu, à côté des clés actuelles (qui restent pour IA1 et IA4) :

```json
{
  "signalement_depart": {"nombre_personnes": 4},
  "evenements": [
    {"nature": "aggravation", "phase": "urgence", "minutes": 30, "motif": "extension"},
    {"nature": "axe_coupe", "phase": "urgence", "minutes": 60},
    {"nature": "reseau_coupe", "phase": "urgence", "minutes": 75, "reseau": "electricite"},
    {"nature": "axe_coupe", "phase": "rehabilitation", "minutes": 30}
  ]
}
```

- `nature` : une valeur de `natures` reçu (liste fermée).
- `phase` : `urgence` ou `rehabilitation`.
- `minutes` : heure relative ; en urgence, après le démarrage de l'exercice ; en relèvement, **après le passage en
  relèvement**.
- `motif` (aggravation) : `extension`, `victimes` ou `acces`.
- `reseau` (réseau coupé) : `electricite`, `gaz`, `eau` ou `telecom`.
- `nombre_personnes` : entier de 0 à 1000.
- Aucun texte libre n'est lu dans ces deux clés : le serveur n'envoie aux joueurs que des phrases fixes.

4. **Note** : la route `POST /scenarios/evaluer-simulation` n'est plus utilisée pour l'exercice réel (la note est
   calculée par des règles côté serveur, tâche 65). Elle reste pour la simulation IA4.

## Ce que le serveur contrôle, avec ou sans le patch

- Un événement hors de la liste fermée, sans heure, au-delà de 24 heures, ou dont la nature ne touche aucun module
  prévu pour le type dans sa phase, est écarté (compté dans `etapes_ecartees`).
- En relèvement, seuls `axe_coupe` et `reseau_coupe` sont possibles (la Protection civile est libérée).
- Au plus 12 événements.
- Les modules hors de la table du type sont retirés (listés dans `modules_retires`, visibles par le pilote).

## Sans le patch

Le serveur lit le format actuel (`deroule_minute`) :

- l'étape 0 devient le signalement de départ ;
- chaque étape suivante est classée dans la liste fermée d'après ses mots (route, axe, pont : `axe_coupe` ;
  électricité, gaz, eau potable, réseau, coupure : `reseau_coupe` ; nouveau signalement, réplique : `nouveau_signalement` ;
  sinon `aggravation`) ;
- la phase vient des mots « relèvement, réhabilitation, rétablissement, clôture, retour » (sinon urgence) ;
- l'heure vient de `horaire` (T+hh:mm) ; en relèvement, la première étape compte à partir du passage en relèvement.

Si le service d'IA ne répond pas, le serveur écrit un scénario par règles (aggravation à 30 min, axe coupé à 45,
réseau coupé à 60, nouveau signalement à 90, puis axe ou réseau coupé 30 et 45 min après le passage en relèvement,
quand ces événements touchent un module du type).

## Test conseillé côté service d'IA

Pour C4 (feux de forêts), aucune réponse ne doit contenir `reseau_coupe` (modules 6, 9 et 11 absents du type) ni de
module 5, 6, 9 ou 11.
