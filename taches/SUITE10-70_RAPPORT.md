# Tâche 70 : zone d'évacuation proposée par l'IA, décidée par l'autorité

Branche `suite10-70-zone-evacuation-ia`, partie de `suite9-69-integration` (`9e4acef`). `main` n'est pas touché.
Décision 1 de Zineddine (19/12). Tout ce qui suit est un **choix de l'application, à écrire dans l'OC-15** : pour les
zones à risque, on suit ThinkHazard et le raisonnement de l'IA, pas les textes réglementaires.

## Ce qui est prêt

### Proposition

- Quand l'autorité (P/APC, wali, ou son représentant en cours) **accepte une demande de déclenchement** pour C1, C2,
  C4, C5, C6 ou C9, le formulaire d'évacuation arrive **pré-rempli** : la zone est déjà sur la carte (cercle ou zone à
  risque saisie), avec sa **raison écrite** au-dessus.
- Même chose quand l'autorité **décide une évacuation pendant le plan** (onglet Évacuations de l'espace du plan, page
  Évacuations), et une route existe pour le **déclenchement direct** (centre du territoire).
- L'autorité **garde** la zone (rien à faire), la **modifie** (déplace le centre, change le rayon, choisit une autre
  zone) ou la **refuse** (bouton « Refuser la proposition » : la carte se vide et elle trace elle-même ; « Reprendre la
  proposition » la remet). Rien n'est évacué sans le bouton du formulaire, comme avant.
- **La zone reste obligatoire** pour C1, C2, C4, C5, C6 et C9 (L3) : la proposition remplit le formulaire, elle ne
  remplace pas la décision.
