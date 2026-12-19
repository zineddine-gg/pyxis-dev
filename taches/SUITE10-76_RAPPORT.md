# Suite 10, tâche 76 : P2 de la revue IHM (sélection par lot)

Branche `suite10-76-p2`, partie de `suite10-75-pco`.

La revue compte environ 200 points P2 (53 citoyen, 50 crise, 50 préparation, 51 coque et administration). Cette
tâche fait ceux qui sont sûrs et courts (textes, accessibilité, contraste, ordre des boutons, états de chargement).
Les autres sont listés dans le rapport d'intégration (`SUITE10-80_RAPPORT.md`), avec ceux qui touchent une règle.

## Lot A, citoyen
- Fenêtre d'alerte urgente : « Voir » devient le bouton principal ; « J'ai compris » passe en second.
- Pastille « En ligne » : hors ligne aussi quand le serveur ne répond plus (avant : seulement le réseau de l'appareil).
  Même chose pour l'en-tête de l'assistant (« En ligne » était écrit en dur).
- Bandeau de situation du citoyen : sous les consignes, « Où aller (abris) » et « Appeler le 14 ».
- Alertes : sans filtre ni recherche, « Aucune alerte en cours pour le moment » au lieu de « Aucune alerte ne
  correspond à ce filtre » ; boutons de filtre avec `aria-pressed` ; la carte d'alerte annonce qu'elle ouvre une fenêtre.
- Page d'accueil publique : mention « Version de démonstration » retirée de « Suivre mon signalement » (le suivi marche).
- Connexion : vidéo de fond en `preload="none"` (rien n'est téléchargé sur données mobiles avant de jouer).
- Numéros utiles : l'urgence médicale est dite sur la ligne du 14. Aucun numéro de SAMU ajouté (non confirmé).
- Champs à 16 px sur téléphone pour les formulaires citoyens (évite le zoom de Safari).

## Lot B, crise
- « Lever le plan » grisé : la raison est écrite sous le bouton (avant : info-bulle seulement).
- « Hors de contrôle » : annuler la confirmation ne s'affiche plus comme une erreur rouge.
- Interventions : catégorie traduite dans la liste.
- Demandes au PCF : le bouton « × » de retrait d'un moyen a un nom (« Retirer … »).

## Lot C, préparation
- Désignations : compteur « 9/13 désignés » dans le titre du panneau des modules.
- Veille : un bulletin « en cours » n'est plus vert ; la couleur forte reste celle du niveau (Danger).
- KPI : graphiques nommés pour un lecteur d'écran ; le bandeau de mise à jour n'est plus annoncé à chaque relecture.

## Lot D, coque et administration
- Accueil de l'administrateur : « Nouveau compte » ouvre le formulaire (avant : la liste).
- Bandeaux « préparation du semestre » : liens annoncés comme liens (`role="status"` retiré).
- Comptes : « Chargement… » pendant la lecture ; erreurs annoncées (`role="alert"`).
- Historique : « Bannir le compte » en bouton rouge (action dangereuse), plus en bouton principal.
- Mon profil : numéros d'urgence en champ téléphone, de gauche à droite même en arabe ; erreur annoncée.
- Couleur d'avertissement plus foncée en mode clair (#8a5206) pour le contraste des petites pastilles.
- Hors ligne : numéros du PCO et d'urgence en vrais boutons d'appel (48 px).

## Fichiers d'IA modifiés (à signaler à Sami)
- `frontend/src/presentation/pages/citizen/AssistantPage.tsx` : seulement la pastille « En ligne » (état réel du réseau).

## Tests (ciblés)
`test_suite2_arabe`, `test_traductions_suite5`, `test_lint_suite11`, `test_suite10_citoyen` : **31 réussis**.
Écran : `tsc` sans erreur ; `oxlint` : seulement les 2 avertissements déjà présents d'`AssistantPage`.
