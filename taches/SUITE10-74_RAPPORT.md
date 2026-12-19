# Suite 10, tâche 74 : espace citoyen (P1 de la revue IHM, décisions 2, 3 et 6)

Branche `suite10-74-citoyen`, partie de `suite10-73-transverses` (elle-même sur 72, 71, puis `suite9-69-integration`).

## Ce qui est fait

### Signaler un incident (lot A, décision 6)
- **Description** : facultative quand une photo est jointe ; sans photo, 10 caractères au moins. Le serveur le vérifie
  (`signalements/schemas.py`, champ `avec_photo` calculé par la route, jamais envoyé par l'écran). Une position seule
  ne suffit pas. Catégorie et commune restent obligatoires (la commune peut venir de la position, comme avant).
- **14** : bandeau « Danger immédiat ? Appelez le 14 » en tête du formulaire (lien `tel:14`).
- **Réseau faible** : ce qui est écrit est gardé dans le navigateur (brouillon), repris à la réouverture et effacé
  après l'envoi. Message réseau en clair : « Pas de connexion au serveur. Vérifiez votre réseau, puis réessayez. »
- **Position** : demandée à l'ouverture ; en cas d'échec, on renvoie vers la commune et un repère. Latitude et
  longitude sont repliées sous « Coordonnées GPS (facultatif) ».
- **Photo** : toute photo de plus de 600 Ko est réduite avant l'envoi (1 600 px, JPEG), comme la caméra intégrée.
- **Verbe** : « Signaler un incident » partout (accueil, page Alertes, formulaire). Les alertes sont celles des autorités.

### Coque et pages citoyennes
- Menu : Accueil, Alertes (2e), Consignes, Abris ; « Mes signalements » seulement une fois connecté.
- Sur mobile, barre basse fixe « Signaler » / « Appeler le 14 » sur toutes les pages citoyennes sauf le formulaire.
- Accueil citoyen : « Appeler le 14 » à côté de « Signaler un incident », sans défiler.
- Chargement : « Chargement… » au lieu de « 0 alerte », « Aucun site » ou « Aucune voie » (Alertes, Abris, Événements).
  En cas d'erreur, seul le message d'erreur s'affiche.
- Consignes : les consignes passent en premier ; la carte des zones est repliée sous « Voir la carte des zones ».
- Page d'accueil publique : bandeau en tête avec les alertes en cours (route publique, hors exercices) : nombre,
  trois lieux au plus, lien « Voir les alertes ». Rien n'est affiché si le réseau manque (pas de fausse information).
  L'exemple pédagogique de la section « Alertes » reste plus bas.
- Connexion : en arrivant depuis « Signaler » sans compte, bandeau « Connectez-vous ou créez un compte pour envoyer
  votre signalement. Danger immédiat : Appeler le 14 ».

### Inscription (décision 2)
Nom, e-mail (obligatoire, avec la raison : vous joindre et bloquer les auteurs de faux signalements), téléphone, mot de
passe (et sa confirmation), commune. La commune est **obligatoire** : choisie dans la liste ou trouvée par
« Ma position » (commune la plus proche ; la position n'est ni envoyée ni gardée). Les deux cases de la loi 18-07
restent. Il n'y avait pas d'autre champ à déplacer vers « Mes données ».

### Comptes de démonstration (décision 3)
- La liste « Comptes de démonstration » des trois écrans de connexion n'apparaît que si `VITE_MODE_DEMO=true`
  (réglage d'installation de l'écran). Absent : liste cachée. `frontend/.env.example` le met à `true` pour un poste
  de développement.
- `docs-projet/INSTALLATION_SERVEUR_FAC.md` (guide du kit serveur) : ne pas définir `VITE_MODE_DEMO` sur le serveur
  de la faculté. `frontend/README.md` le rappelle.
- Aucun mot de passe changé ; la liste `DemoAccounts` n'a pas changé.

### Correction pour la tâche 71
Les chemins `plans-reels`, `plans-exercice` (tâche 71) et `notes-exercice` (suite 9) sont ajoutés aux pages connues de
l'assistant (`assistant_ia/base/pages.py`), sinon `test_les_pages_du_menu_sont_toutes_connues` échouait.

## Fichiers d'IA modifiés (à signaler à Sami)
- `backend/app/modules/assistant_ia/base/pages.py` : trois pages ajoutées (ci-dessus). Rien d'autre dans le code d'IA.

## Tests (ciblés)
- `tests/test_suite10_citoyen.py` (7 tests : photo sans description, description obligatoire sans photo, position
  seule refusée, catégorie obligatoire, message en arabe, menu connu de l'assistant).
- Lancement : `test_suite10_citoyen`, `test_signalements`, `test_auth`, `test_suite2_arabe`,
  `test_suite8_kit_serveur`, `test_suite6_recherche` : **113 réussis, 1 échec**. L'échec
  (`test_ia_eteinte_la_recherche_marche`) échoue déjà sur `suite9-69-integration` (9e4acef), sans lien avec la tâche.
- Aussi en échec sur 9e4acef, sans lien : `test_suite6_avis.py::test_journal_et_statistiques_anonymes_exercice_a_part`.
- Écran : `tsc -b --noEmit` sans erreur ; `oxlint` : seulement les 2 avertissements déjà présents d'`AssistantPage`.

## Points à valider
1. **Commune et téléphone obligatoires côté serveur** : l'écran les exige, le serveur les accepte encore vides
   (`RegisterIn`). Les rendre obligatoires au serveur change une règle et les aides de test ; à décider.
2. **File d'attente hors ligne pour le signalement** (comme l'agent) : seul le brouillon est fait. Envoi automatique au
   retour du réseau à décider.
3. **Consignes sans commune** : la revue propose les consignes par type de risque même sans commune choisie ; il faut
   une route publique des consignes par type. Non fait.
4. **Mot de passe en un seul champ** (avec « afficher ») au lieu de deux : non fait, la décision 2 n'en parle pas.
