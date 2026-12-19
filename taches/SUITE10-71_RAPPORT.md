# Tâche 71 : partie « Plan ORSEC » à 3 onglets et menu réduit (revue IHM)

Branche `suite10-71-plan-orsec`, partie de `suite9-69-integration` (`9e4acef`). `main` n'est pas touché. Affichage
seulement : aucune règle du métier, aucun droit, aucune route du serveur n'est changé. Les adresses des pages ne
changent pas (liens des notifications et de l'assistant).

## Ce qui change

Demande de Zineddine (19/12) : une seule partie « Plan ORSEC », allégée au maximum, avec le plan, les vrais plans et les
plans d'exercice.

- Le bouton **Plan ORSEC** du menu ouvre 3 onglets :
  1. **Le plan** : la lecture du plan (cartes 01 à 11). Une deuxième rangée, seulement pour les rôles qui préparent,
     donne la rédaction, la fiche du module, la commission, les désignations, les comptes rendus et l'historique des
     semestres (selon les droits de chacun).
  2. **Plans réels** : nouvelle page. Les plans en cours d'abord (un bouton « Entrer » vers l'espace du plan ; lecture
     dans la carte de situation pour un plan où le compte n'a pas d'espace), puis les plans terminés, repliés (lecture
     dans un tiroir : dates, motifs, main courante, points de situation). Deuxième rangée : rapports de levée et KPI.
  3. **Plans d'exercice** : la même page pour les exercices (marqués EXERCICE). Deuxième rangée : programme annuel des
     exercices, scénarios, notes d'exercice.
- Un onglet sans sa propre page pour un rôle ouvre la première page permise de sa deuxième rangée (le secrétaire
  général, qui ne lit pas les plans, arrive sur les rapports de levée).
- **Menus raccourcis** (après l'accueil) :
  - autorités : Demandes (seulement quand une demande attend), Plan ORSEC, Zones, Veille (4 au lieu de 6) ;
  - secrétaire général : Plan ORSEC, Zones, Veille (3 au lieu de 5) ;
  - PCF : Situations remontées, Coordination, (Consignes du P/APC ou du wali pour le module 4), Mon équipe, Plan ORSEC,
    Zones (« Exercices » et « Notes d'exercice » rentrent dans Plan ORSEC) ;
  - PCO : Alertes, Interventions, Coordination, Mon équipe, Zones, Plan ORSEC (« Notes d'exercice » rentre dans Plan
    ORSEC).
- Le programme des exercices et les scénarios restent réservés, parmi les PCF et les PCO, à la Protection civile
  (module 1), comme avant.
- La deuxième rangée passe à la ligne sur téléphone (pas de défilement caché).

## Fichiers

- `frontend/src/presentation/pro/menu.ts` (entrées `plans-reels`, `plans-exercice` ; groupe `PLAN_ORSEC` avec
  `sous`, `libellesOnglets`, `moduleDe` ; menus par rôle ; `ProEntree.onglets`)
- `frontend/src/presentation/pro/ongletsGroupe.tsx` (deuxième rangée), `espacePlan.css`
- `frontend/src/presentation/pro/pages/PlansListePage.tsx` (nouvelle), `PlanConsolePage.tsx` (`PlanList` et
  `PlanDrawer` exportés), `frontend/src/App.tsx` (routes)
- Textes fr/ar : `application/i18n/espacePlan.ts`, `application/i18n/suite2Menu.ts`

## Tests

Front : `npx tsc -b --noEmit` et `npm run lint`. Serveur : `tests/test_suite2_arabe.py` (menu entièrement en arabe).
Résultat : voir le rapport d'intégration (tâche 80).

## Points à valider

1. Le KPI est rangé sous « Plans réels » (pas de 4e onglet). Il pourrait aller sur l'accueil.
2. La mise en alerte du territoire reste dans « Veille » et la demande du plan de niveau supérieur dans l'espace du
   plan, comme depuis le 17/12 : l'ancienne page « Plan ORSEC » (`/pro/plans`) n'est plus dans le menu.
