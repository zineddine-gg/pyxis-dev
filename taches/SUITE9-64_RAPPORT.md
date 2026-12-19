# Tâche 64 : référentiel des actions attendues par catastrophe

Branche `suite9-64-attendus`, partie de `main` (`77de071`). `main` n'est pas touché. Rien des lots 0 et 1 n'est
modifié (verrou des modules, signalement d'exercice, bandeau EXERCICE, IA d'aide muette, journal horodaté).

## Ce qui est prêt

### Le référentiel : `backend/app/modules/exercices/attendus.py`

- **160 actions attendues** (117 en urgence, 43 en relèvement), chacune avec un code stable (`U-M06-01`, `R-AU-04`…),
  sa phase (codes `urgence` / `rehabilitation`), son module (ou l'autorité), **qui la fait** (`autorite`, `pcf`,
  `pco`, `agents`, `pc_demande`), **à quel moment** (ordre dans le déroulé, délai indicatif réglable et l'événement
  d'où il court), un contrôle (ce que la note de la tâche 65 cherchera dans les tables), le texte en français et en
  arabe, et ses sources.
- **Sources** : 244 citations, chacune avec le fichier, le repère (fiche, article) et une courte phrase du texte :
  canevas ORSEC commune 2022 (fiche 05, fiche 06, fiche 07د missions de chaque module, fiche 08) 139 fois,
  décret 19-59 90 fois, loi 24-04 15 fois. Un test vérifie que chaque phrase citée se trouve bien dans le fichier.
- **Ce qui n'est écrit nulle part** porte « choix de l'application » (11 actions sans aucune source, et tous les
  délais, l'accusé d'évacuation, le compte rendu par phase, la forme « à la demande de la PC »). Liste plus bas.
- **Décision 6 du 18/12** appliquée : en urgence, les modules 2 à 13 n'ont pas de tâche autonome. Leurs missions de
  terrain sont des actions « à la demande de la PC » (55 actions) ; il leur reste le socle (s'engager, préparer agents
  et moyens, accuser une évacuation, rendre compte). Seuls les modules 4 (communication, textes validés par l'autorité)
  et 13 (recensement des dégâts) ont des actions du PCF, car le canevas les leur donne directement.
- **Décision 1** : seuls les modules prévus pour le type sont concernés. Le référentiel lit la table types → modules de
  l'application (`seed.TYPES`) et ne la change pas.
- La liste « à la demande de la PC » d'un module (`demandes_possibles(module, type)`) sera la liste fermée de la
  tâche 66 (exemples du cahier : module 6 « couper le gaz du secteur », module 9 « citerne d'eau », module 8
  « dégager l'axe »).

### Déroulés types

- **Complets pour C1 (séisme), C2 (inondation), C4 (feux de forêts)** : du signalement (`U-M01-01`, confirmer) à la
  levée et au rapport de l'art. 48 (`R-AU-04`), module par module, avec les actions propres au type (C1 : recherche
  sous les décombres, vérification des bâtiments ; C2 : pompage, axes inondés ; C4 : pistes forestières, points
  d'eau). C1 : 138 étapes, C2 : 103, C4 : 103.
- **Plus courts pour C3 et C5 à C10** : le même socle et la chaîne d'alerte, mais une seule mission par module et par
  phase (C8 : 54 étapes, C7 : 66…).

### Routes en lecture seule

- `GET /api/exercices/attendus?type_code=&module=&phase=` : les actions, filtrées.
- `GET /api/exercices/attendus/deroule/{type_code}` : le déroulé du type, dans l'ordre.
- Ouvertes à l'autorité (P/APC, wali), au SG, aux PCF et à l'administrateur (permissions existantes
  `EXERCICE_LIRE`, `EXERCICE_AVIS`, `REFERENTIEL_GERER` ; aucune nouvelle permission). Les autres (responsables,
  agents, citoyens) reçoivent 403. Type inconnu → 404 (message en arabe déjà présent), filtre faux → 422. Chaque
  action donne son délai en minutes selon les paramètres du moment.

### Délais réglables

- 7 nouveaux délais dans les paramètres (colonnes ajoutées par `_ADDED_COLUMNS`, pas d'Alembic), réglables par
  l'administrateur dans **Paramètres → « Délais indicatifs des actions attendues »** (français et arabe), bornés côté
  serveur. Valeurs par défaut, choix de l'application : confirmer un signalement 10 min, lancer l'intervention 10 min,
  agents sur place 30 min, hors contrôle 15 min, engagement d'un module 30 min, accusé d'évacuation 15 min, exécuter
  une demande de la PC 30 min.
- Les autres actions reprennent les délais qui existaient déjà (relance, points de situation, interdiction, compte
  rendu, appel sans réponse, renforts).

## Comparaison de la table types → modules avec la fiche 02 du canevas (décision 2 : rien n'est changé ici)

| Type | Canevas, fiche 02 (urgence) | Application | Écart |
|---|---|---|---|
| C1, C3, C5, C6, C7, C8 | — | — | identiques |
| C2 inondation | les 13 modules | 1, 2, 3, 5, 6, 7, 8, 9, 12 (DPC) | manquent 4, 10, 11, 13 |
| C4 feux de forêts | tous sauf 5 | 1, 2, 3, 4, 7, 8, 10, 12, 13 (DPC) | manquent 6, 9, 11 |
| C9, C10, relèvement (2ج) | illisibles dans le texte extrait | — | à vérifier sur l'image du PDF |

## Tests (lancés ici, la CI étant bloquée)

- `tests/test_suite9_attendus.py` : **16 réussis**. Chaque type a au moins une action par module mobilisé et par
  phase ; aucun module non mobilisé n'a d'action ; toutes les phrases citées sont dans leur fichier ; ce qui n'a pas
  de source est marqué ; décision 6 ; déroulés C1, C2, C4 complets et dans l'ordre ; déroulés courts ; droits de
  chaque rôle ; filtres et erreurs ; délais réglés par l'administrateur (bornes, 403 pour un autre rôle).
- Tests voisins : `test_suite3_securite`, `test_users`, `test_exercices_veille_l6`, `test_points_situation`,
  `test_admin_wilaya` : **79 réussis** (`test_admin_wilaya` liste toutes les clés des paramètres : les 7 délais y sont
  ajoutés).
- Suite complète du backend (`pytest -n 3`, sur `c0315ca`) : **1502 réussis, 7 ignorés, 5 échecs**. Trois venaient
  de la tâche et sont corrigés depuis : le message « types inconnus : {0} » sans version arabe (`04535da`), les deux
  routes du référentiel absentes de la documentation des lots (`16e2663`), et l'ordre des textes de la suite 9 dans
  `i18n/index.ts`, qui doivent venir avant ceux des pages légales (`6e2e32a`) ; ces trois fichiers de tests et
  celui de la tâche repassés ensuite : **44 réussis**. Les deux autres échouent sans lien avec la tâche : `test_ai_assistant_is_untouched` compare
  à ma référence locale de `main`, plus ancienne que `77de071` (il passe avec `main` = `77de071`) ;
  `test_patch_equipe_reflete_le_code_de_la_branche` échoue déjà sur `77de071`, car l'équipe a changé AssistantPage
  depuis le correctif de la tâche 59 (point à faire valider).
- Frontend : `tsc` sans erreur, `lint` avec les 2 avertissements habituels d'AssistantPage. `build` : bloqué ici
  avant mes fichiers, car la police `@fontsource/manrope` ajoutée par l'équipe dans `77de071` n'est pas installée
  dans mes dépendances. Je ne l'ai pas installée sans ton accord ; sur une machine où `npm ci` a été lancé après
  `77de071`, le build passe ce point.

## Choix de l'application (à valider)

- Les 7 délais par défaut ci-dessus.
- Couper le gaz du secteur, couper l'électricité du secteur, chercher et arrêter les fuites de gaz, couper les postes
  électriques menacés par l'eau (module 6), poser barrières et signalisation de déviation (module 8), couper ou réparer
  la conduite d'eau (module 9) : aucune mission du canevas n'en parle.
- Accusé de réception d'une évacuation par les modules 1, 2, 3, 7, 12 (L3) pour C1, C2, C4, C5, C6, C9.
- Un compte rendu par phase pour chaque module mobilisé, et son délai.
- Missions de terrain « à la demande de la PC » plutôt que tâches autonomes (décision 6), et l'adaptation d'une
  mission générale du canevas à un type précis.
- Engagement d'un module par son PCF ; agents appelés qui confirment.
- Fréquence des points en relèvement (L1) ; « la Protection civile reçoit seule chaque signalement » et l'étape
  « hors de contrôle » (OC-11) ; périmètre et consigne dans le fil de coordination ; circuit d'interdiction (OC-12).
- Chiffres seulement pour les hôpitaux et le recensement (loi 18-07).

## Points à faire valider

1. **Le cahier dit « toutes les sources dans `references/textes/` »**, mais le canevas est rangé dans
   `references/canevas/`. Le test accepte les deux dossiers. Faut-il déplacer le canevas, ou garder ce rangement ?
2. **C2 et C4** : la table de l'application suit la DPC et non la fiche 02 (voir le tableau). La décision 2 dit
   « canevas » : le changement de table est à décider et à faire dans une autre tâche.
3. **C9, C10 et la table du relèvement (2ج)** : à relire sur l'image du PDF du canevas, le texte extrait est mélangé.
4. **C8 sans le module 3** : les services vétérinaires (DSA) sont dans le module 3 au canevas ; leur absence en C8
   paraît douteuse.
5. **Passage en relèvement** : le canevas (fiche 05) prévoit un nouveau directeur des opérations ; l'application ne le désigne
   pas encore (action `R-AU-01` notée « constaté par le pilote »).
6. Les traductions arabes des actions sont celles de l'application, proches des mots du canevas, pas un texte
   officiel.
