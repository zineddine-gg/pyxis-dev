# Tâche 73 : P1 transverses de la revue IHM (sauf la couleur)

Branche `suite10-73-transverses`, partie de `suite10-72-cartes`. `main` n'est pas touché. Affichage seulement.
La couleur de marque reste le rouge de CADM (décision 5 du 19/12) : rien n'est changé sur les couleurs de marque.

## Ce qui change

- **Messages d'erreur** (toutes les pages pro) : une erreur reste affichée jusqu'à ce qu'on la ferme (croix de 36 px),
  elle est annoncée tout de suite aux lecteurs d'écran (`role="alert"`) et sa pastille est rouge (elle était verte).
  Avant, elle disparaissait au bout de 4 secondes. Une confirmation reste 6 secondes (au lieu de 4).
- **Libellés des choix** (39 endroits : gravité, motifs, évacuations, veille, réquisitions, postes…) : toucher le
  libellé ou l'aide d'un groupe de boutons ne choisit plus la première option. Les champs de saisie gardent leur
  libellé cliquable.
- **Boutons indisponibles expliqués sous le bouton** (une infobulle ne se voit pas au doigt) :
  - agent : « Terminer » sans compte rendu ;
  - missions de zone : « Terminer » et « Envoyer » ;
  - rédaction du plan : « Soumettre à l'approbation » (fiches à valider, contrôles non satisfaits — l'infobulle était
    vide dans ce cas —, procès-verbal de la commission).

Les états de chargement (« 0 alerte » pendant le chargement) et les actions placées en bas des tiroirs sont traités
écran par écran (tâches 74 et 75).

## Fichiers

`frontend/src/presentation/pro/toast.tsx`, `ui.tsx` (`Field`, `RaisonBouton`), `pro.css`, `pages/AgentPages.tsx`,
`missionsZone.tsx`, `pages/RedactionPage.tsx` ; textes fr/ar : `application/i18n/espacePlan.ts`, `sprint3.ts`.

## Points à valider

1. Une erreur reste à l'écran tant qu'on ne la ferme pas : plusieurs erreurs de suite s'empilent en bas de l'écran.
