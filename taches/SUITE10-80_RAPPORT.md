# Suite 10, tâche 80 : intégration de la revue IHM de CADM

Branche `suite10-80-integration`, partie de `suite9-69-integration` (9e4acef). `main` n'est pas touché.

## Branches réunies

| Tâche | Branche | Contenu | Rapport |
|---|---|---|---|
| 70 | `suite10-70-zone-evacuation-ia` | Zone d'évacuation proposée par l'IA (ou les règles), décidée par l'autorité (décision 1) | `SUITE10-70_RAPPORT.md` |
| 71 | `suite10-71-plan-orsec` | Partie « Plan ORSEC » : 3 onglets (consulter le plan, plans réels, plans d'exercice), menu allégé | `SUITE10-71_RAPPORT.md` |
| 72 | `suite10-72-cartes` | Fenêtres de carte lisibles (fiche dans la carte), une seule carte par vue de situation | `SUITE10-72_RAPPORT.md` |
| 73 | `suite10-73-transverses` | P1 transverses sauf la couleur : erreurs qui restent, raisons des boutons grisés écrites | `SUITE10-73_RAPPORT.md` |
| 74 | `suite10-74-citoyen` | P1 citoyen, décisions 2, 3 et 6 | `SUITE10-74_RAPPORT.md` |
| 75 | `suite10-75-pco` | P1 crise, décisions 4, 7 et 8 | `SUITE10-75_RAPPORT.md` |
| 76 | `suite10-76-p2` | P2 sûrs, par lot | `SUITE10-76_RAPPORT.md` |

Les tâches 71 à 76 se suivent (chaque branche part de la précédente) ; la 70 part de 9e4acef et a été fusionnée ici.
Deux conflits, résolus en gardant les deux côtés : `messages_ar.py` (textes arabes des tâches 70 et 74) et
`i18n/index.ts` (dictionnaires `S10Z`, `S10C`, `S10P`).

## Décisions du 19/12 : où elles sont

| Décision | Fait | Où |
|---|---|---|
| 1. Zone proposée par l'IA, décidée par l'autorité ; ThinkHazard (GFDRR), données 2020 ; règles si l'IA manque ; coupée en exercice | Oui | 70 |
| 2. Inscription : nom, e-mail, téléphone, mot de passe, commune (liste ou position) | Oui (écran) | 74 |
| 3. Comptes de démonstration seulement en mode démo (`VITE_MODE_DEMO`), guide du serveur mis à jour | Oui | 74 |
| 4. « Confirmer » depuis la carte, gravité obligatoire sans défaut ; « Rejeter » avec motif de la liste ; tiroir gardé | Oui | 75 |
| 5. Rouge de CADM gardé ; actions dangereuses distinguées autrement | Oui (rien de recoloré ; bannir en bouton danger) | 75, 76 |
| 6. Description facultative avec une photo, 10 caractères sans photo ; position seule refusée | Oui (serveur et écran) | 74 |
| 7. Aucun motif ni gravité pré-choisis | Oui (alertes, correction du type, retrait et saisie de l'historique) | 75 |
| 8. Pas de « Remplacer » ; seul le passage au suppléant n° 1, mieux affiché | Oui | 75 |

Bilan : `docs-projet/sprint08/OBJECTIFS_REALISES_SEMAINE_10.md`, ligne O5 corrigée : D53 désigne l'ancien allègement
abandonné le 11/12 ; les menus du 17/12 sont une autre tâche (D70, EQ02-483, terminée).

## Fichiers d'IA modifiés (à signaler à Sami)
- Nouveau module `backend/app/modules/zone_evacuation_ia/` et `backend/scripts/maj_thinkhazard.py` (tâche 70).
- Patch pour `ai-service` (absent de ce dépôt) : `taches/PATCH_EQUIPE_ZONE_IA.md` (route `POST /proposer-zone-evacuation`).
- `backend/app/modules/assistant_ia/base/pages.py` : pages `plans-reels`, `plans-exercice`, `notes-exercice` connues de
  l'assistant (tâche 74).
- `frontend/src/presentation/pages/citizen/AssistantPage.tsx` : pastille « En ligne » selon le réseau réel (tâche 76).
- `frontend/src/presentation/pro/AnalysePhotoBloc.tsx` : seul le formulaire de correction du type par le PCO (motif
  plus pré-choisi) ; l'analyse de l'IA n'a pas changé (tâche 75).

## Tests sur la branche d'intégration (ciblés, 300 au plus par lancement)
1. `test_suite10_zone_evacuation_ia`, `test_suite10_citoyen`, `test_evacuations`, `test_suite2_arabe`,
   `test_signalements`, `test_auth`, `test_suite8_kit_serveur`, `test_suite6_recherche`, `test_traductions_suite5`,
   `test_lint_suite11`, `test_anomalies_evacuation_ia`, `test_alerte_evacuation_l3`, `test_documentation_lots`,
   `test_designations` : **214 réussis, 2 échecs**.
   - `test_suite8_kit_serveur::test_exemple_liste_chaque_reglage_de_config` : les réglages de la tâche 70 manquaient
     dans `backend/.env.serveur.example`. Corrigé sur la branche 70 (b63e1f8) puis fusionné.
   - `test_suite6_recherche::test_ia_eteinte_la_recherche_marche` : échoue déjà sur 9e4acef, sans lien.
2. Après la correction : `test_suite8_kit_serveur`, `test_suite2_arabe`, `test_traductions_suite5`,
   `test_lint_suite11`, `test_suite10_citoyen`, `test_suite10_zone_evacuation_ia`, `test_documentation_lots` :
   **79 réussis**.
- Échoue aussi sur 9e4acef, sans lien : `test_suite6_avis::test_journal_et_statistiques_anonymes_exercice_a_part`.
- Écran : `tsc -b --noEmit` sans erreur ; `oxlint` : seulement les 2 avertissements déjà présents d'`AssistantPage`.
- La CI ne tourne pas sur les branches `suite10-*`.

## Points à valider (liste unique)

Règles et données
1. **Rayons de base et facteurs ThinkHazard** de la zone proposée par les règles (`regles.py`) : choix de prudence
   sans source, à relire avec la Protection civile (70).
2. **Copie ThinkHazard** appliquée à toute la wilaya (division Béjaïa 37883) (70).
3. **OC-15** : écrire que les zones suivent ThinkHazard et le raisonnement de l'IA, pas les textes réglementaires (70).
4. **Commune et téléphone obligatoires côté serveur** à l'inscription : l'écran les exige, le serveur pas encore (74).
5. **Consignes sans commune** : il faut une route publique des consignes par type de risque (74).
6. **File d'attente hors ligne du signalement** (envoi auto au retour du réseau) : seul le brouillon est fait (74).
7. **Rafraîchissement quand le flux temps réel est ouvert** : à couper seulement si le flux annonce tout (75).
8. **« Déclencher maintenant, évacuation ensuite »** (lot B) : touche la règle du 11/12, non fait.

Écrans
9. KPI rangé sous « Plans réels » ; l'ancienne page `/pro/plans` n'est plus dans le menu (71).
10. Case « Afficher le trajet » des postes seulement dans le tiroir du plan (72).
11. Erreurs qui restent jusqu'à fermeture : plusieurs peuvent s'empiler (73).
12. La raison écrite par l'IA pour la zone est en français ; l'arabe dépend du patch `raison_ar` (70).

Points de la revue écartés par les décisions
- « Inscription express à 3 champs » et « e-mail facultatif » (lot A) : remplacés par la décision 2.
- « Remplacer » sur une désignation (lot C) : écarté par la décision 8.
- Motif par défaut sur la demande de renfort du PCO (lot B) : écarté par la décision 7.
- Nouvelle couleur de marque (transverses) : écartée par la décision 5.

## Ce qui reste de la revue
Environ 170 P2 ne sont pas faits (voir les quatre fichiers de lot dans `revue-ihm-cadm/`). Les plus utiles ensuite :
pastilles de nombre sur les onglets de l'espace du plan ; une seule carte avec couches par vue ; point de situation
pré-rempli ; tri du tableau des modules par urgence ; découpage du code par espace (`React.lazy`) ; tiroirs avec
gestion du focus ; pages de l'espace pro en arabe complet (numéros utiles en français seulement).
