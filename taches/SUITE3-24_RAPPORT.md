# Suite 3, tâche 24 : intégration des tâches 18 à 23

Branche : `suite3-24-integration`, partie de la base de la suite 3 (`suite2-17-documents` + `origin/references-textes`,
commit `04b0f63`). Rien n'est poussé sur `main`, aucun push forcé. L'IA n'est pas touchée.

## Ce qui est fait

Les six branches sont fusionnées dans l'ordre, une fusion par branche (historique gardé) :

| Ordre | Branche | Contenu |
|---|---|---|
| 1 | `suite3-18-corrections` | tickets L4 = EQ02-453, corrections, actions GitHub récentes, oxlint dans la CI |
| 2 | `suite3-19-conformite` | audit de conformité (décret 19-59, loi 24-04, loi 18-07) |
| 3 | `suite3-20-canevas` | document du plan selon le canevas, plan des pages |
| 4 | `suite3-21-securite` | audit de sécurité, 8 corrections |
| 5 | `suite3-22-docker` | docker compose, sauvegarde et restauration, installation |
| 6 | `suite3-23-charge` | essais de charge, mesures |

## Conflits et choix faits

Trois conflits, résolus en gardant ce que chaque tâche ajoutait :

1. **`backend/app/modules/moyens/controle.py`** (tâches 18 et 19, en-tête du fichier) : la tâche 18 corrige le
   numéro de ticket (L4 = EQ02-453), la tâche 19 cite le texte exact de l'art. 46 al. 3 du décret 19-59. Les deux
   sont gardés : texte de la tâche 19 avec le numéro de la tâche 18.
2. **`frontend/src/presentation/pro/pages/ConsultationPlanPage.tsx`** (tâches 19 et 20) : la tâche 20 a déplacé
   les feuilles du document dans `CanevasFeuilles.tsx` ; la seule modification de la tâche 19 dans ce fichier (le
   commentaire sur l'art. 46 al. 3) se retrouve dans `CanevasFeuilles.tsx`. La version de la tâche 20 est gardée.
3. **`.github/workflows/ci.yml`** (tâches 18, 20, 22 et 23) :
   - en-tête : les commentaires des tâches 18, 22 et 23 sont tous gardés ;
   - jobs : `backend`, `frontend`, `sauvegarde` (22), `docker` (22) et `charge` (23) sont tous présents ;
   - les tâches 18 et 20 installaient chacune Node et `npm ci` dans le job `backend` (pour oxlint et pour le plan
     des pages). Une seule installation est gardée, avec les deux raisons en commentaire ; les deux tests
     (`test_suite3_corrections.py`, `test_suite3_canevas.py`) la vérifient ;
   - le test de la tâche 18 interdit les anciennes versions des actions GitHub : les jobs des tâches 22 et 23
     passent aux mêmes versions (`checkout@v5`, `setup-python@v6`, `upload-artifact@v5`).

Le commentaire du job `charge` est aussi corrigé (20 utilisateurs pendant 15 secondes, comme le passage lui-même).

## Vérifications

- Suite complète du serveur sur la machine de travail (SQLite) : **861 réussis, 6 sautés, 0 échec**. Les 2 essais
  PostgreSQL de la sauvegarde, sautés sans base, passent sur un PostgreSQL 16 local (14 réussis sur 14).
- Écrans : `npm ci`, `tsc -b` sans erreur, `npm run lint` (seulement les 2 avertissements connus
  d'AssistantPage), `npm run build` réussi.
- Aucune mention « L4 (EQ02-454) » dans le code du serveur ni des écrans.

## Points à faire valider

1. **Une seule installation de Node dans le job `backend`** au lieu de deux : la consigne était de garder les deux
   versions quand deux tâches ajoutent au même endroit ; ici les deux ajouts faisaient la même chose. À confirmer.
2. **Versions des actions** des jobs `sauvegarde`, `docker` et `charge` alignées sur la tâche 18.
3. **Job `charge` toujours sur SQLite** : le défaut qui empêchait le serveur de s'installer sur un PostgreSQL neuf
   est corrigé par la tâche 22, donc le job pourrait passer sur PostgreSQL. Pas fait ici (pas demandé).
4. Les points à faire valider des rapports des tâches 18 à 23 restent ouverts ; ce rapport n'en tranche aucun.

## Résultat final

- CI de la branche intégrée (exécution 49357381554, commit 37db434) : les cinq jobs au vert.
  - `backend` : 861 réussis, 6 sautés.
  - `sauvegarde` : essais SQLite et PostgreSQL 16 passés, aucun sauté.
  - `docker` : installation par docker compose, sauvegarde, restauration et vérification passées.
  - `charge` : passage court de 15 s, 50 requêtes, 0 échec.
  - `frontend` : au vert.
- Après cette CI, seuls les rapports des tâches 22 et 23 (résultats de leur CI) et le commentaire du job `charge`
  de la tâche 23 ont été réunis ; aucun code ne change.
- Le journal de la CI garde un avertissement Node 20 pour `actions/upload-artifact@v5` (forcé sur Node 24). Il est
  traité par la tâche 26 de la suite 4.
