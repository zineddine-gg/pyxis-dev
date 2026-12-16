# Suite 7, tâche 49 : corriger le type du signalement d'après la photo

Branche `suite7-49-type-photo`, partie de `suite5-36-integration` : il n'y a ni `suite6-48-integration` ni aucune
branche `suite6-*` sur le dépôt (vérifié le 16/12). Les règles « de la suite 6 » citées par la consigne ne sont donc pas
dans le code ; j'ai suivi `CONSIGNES.md` et les règles des suites 1 à 5.

## Constat

Un citoyen signale « Incendie de forêt » avec une photo d'inondation : le bloc « Ce que l'IA voit sur la photo » affiche
l'écart, mais rien ne permettait de corriger. La confirmation permettait déjà de changer le type (OC-11), mais seulement
au moment de confirmer, et sans motif ni historique.

## Ce qui est fait

### Serveur
- Route `POST /api/signalements/{id}/corriger-type` (permission `signalement:valider`), corps
  `{categorie, motif, precision}` :
  - **seul le PCO de la Protection civile** (responsable du module 1) qui voit le signalement : citoyen, agent, PCF,
    autorité → 403 ; PCO d'un autre module → 403 ; PCO d'une autre commune → 404 (il ne le voit pas) ;
  - signalement **rejeté ou clos** → 409 ; même type → 409 ;
  - type hors de la liste des 17 types proposés aux citoyens → 422 (jamais de texte libre) ;
  - motif hors liste → 422 ; précision de plus de 300 caractères → 422.
- Motifs prédéfinis (`MOTIFS_CORRECTION_TYPE`, fr + ar) : photo, appel de vérification, constat sur place. Précision
  facultative, dictable à l'écran.
- Nouvelle table `corrections_type_signalement` (créée au démarrage, pas de colonne ajoutée) : ancien type, nouveau
  type, auteur, heure, motif, précision. Jamais effacée ; la précision est vidée à l'anonymisation (loi 18-07, elle peut
  citer quelqu'un).
- Journal : `SIGNALEMENT_TYPE_CORRIGE` (ancien et nouveau type, catégories, motif, statut) et, après une alerte
  confirmée, `MODULES_ALERTES_CORRECTION` (modules prévenus, modules plus concernés).
- Historique : `corrections_type` dans la fiche des modules (`AlerteModuleOut`) ; `type_corrige` (vrai/faux) dans toutes
  les fiches. Le citoyen voit le nouveau type et la mention « Type corrigé par la Protection civile », sans le nom du PCO
  ni l'historique.
- Suites qui dépendent du type :
  - **avant la confirmation**, seule la Protection civile a l'alerte : rien d'autre ne part ; c'est le nouveau type qui
    décide des modules à la confirmation ;
  - **après la confirmation**, les modules de la case « Intervention » du nouveau type qui n'avaient pas encore l'alerte
    reçoivent le même « préparez-vous » qu'à la confirmation (`ALERTE_CONFIRMEE`, texte « Type corrigé par la
    Protection civile… ») ; les modules prévenus avec l'ancien type qui ne sont plus dans la case reçoivent le nouvel
    événement `ALERTE_NE_CONCERNE_PLUS` (ajouté à la fin de `Evenement`). Même catégorie (inondation → submersion
    marine, toutes deux C2) : personne n'est dérangé ;
  - zone surveillée et consignes : elles se lisent d'après la position et le type au moment de la lecture, rien à
    relancer ;
  - **rien d'autre** : ni renfort, ni intervention arrêtée ou lancée, ni statut, ni gravité.
- L'IA ne corrige jamais seule : l'analyse donne seulement `types_proposes` et `peut_corriger_type` dans sa vue.
- Exercice : le marqueur d'exercice d'un signalement ne dépend pas de son type (`plans/perimetre.py`), il reste après la
  correction (notifications et journal), vérifié par un test.
- 6 messages en arabe ajoutés (`messages_ar.py`).

### Écran
- Dans `AnalysePhotoBloc.tsx`, sous l'écart : bloc « Corriger le type du signalement », visible seulement si
  `peut_corriger_type` (PCO de la Protection civile, signalement ni rejeté ni clos). Un bouton
  **« Corriger le type : Inondation »** par type proposé, plus **« Autre type… »** (liste des 17 types, en français et en
  arabe). Puis les trois motifs en boutons, la précision dictable, et « Corriger en « … » ». Rien n'est choisi d'avance.
- Fiche du signalement (côté modules) : « Historique du type » dans « Plus de détails ».
- Fiche du citoyen : « Type corrigé par la Protection civile ».
- Textes dans `application/i18n/suite7.ts` (fr et ar), dont les 17 types en arabe.

## Tests

`backend/tests/test_suite7_type_photo.py` (17 tests) : bouton proposé sans rien changer (l'IA ne corrige pas), autres
comptes sans bouton, droits (citoyen, PCF, agent, autorité, autre module, autre commune), valeurs refusées, rejeté et
clos, historique et journal, vue du citoyen, avant confirmation, modules prévenus et informés après confirmation, même
catégorie, exercice, anonymisation, listes de l'écran identiques à celles du serveur (fr et ar).

Test de la suite 5 modifié (`test_suite5_ecran.py`) : il interdisait toute action sur le signalement depuis le bloc de
l'analyse ; il vérifie maintenant que la seule action est `corrigerType` (jamais confirmer ni rejeter).

Résultats en local : tests ciblés et voisins (signalements, arabe, routes ouvertes, analyse des photos, données
personnelles, tests qui lisent l'écran) : tous passent. `tsc` et `oxlint` : aucune erreur (2 avertissements anciens dans
`AssistantPage`, non touchée).

## Points à faire valider

1. **Types proposés d'un clic** (`TYPE_PROPOSE`, choix de l'application) : seulement les éléments qui désignent un seul
   type sans hésiter (feu → incendie de forêt, inondation, glissement de terrain, accident de véhicules → accident de la
   route, pollution, neige ou verglas → froid, arbre ou poteau tombé → tempête). Bâtiment ou route effondrée, fumée,
   pont : plusieurs causes possibles, le PCO passe par « Autre type… ». Feu en ville ou usine : le bouton propose
   « incendie de forêt », le PCO peut choisir « accident industriel » dans la liste.
2. **Le bouton n'apparaît que s'il y a un écart.** Sans photo ou sans écart, le type se corrige toujours à la
   confirmation, comme avant (sans motif ni historique). Faut-il aussi un bouton hors écart ?
3. **Quel PCO** : tout PCO du module 1 qui voit le signalement (pas seulement celui qui l'a confirmé).
4. **Modules qui ne sont plus concernés** : ils sont informés mais gardent l'alerte dans leur liste (historique), et une
   intervention déjà lancée par renfort continue. Faut-il retirer l'alerte de leur liste ?
5. **Le citoyen n'est pas notifié** de la correction (la consigne dit « ne déclenche rien d'autre ») ; il la voit dans
   sa fiche.
6. **Libellés des types en arabe** (`s7.evt.*`) : à faire relire. La liste des types du tiroir de confirmation existant
   reste en français (libellés du serveur) ; je ne l'ai pas changée.
