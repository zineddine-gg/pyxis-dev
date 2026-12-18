# Tâche 67a : outils métier des modules 4, 7, 12, 2 et 8

Branche `suite9-67a-outils`, partie de `main` (`77de071`). `main` n'est pas touché. Rien des lots 0 et 1 n'est
modifié (verrou des modules, signalement d'exercice, circuit réel, bandeau EXERCICE, IA d'aide muette, journal
horodaté). Le code du service IA de l'équipe n'est pas touché.

Chaque outil est un **choix de l'application, à écrire dans un futur OC**. Les champs sont vides et remplis par le
module : aucun nom de site, de route, de service ou de numéro n'est pré-rempli ni inventé (décision 7 du 18/12).

## Ce qui est prêt

### Module 4 : communiqués validés par l'autorité

- 6 modèles fermés, en français et en arabe, avec des champs vides `{cle}` que le module remplit : évacuation (lieu,
  point de rassemblement), site d'hébergement ouvert (site), route fermée (axe, déviation), numéro utile (service,
  numéro), retour à la normale (service, lieu), **démenti d'une rumeur** (rumeur, information exacte). Aucun chiffre
  ni nom dans les modèles.
- Le PCF ou le PCO du module 4, mobilisé et non libéré, rédige un communiqué (texte rendu par le serveur, aperçu à
  l'écran), et peut demander l'envoi par SMS. Il part **à valider** : l'autorité du plan est prévenue
  (`COMMUNIQUE_A_VALIDER`).
- **Q6.1 (réponse recommandée appliquée : oui)** : seule l'autorité du plan (P/APC, wali, ou son représentant en
  cours) valide ou refuse. Refus avec un motif fermé (information inexacte, pas encore annonçable, à reformuler, déjà
  annoncé, autre + précision obligatoire).
- Validé : le communiqué part aux citoyens actifs des communes du plan, dans l'application
  (`COMMUNIQUE_OFFICIEL`), et par SMS s'il a été demandé (voir points à valider). Le module 4 est prévenu de la
  décision (`COMMUNIQUE_DECIDE`).
- **Exercice** : un communiqué validé n'est envoyé à **aucun** citoyen (le circuit se fait jusqu'à la validation).

### Module 7 : sites sur la carte, reliés à l'évacuation

- **Q6.2 (réponse recommandée appliquée : oui)** : les sites et leur capacité restent saisis à la main par le PCF du
  module 7 avec la référence du document obligatoire (écran L6 existant, inchangé).
- Nouveau : le PCF du module 7 **place un site sur la carte** (latitude, longitude ; colonnes ajoutées par
  `_ADDED_COLUMNS`). Route `PUT /api/hebergement/sites/{id}/position`.
- Le module 7 oriente une **évacuation décidée** vers un **site ouvert** pour le plan, avec le nombre de personnes
  prévues (0 à la capacité du site). Un même lien ne peut pas être fait deux fois (409). Il peut retirer un lien.
- Capacité et occupation : reprises de L6 (ouverture, occupation, fermeture par le module 7), affichées sur la carte
  (vert : ouvert).

### Module 12 : rotations de transport vers les sites

- Rotation : site d'arrivée (ouvert pour le plan), évacuation décidée (facultative), lieu de départ, personnes,
  véhicules. États : prévue → en route → arrivée, ou annulée avec un motif fermé (plus nécessaire, véhicule
  indisponible, axe coupé, site plein, autre + précision).

### Modules 2 et 8 : état d'un axe avec la consigne au citoyen

- Le module trace l'axe sur la carte (2 à 50 points), lui donne un nom, un état (fermé, dévié, dégagé) et une consigne
  au citoyen prise dans une liste fermée selon l'état (fermé : éviter l'axe, laisser passer les secours ; dévié :
  suivre la déviation ; dégagé : circulation rétablie). Dévié : la déviation est obligatoire ; sinon elle est vidée.
- Seul le module qui a tracé l'axe change son état.

### Droits (contrôlés côté serveur)

- **Seul le module concerné écrit** : PCF ou PCO du module, de son territoire, module mobilisé sur le plan et non
  libéré (sinon 403 ou 409 « Votre module est libéré »). Plan levé : 409, lecture seule.
- **L'autorité et la PC lisent** : l'autorité du plan, le PCF et le PCO du module 1, et chaque module concerné pour son
  outil. Autres comptes : 403. Route `GET /api/plans/{id}/outils/droits` : ce que le compte lit et écrit (l'écran s'en
  sert pour n'afficher que ses sections).
- **Le citoyen voit seulement ce qui le concerne** : `GET /api/situation/outils` rend, pour sa commune et un plan réel
  seulement, les communiqués envoyés (20 derniers), les sites ouverts (nom, position, places libres) et les axes
  fermés ou déviés avec leur consigne. Rien pendant un exercice.
- Chaque action est journalisée (`COMMUNIQUE_REDIGE`, `COMMUNIQUE_VALIDE`, `COMMUNIQUE_REFUSE`, `AXE_ETAT`,
  `ROTATION_PREVUE`, `ROTATION_PARTIE`, `ROTATION_ARRIVEE`, `ROTATION_ANNULEE`, `EVACUATION_ORIENTEE_SITE`,
  `EVACUATION_ORIENTATION_RETIREE`, `HEBERGEMENT_SITE_POSITIONNE`).
- Tous les messages d'erreur et de notification ont leur version arabe (`messages_ar.py`).

### Écrans (français et arabe)

- Nouvelle vue **« Outils des modules »** dans l'espace du plan (autorité : Remontées ; PCF : Remontées ; PCO :
  Terrain) et dans le suivi du plan. Elle s'affiche pour l'autorité et pour les PCF et PCO des modules 1, 2, 4, 7, 8
  et 12 ; à l'intérieur, chaque section suit les droits rendus par le serveur.
