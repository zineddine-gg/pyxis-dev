# Suite 11, tâche 90 : intégration

Branche `suite11-90-integration`, partie de `suite10-80-integration` (`a557a51`, avec la loi 25-11 et la correction
du test de sécurité déjà poussées par l'autre fil). Les tâches sont en chaîne : chaque branche part de la précédente,
donc l'intégration est la dernière (`suite11-89b-pro-arabe`) sans fusion à faire. `main` n'est pas touché.

## Ce qui est fait, tâche par tâche
| Tâche | Branche | Contenu |
|---|---|---|
| 81 | `suite11-81-securite-zone` | Correction du test de sécurité (3 routes de zone) : déjà faite par l'autre fil, vérifiée (33 tests) |
| 82 | `suite11-82-zone-rayons` | Rayons doublés (C6 10 km), réglables par l'administrateur, « rayon proposé, à confirmer », note « niveau pour toute la wilaya », résumé arabe par les règles quand l'IA n'en donne pas |
| 83 | `suite11-83-inscription` | Commune et téléphone obligatoires à l'inscription (422 FR et AR), comptes existants intacts |
| 84 | `suite11-84-accepter-demande` | Fenêtre large en 3 étapes (Plan, Zone, Prévenus), un seul « Déclencher le plan », modules jamais choisis (prévenus d'office, liste refusée par le serveur), pluriels corrigés FR et AR, phrase de jargon retirée ; même fenêtre pour « Évacuer » |
| 85 | `suite11-85-consignes-publiques` | Consignes par type de risque sans compte, en premier, `?risque=`, carte de la commune repliée dessous |
| 86 | `suite11-86-signalement-hors-ligne` | Signalement fait sans réseau envoyé au retour du réseau, heure réelle gardée, photos réduites, sans doublon |
| 87 | `suite11-87-rafraichissement-erreurs` | 60 s quand le flux est ouvert, rien quand l'onglet est caché ; 3 erreurs affichées au plus, les autres en « + N » |
| 88 | `suite11-88-chiffres-tri-modules` | Chiffres sur les onglets et vues du plan (lus par le lecteur d'écran) ; modules triés par urgence, « rien à signaler » repliés, libérés en bas |
| 89 | `suite11-89-point-pre-rempli` | Point de situation pré-rempli avec le dernier point du module, « Rien de changé, renvoyer » |
| 89a | `suite11-89a-chargement-leger` | Un fichier par espace (`React.lazy`), cartes et Leaflet chargés à la demande (`pro/carte.tsx`) : premier chargement de 699 à 340 ko compressés |
| 89b | `suite11-89b-pro-arabe` | 24 `window.confirm` remplacés par une fenêtre traduite ; noms des modules, groupe de rôle et types en arabe |

Points 3 et 8 de la suite 10 : rien à faire. Points 9 et 10 : validés tels quels.

## Tests (sur `suite11-90-integration`, 300 au plus par lancement)
- Lot 1 (sécurité, accès, inscription, comptes, SMS, données personnelles, zone IA, consignes, signalement hors
  ligne, pages légales, arabe, traductions, lint) : **213 réussis**.
- Lot 2 (évacuations, verrou des modules, relecture L0-L1, alerte L3, anomalies IA, tableau de situation, main
  courante) : **87 réussis**.
- Écran : `tsc -b --noEmit` sans erreur ; `oxlint` : les 2 avertissements déjà présents d'`AssistantPage` ;
  `vite build` réussi.
- Échecs déjà présents au départ (vérifiés sur `a557a51`, non liés à la suite) :
  `test_suite7_proposition_moyens` (2 tests) et `test_suite6_avis::test_journal_et_statistiques_anonymes_exercice_a_part`.

## Conflits avec l'autre fil
- `suite10-81-loi-25-11` et `suite10-82-deploiement` sont déjà contenus dans `a557a51` : aucune fusion à faire, aucun
  conflit aujourd'hui.
- S'il ajoute d'autres changements, les fichiers communs probables sont : `application/i18n/pagesLegales.ts` et
  `legal/PagesLegales.tsx` (tâche 87, une ligne chacun), `backend/app/core/messages_ar.py` (tâches 83, 84, 86),
  `application/i18n/index.ts` (tâche 82 : `LEG` reste en dernier) et `App.tsx` (tâche 89a, réécrit). Toute mention
  de la protection des données cite la loi 25-11.

## Fichiers d'IA modifiés (pour Sami)
- `backend/app/modules/zone_evacuation_ia/regles.py`, `schemas.py`, `service.py` (tâches 82 et 84) et leur test
  `test_suite10_zone_evacuation_ia.py`. Rien dans `ai-service/`.

## Points à valider
1. **Déclenchement direct par le P/APC ou le wali** : l'écran n'existe plus depuis le 17/12 ; la nouvelle fenêtre le
   permet. Faut-il remettre un bouton « Déclencher un plan » sans demande, et où ? (84)
2. Gravité : le choix « automatique » n'est plus proposé dans la fenêtre. (84)
3. Une liste de modules envoyée est refusée (422) plutôt qu'ignorée. (84)
4. `PATCH /me/commune` accepte encore une commune vide : l'interdire aussi ? (83)
5. Signalement en attente effacé à la déconnexion (comme pour l'agent) : avertir plutôt ? (86)
6. Consignes en arabe : seul le titre du type est traduit, le texte reste celui saisi en français. (85)
7. Correspondance des 8 risques de l'accueil avec C1 à C10 (séisme et glissement → C1, inondation → C2, incendie →
   C4…). (85)
8. « Renfort de plus de 30 min » = renfort encore sans réponse. (88)
9. Préchargement en arrière-plan des cartes pour l'espace pro (hors ligne) : à garder ? (89a)
10. Pas vu dans un navigateur, en français ni en arabe : à regarder sur la démonstration. (89a, 89b)
11. Restent en français : type d'un plan dans « Échanges d'information », libellés de plans tout faits à quelques
    endroits. (89b)
