# Tâche 72 : fenêtres de carte et une seule carte par vue (revue IHM)

Branche `suite10-72-cartes`, partie de `suite10-71-plan-orsec` (mêmes fichiers de textes). `main` n'est pas touché.
Affichage seulement.

## Ce qui change

Constat de Zineddine (19/12) : sur la carte des situations, les fenêtres sont « petites, pas claires, trop chargées ».

- **Fiche dans la carte** (`ProMap`, toutes les cartes de l'espace pro) : un appui sur un point ou une zone ouvre une
  fiche lisible DANS la carte (en bas sur téléphone, à gauche sur grand écran) : un titre en clair (16 px), l'état en
  texte et en couleur, deux faits au plus, un seul bouton (« Voir le plan », « Voir l'intervention », « Ouvrir »), et
  une croix pour la fermer (36 px). Un clic sur le fond de la carte la ferme. Avant, au doigt, un appui **quittait la
  carte** sans rien montrer ; à la souris, l'infobulle de survol empilait des codes.
- **Survol (souris)** : le nom seul, un peu plus grand, lisible en mode sombre.
- **Carte de la situation** : intervention « Incendie de forêt — El Kseur » (au lieu de « INT-0023 · module 1 »), état
  « Hors de contrôle » ou « En cours », le module par son nom ; plan : son libellé, la phase, le type, « Critique » ou
  « Exercice » s'il y a lieu ; territoire en alerte : son nom, « Territoire en alerte », à cause de quel plan ; poste
  de commandement : emplacement et nombre de présents, sans la liste des numéros de modules.
- Le choix d'une zone dans le formulaire d'évacuation garde le clic direct (pas de fiche) : c'est un choix, pas une
  lecture.
- **Une seule carte par vue** (vue « Carte et postes » de l'espace du plan) : la carte des postes n'est plus dessinée
  sous la carte de la situation (les postes y sont déjà) ; le suivi en direct est replié et sa carte n'est chargée
  qu'à l'ouverture. Avant, jusqu'à 3 cartes Leaflet s'empilaient.
- **Carte citoyenne** (fenêtre « Alertes ») : textes des fenêtres agrandis (titre 16 px, détail 14 px).

## Fichiers

`frontend/src/presentation/pro/ui.tsx` (`FicheCarte`, `ProMap`), `pro.css`, `pages/SituationPage.tsx`,
`postesCarte.ts`, `postesCommandement.tsx` (`sansCarte`), `suiviGps.tsx` (`replie`), `evacuations.tsx` (`direct`),
`components/IncidentMapModal.css`, textes fr/ar dans `application/i18n/espacePlan.ts`.

## Points à valider

1. Dans la vue « Carte et postes », la case « Afficher le trajet » de la carte des postes n'apparaît plus (la carte des
   postes n'est plus dessinée). Elle reste dans la lecture du plan (tiroir).
2. Les autres pages gardent leur carte (zones, évacuations, alertes du module) avec la nouvelle fiche ; leur
   regroupement en une seule carte par page est dans les P2.
