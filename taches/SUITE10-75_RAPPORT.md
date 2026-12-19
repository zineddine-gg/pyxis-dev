# Suite 10, tâche 75 : écrans de crise (P1 du lot B, décisions 4, 7 et 8)

Branche `suite10-75-pco`, partie de `suite10-74-citoyen`.

## Ce qui est fait

### Alertes du PCO (décisions 4 et 7)
- **Confirmer** agit depuis la carte de l'alerte : petite fenêtre avec la gravité **obligatoire, rien de choisi à
  l'avance**, et un motif facultatif. Le bouton reste grisé (« Choisissez la gravité ») tant qu'elle manque. Le type
  reste celui du citoyen ; le corriger se fait dans le tiroir.
- **Rejeter** demande un motif : la liste existante (« Aucun sinistre constaté sur place », « Signalement en double »,
  « Adresse introuvable »…) ou un texte de 5 caractères au moins, comme avant.
- Le tiroir complet reste, par un 3e bouton « Détail ».
- Dans le tiroir : plus de gravité « modérée » par défaut (`useState<Gravite>(2)` retiré). « Vraie alerte » est grisé
  tant que la gravité n'est pas choisie ; « Reprendre la suggestion » reste un choix explicite. Les actions proposées
  par l'IA attendent aussi la gravité.
- Le formulaire de qualification (type, gravité, motif) passe juste sous la description et la photo ; détails, carte,
  analyse de la photo et blocs d'IA viennent ensuite.
- L'erreur d'une action s'affiche dans le pied du tiroir, au-dessus des boutons (pas hors écran sur téléphone).

### Décision 7 ailleurs (aucun motif ni gravité pré-choisis)
- Correction du type par le PCO (`AnalysePhotoBloc`) : le motif « photo » n'est plus pré-choisi ; valider attend le motif.
- Retrait d'un événement de l'historique (canevas du plan) : le motif « doublon » n'est plus pré-choisi.
- Saisie d'une catastrophe passée (canevas) : la gravité « normale » n'est plus pré-choisie.

### Autres P1 du lot B
- Évacuation décidée : bouton **« Accuser réception »** directement dans le bandeau de l'espace du plan (le détail
  reste à un appui).
- Agent : le bloc « Alerter le PCO » (hors de contrôle / très grave) passe en haut de la carte de la tâche.
- Interventions : liste triée par urgence pour tous (hors de contrôle, alerte terrain, puis gravité ; les closes en
  dernier) ; la gravité est aussi écrite en texte. Erreurs d'action dans le pied du tiroir.
- Espace du plan : un échec au premier chargement propose « Réessayer » avant « Sortir du plan ».

### Désignations (décision 8)
Aucun bouton « Remplacer » ajouté. Le seul changement : sous « Ne peut plus exercer », le nom du suppléant n° 1 qui
prendrait le commandement (ou « Aucun suppléant en fonction ») est écrit en clair au lieu d'être caché dans une
info-bulle. Règles et équipe figée inchangées.

## Fichiers d'IA modifiés
Aucun. (`AnalysePhotoBloc.tsx` affiche l'analyse de l'IA, mais seul le formulaire de correction du PCO a changé.)

## Tests (ciblés)
- `test_suite2_arabe`, `test_traductions_suite5`, `test_lint_suite11`, `test_suite10_citoyen`, `test_signalements` :
  **37 réussis**. Le serveur n'a pas changé dans cette tâche.
- Écran : `tsc -b --noEmit` sans erreur ; `oxlint` : seulement les 2 avertissements déjà présents d'`AssistantPage`.

## Reste du lot B (non fait ici)
Pastilles de nombre sur les onglets de l'espace ; regrouper les vues trop nombreuses ; une seule carte par vue avec
couches ; point de situation pré-rempli avec le dernier ; tri du tableau des modules par urgence ; coordination
(fil avant la carte) ; missions de zone gardées hors ligne ; hébergement qui reçoit le plan de l'espace ; vignettes
de photos chargées à la demande ; « Déclencher maintenant, évacuation ensuite » (règle métier).

## Points à valider
1. **Rafraîchissement quand le flux temps réel est ouvert** : couper l'interrogation toutes les 10-15 s suppose que le
   flux annonce chaque changement (alertes, interventions, plan). Je ne l'ai pas vérifié ; non changé.
2. **Gravité pour les actions proposées par l'IA** : elles attendent maintenant le choix du PCO (avant : « modérée »
   envoyée par défaut).