- Communiqués : modèle en puces, champs, aperçu, case SMS ; valider ou refuser (motif en puces, précision dictée).
- Axes : carte (clic pour tracer), état et consigne en puces, déviation ; liste avec la consigne en fr ou ar.
- Sites : carte des sites (le PCF du module 7 choisit un site puis clique sur la carte) ; orientation d'une évacuation.
- Rotations : site ouvert et évacuation en puces, départ, nombres ; boutons Départ, Arrivée, Annuler (motif).
- Notifications : `COMMUNIQUE_A_VALIDER` et `COMMUNIQUE_DECIDE` ouvrent l'onglet « Outils des modules ».
- Page des alertes du citoyen connecté : section **« Informations des autorités »** (communiqués, carte des sites
  ouverts et des routes à éviter, places libres, consignes).

### Fichiers

- Serveur : `backend/app/modules/outils_metier/` (models, acces, service, schemas, router), `hebergement`
  (position), `core/database.py` (colonnes), `notifications/service.py` (3 événements à la fin de l'énumération),
  `core/messages_ar.py`, `main.py`.
- Écrans : `domain/outilsMetier.ts`, `data/outilsMetierApi.ts`, `application/outilsMetier.ts`,
  `presentation/pro/outilsMetier.tsx`, `presentation/components/CarteOutils.tsx`,
  `presentation/components/OutilsCitoyenSection.tsx`, `application/i18n/suite9Outils.ts`, et le branchement de
  l'onglet (suivi, espace du plan, notifications, bip).
- Documentation : `docs-technique/LOTS_L1_L6.md` (section « Suite 9, tâche 67a » : routes, tables, colonnes).

## Tests

`backend/tests/test_suite9_outils_67a.py` (10 tests) : modèles sans donnée inventée ; circuit complet d'un communiqué
(rédaction, prévenance de l'autorité, validation, envoi aux citoyens de la commune seulement) ; SMS demandé et démenti
refusé avec motif ; communiqué d'exercice jamais envoyé ; position d'un site et lien avec une évacuation (capacité,
doublon, site fermé) ; rotations (états, annulation avec motif, site non ouvert) ; axes (consigne liée à l'état,
déviation, seul le module auteur change) ; lecture seule après la levée et hors territoire ; route des droits ;
messages arabes. Les listes de routes des tests de sécurité et la documentation des lots sont à jour.

Résultats locaux (la CI est bloquée) :

- Tests voisins (sécurité, documentation, arabe, hébergement, SMS, main courante, évacuations, pages légales…) :
  tous passent après les corrections.
- `npx tsc -b --noEmit` : aucune erreur. `npm run lint` : 2 avertissements, ceux d'`AssistantPage` déjà présents.
- `npm run build` : échoue sur `@fontsource/manrope` absent du `node_modules` local (il faut `npm ci`, non lancé).
- Suite complète du serveur (`pytest -n 3`) : **1 499 passent, 7 ignorés, 2 échouent**. Les 2 échecs existaient déjà
  et ne viennent pas de cette tâche : `test_lint_suite11::test_ai_assistant_is_untouched` compare au `main` local
  périmé de la machine, et `test_suite6_integration::test_patch_equipe_reflete_le_code_de_la_branche` échoue aussi
  sur `main` (`77de071`).

## Points à faire valider

1. **Texte du communiqué dans la notification** : la notification et le SMS reprennent le texte français ; la
   version arabe de l'écran du citoyen reprend le gabarit arabe avec les champs tels que le module les a écrits (il
   les écrit une fois, souvent en français).
2. **SMS** : un communiqué avec SMS passe par l'événement `CONSIGNES` (déjà dans la liste des SMS par défaut), pour ne
   pas toucher aux réglages de la passerelle. Effet : chez le citoyen, ce communiqué fait aussi sonner l'alerte comme
   des consignes. Sans SMS, c'est `COMMUNIQUE_OFFICIEL` (bip court). Le vrai envoi SMS n'a pas été testé.
3. Seul le module qui a tracé un axe le change (le module 2 ne change pas un axe du module 8).
4. L'arrivée d'une rotation ne met pas à jour l'occupation du site : le module 7 la tient lui-même (L6).
5. Les outils sont journalisés mais n'écrivent pas dans la main courante (aucune catégorie existante n'y correspond).
6. Le citoyen voit le nombre de places libres d'un site ouvert (capacité moins occupation).
7. Limites (choix de l'application) : 200 caractères par champ, 50 points par axe, 2 000 personnes et 200 véhicules
   par rotation, 20 communiqués dans la vue du citoyen.
8. Aucune notification pour les axes et les rotations (les écrans ouverts se mettent à jour) ; le citoyen les voit
   dans sa page des alertes.
9. Vue « Outils des modules » : modules 1, 2, 4, 7, 8 et 12 ; elle grandira avec la tâche 67b.