- **Aucun motif ni aucune consigne pré-choisis** (décision 7) : la proposition ne touche que la zone.
- **Exercice** : la proposition est coupée (409, IA d'aide muette du lot 1). L'écran le dit et l'autorité trace
  elle-même. Le serveur refuse aussi une zone marquée « proposée par l'IA » sur un plan d'exercice.
- **Service d'IA éteint, lent, injoignable ou réponse non conforme** : proposition par les règles, titrée « Zone
  proposée par les règles », avec une phrase qui dit pourquoi.

### Niveau du risque : ThinkHazard

- Copie locale `backend/app/modules/zone_evacuation_ia/thinkhazard_bejaia.json`, datée (récupérée le 19/12/2026,
  données 2020). `37883` marche bien comme `division_code` (réponse JSON vérifiée le 19/12).
- Béjaïa : feu de forêt et glissement de terrain **élevés** ; crue, séisme, pénurie d'eau, chaleur extrême **modérés** ;
  inondation urbaine et tsunami **faibles** ; submersion côtière, volcan, cyclone : pas de donnée.
- Type → aléas : C1 → séisme et glissement de terrain ; C2 → crue et inondation urbaine ; C3 → chaleur et pénurie d'eau ;
  C4 → feu de forêt. Le plus élevé est retenu. C5 à C10 : pas d'aléa ThinkHazard, « donnée manquante ».
- Citation à l'écran et dans la raison : « ThinkHazard (GFDRR), données 2020 » (licence CC-BY).
- Mise à jour : `python backend/scripts/maj_thinkhazard.py` sur une machine qui a internet (l'application, elle, ne lit
  que la copie locale). Le jeu « glissement de terrain » n'est pas téléchargé : seul le niveau renvoyé sert.
- Wilaya autre que Béjaïa : « donnée manquante : niveau du risque pour ce territoire ».

### Tracé

- Centre : le lieu du signalement de la demande (ou de son intervention). Sans lieu, le centre du territoire, et c'est
  dit (« déplacez-le sur le lieu exact »).
- Zone à risque saisie, du même type, qui contient le lieu : proposée telle quelle.
- Sinon un cercle. Rayon de base par type (C1 500 m, C2 400 m, C4 1 000 m, C5 800 m, C6 2 000 m, C9 600 m…), multiplié
  par le niveau ThinkHazard (très faible 0,6 ; faible 0,8 ; modéré 1 ; élevé 1,5), arrondi à 50 m. **Ces rayons sont
  des ordres de grandeur de prudence, à faire valider** (point 1 ci-dessous).
- Cartes ONS d'El Kseur : distance au cours d'eau le plus proche (C2 : la zone va jusqu'à lui + 200 m s'il est à moins
  de 1,5 km), nombre de constructions numérotées et équipements (écoles, santé…) dans le cercle, lieux nommés proches
  (remis à l'IA, jamais inventés). Le serveur Docker monte `frontend/public/cartes` en lecture seule
  (`CARTES_ONS_DOSSIER`).
- Données manquantes dites : relief (absent des cartes ONS), contour du massif forestier (C4), lieu exact, zone à
  risque du type, cartes ONS hors d'El Kseur.

### Ce que le serveur vérifie sur la réponse de l'IA

Tout écart → les règles répondent : nom de lieu cité qui ne vient pas des données remises (**jamais de lieu inventé**),
zone inconnue, centre à plus de 10 km du lieu, rayon hors bornes (50 m à 20 km), raison absente ou hors longueur, mode
inconnu. L'IA ne reçoit ni nom de personne, ni téléphone, ni la description du citoyen.

### Traçabilité

- Chaque proposition est journalisée (`ZONE_EVACUATION_PROPOSEE` : origine, mode, rayon).
- L'évacuation garde l'origine de sa zone (`zone_origine` : `ia_gardee`, `ia_modifiee`, `ia_refusee`,
  `regles_gardee`, `regles_modifiee`, `regles_refusee`, `manuelle`) et la raison de la proposition (`zone_raison`),
  affichées dans le tiroir de l'évacuation. Le journal `EVACUATION_DECIDEE` porte aussi `zone_origine`.

## Routes, tables, colonnes, réglages

- `GET /api/zone-evacuation/demandes/{id}` (autorité qui traite la demande ; 403, 404, 409 si déjà traitée ou exercice)
- `GET /api/zone-evacuation/plans/{id}` (autorité du plan ; mêmes droits que le formulaire d'évacuation)
- `GET /api/zone-evacuation/declenchement?type_code=` (autorité du territoire)
- Colonnes ajoutées : `evacuations.zone_origine`, `evacuations.zone_raison` (`_ADDED_COLUMNS`). Champs facultatifs
  `zone_origine` et `zone_raison` dans `EvacuationIn` (acceptation, déclenchement, évacuation pendant le plan).
- Réglages : `ZONE_IA_ACTIVE` (faux par défaut), `ZONE_IA_URL`, `ZONE_IA_DELAI_SECONDES`, `CARTES_ONS_DOSSIER`
  (`.env.example`, `docker-compose.yml`).
- Aucun événement de notification ajouté.

## Fichiers liés à l'IA (pour prévenir Sami)

- Nouveaux : `backend/app/modules/zone_evacuation_ia/` (`service.py`, `modele.py`, `regles.py`, `thinkhazard.py`,
  `ons.py`, `router.py`, `schemas.py`, `thinkhazard_bejaia.json`), `backend/scripts/maj_thinkhazard.py`.
- Patch pour `ai-service` (absent de ce dépôt) : `taches/PATCH_EQUIPE_ZONE_IA.md` (route
  `POST /proposer-zone-evacuation`, contrat, consignes de l'invite).
- Non touchés : `assistant_ia`, `rag`, `conseil_ia`, `proposition_ia`, `AssistantPage`.

## Écrans

- `frontend/src/presentation/pro/evacuations.tsx` : bloc « Zone proposée » dans `FormulaireEvacuation`, origine et
  raison dans le tiroir. `pages/DemandesPage.tsx` : la proposition pour la demande. Textes fr/ar :
  `application/i18n/suite10Zone.ts`.

## Tests

`backend/tests/test_suite10_zone_evacuation_ia.py` (ThinkHazard, règles, proposition par les règles, zone saisie, centre
du territoire, type sans aléa, droits et exercice, réponse de l'IA relue, réponses non conformes, IA injoignable,
décision gardée et tracée, zone à la main, exercice, déclenchement direct), avec les voisins
`test_evacuations.py`, `test_alerte_evacuation_l3.py`, `test_l3_relecture.py`, `test_suite2_arabe.py`.
Résultat : `test_suite10_zone_evacuation_ia.py` **19 réussis** ; voisins (`test_evacuations`, `test_alerte_evacuation_l3`,
`test_l3_relecture`, `test_suite2_arabe`, `test_documentation_lots`, `test_anomalies_evacuation_ia`) **75 réussis**.
Écran : `tsc` sans erreur, `oxlint` sans nouvel avertissement.

## Points à valider

1. **Rayons de base et facteurs du niveau** (`regles.py`) : choix de prudence sans source. À relire avec la Protection
   civile.
2. La copie ThinkHazard porte sur la division « Béjaïa » (37883) : elle est appliquée à toute la wilaya. Une copie par
   commune demanderait les codes de chaque division (ThinkHazard ne descend pas plus bas que la daïra ou la wilaya).
3. La raison écrite par l'IA est en français ; sa version arabe dépend du patch (`raison_ar`). Sans elle, l'écran arabe
   montre le texte français, avec une phrase qui le dit. La raison gardée sur l'évacuation est en français.
4. Le serveur vérifie les noms cités dans `lieux_cites`, pas chaque mot de la raison : l'invite doit exiger que tout
   nom écrit soit dans `lieux_cites` (patch).
5. Écrire dans l'OC-15 : « pour les zones à risque, l'application suit ThinkHazard et le raisonnement de l'IA, pas les
   textes réglementaires » (choix de Zineddine du 19/12).
