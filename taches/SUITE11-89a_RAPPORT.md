# Suite 11, tâche 89a : chargement plus léger (P2.4)

Branche `suite11-89a-chargement-leger`, partie de `suite11-89-point-pre-rempli`. `main` n'est pas touché.

## Ce qui est fait
- **Un fichier par espace, chargé à la demande** (`React.lazy`) : accueil (landing, connexion, pages légales),
  citoyen, pro, administrateur. Les listes sont dans `presentation/espaces/*.ts` ; `App.tsx` garde les mêmes routes et
  les mêmes gardes.
- **Leaflet sort de `pro/ui.tsx`** : la carte de l'espace pro est dans `pro/carte.tsx` (contenu inchangé). `ProMap`
  reste importé de `ui.tsx` et charge `carte.tsx` la première fois qu'il s'affiche.
- **Les autres cartes aussi** (citoyen et pro) : `CarteOutils`, `CarteRisquesCommune`, `CarteZonesInterdites`,
  `IncidentMapModal`, `MiniMap`. Le code de chaque carte passe dans `…Leaflet.tsx` ; l'ancien fichier la charge à la
  demande, donc aucun écran n'a changé ses imports.
- En attendant : un cadre de la même hauteur, « Chargement de la carte… » / « Chargement… » (FR et AR).
- **Hors ligne (BF22)** : un fichier jamais ouvert avec le réseau ne peut pas s'afficher sans réseau. Deux mesures :
  - l'espace pro charge en arrière-plan, une fois l'écran affiché et le navigateur au repos, ses cartes (et les
    pages de l'administrateur pour l'administrateur), pour que le service worker les garde. Le citoyen ne télécharge
    rien de plus que ce qu'il ouvre ;
  - si un fichier manque quand même : un message « Cette page n'a pas encore été ouverte avec le réseau… » avec
    « Réessayer », au lieu d'un écran blanc (FR et AR).
- Le menu reste affiché pendant le chargement d'une page d'un autre espace.

## Résultat (construction `vite build`)
| | Avant | Après |
|---|---|---|
| Premier chargement (gzip) | 699 ko (un seul fichier de 2,6 Mo) | 340 ko (index 110 + commun 230) |
| Leaflet et fond de carte | dans le premier chargement | fichier à part (81 ko gzip), à la première carte |
| Espace pro / admin / citoyen / accueil | dans le premier chargement | 186 / 14 / 18 / 27 ko gzip |

Le plus gros reste du fichier commun : les dictionnaires FR et AR de tous les écrans. Les découper par espace serait
une prochaine étape (non faite).

## Tests
- `test_traductions_suite5`, `test_lint_suite11`, `test_pages_legales`, `test_suite4_donnees_personnelles`,
  `test_suite2_arabe` : **55 réussis**.
- `tsc -b --noEmit` sans erreur ; `oxlint` : seulement les 2 avertissements déjà présents d'`AssistantPage`.
- Pas d'essai dans un navigateur (le navigateur de test ne peut pas ouvrir un serveur local).

## Fichiers d'IA modifiés
- Aucun.

## Points à valider
- Le préchargement en arrière-plan des cartes pour l'espace pro (agents sur le terrain hors ligne) : sinon, une carte
  jamais ouverte avec le réseau ne s'affiche pas hors ligne. À garder ou à retirer ?
- À tester sur un vrai déploiement : `docker compose` sert bien les nouveaux fichiers `assets/*.js` (rien de changé
  côté serveur normalement).
