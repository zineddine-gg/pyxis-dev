# Suite 4, tâche 31 : intégration des tâches 25 à 30

Branche : `suite4-31-integration`, partie de `suite3-24-integration` (commit `0f60e6a`, CI verte). Rien n'est poussé
sur `main`, aucun push forcé. L'IA n'est pas touchée. Les 13 modules et les 2 phases ne changent pas.

## Ce qui est fait

Les six branches sont fusionnées dans l'ordre, une fusion par branche (historique gardé) :

| Ordre | Branche | Contenu |
|---|---|---|
| 1 | `suite4-25-kit-test` | kit de test à l'écran (7 thèmes), job `tests-ecran`, en-tête de téléchargement commun |
| 2 | `suite4-26-decisions` | décisions sur les points de la suite 3, Node 24, `upload-artifact@v6` |
| 3 | `suite4-27-donnees-personnelles` | loi 18-07 : accord, droits, durées de conservation, purge |
| 4 | `suite4-28-textes` | évaluation pendant tout le plan (art. 17), canevas tenant lieu de guide, ordre de l'art. 68 |
| 5 | `suite4-29-securite` | version des jetons, limite d'usage (429), profil production, sauvegardes, secrets |
| 6 | `suite4-30-charge` | réservoir réglable, connexion rendue, lecture commune des flux, plusieurs processus, mesures |

## Conflits et choix faits

Chaque fois, ce que les deux tâches ajoutaient est gardé :

1. **`.github/workflows/ci.yml`** (toutes les tâches) : les commentaires d'en-tête des six tâches sont gardés ; un
   seul déclencheur `suite4-*` ; tous les jobs sont présents : `backend`, `frontend`, `sauvegarde`, `docker`,
   `charge` (sur PostgreSQL 16, tâche 30) et `tests-ecran` (tâche 25), avec Node 24 et `upload-artifact@v6`
   (tâche 26).
2. **`frontend/src/application/i18n/index.ts`** (25 et 28) : les deux fichiers de textes (`suite4.ts` et
   `suite4Textes.ts`) sont importés et réunis ; aucune clé en double.
3. **`backend/app/core/database.py`** (27 et 29) : les colonnes des deux tâches sont dans `_ADDED_COLUMNS`.
4. **`backend/app/core/messages_ar.py`** (25 et 29) : les messages arabes des deux tâches sont gardés.
5. **`backend/app/modules/auth/service.py`** (27 et 29) : à la connexion, la date de dernière connexion (27) est
   enregistrée et le jeton porte la version du compte (29).
6. **`backend/app/modules/signalements/moderation.py`** (26 et 29) : au bannissement, les jetons sont rendus
   invalides (29) et le journal ne garde pas l'adresse e-mail (décision de la tâche 26).
7. **`backend/app/core/access/dependencies.py`** (29 et 30) : le contrôle de la version du jeton (29) a lieu
   d'abord, puis la connexion à la base est rendue avant la route (30).
8. **`backend/app/modules/notifications/flux.py`** (29 et 30) : la lecture commune de la tâche 30 lit aussi la
   version des jetons de chaque compte (`versions_des_comptes`, dans la même session que les états) ; chaque flux
   compare avec la version qu'il avait à l'ouverture et se ferme (« compte_inactif ») si elle a changé, comme dans
   la tâche 29. `etat_du_compte(user_id, version)` garde son sens de la tâche 29.
9. **`backend/app/tasks.py`** (27 et 30) : le corps de la boucle est dans `_un_tour_de_taches`, lancé seulement par
   le processus qui tient le verrou (30) ; le rappel des demandes sur les données et la purge horaire (27) y sont.
   L'heure de la dernière purge est gardée au niveau du module (une purge au premier tour, puis au plus une par
   heure, comme avant).
10. **`docs-projet/INSTALLATION.md`** (27, 29 et 30) : chacune ajoutait un « § 10 ». Ordre gardé et numéros
    suivis : § 10 Données personnelles (27), § 11 Production (29), § 12 Plusieurs processus (30). Les renvois du
    document et d'`AUDIT_SECURITE.md` sont mis à jour ; les rapports des tâches 27, 29 et 30 gardent leur numéro
    d'origine.

## Corrections faites après la réunion (un test pour chacune)

- **Export « mes données »** (tâche 27) : il écrivait son en-tête de téléchargement à la main ; il passe par
  l'en-tête commun de la tâche 25 (`piece_jointe`). Test : celui de la tâche 25 qui vérifie qu'aucun fichier du
  serveur n'écrit cet en-tête lui-même.
- **Tests adaptés à la réunion** (même comportement vérifié) :
  - `test_suite4_securite.py` : le flux se ferme quand la version change ; il passe maintenant par la lecture
    commune de la tâche 30 ;
  - `test_suite4_donnees_personnelles.py` : les tâches de la boucle sont lues dans `_un_tour_de_taches` ;
  - `test_suite4_securite_deploiement.py` : la partie Production est cherchée par son titre, pas son numéro ;
  - `test_suite4_charge_code.py` : la lecture du job `charge` s'arrête au job suivant (`tests-ecran`).

## Vérifications

- Suite complète du serveur (SQLite, 6 processus), avant la correction de l'export : 943 réussis, 7 sautés,
  1 échec (l'export, corrigé ci-dessus). Après la correction : **944 réussis, 7 sautés, 0 échec**.
- Essai PostgreSQL des verrous (tâche 30) : lancé dans le job `charge` de la CI.
- Écrans : `tsc -b` sans erreur ; oxlint : seulement les 2 avertissements connus d'AssistantPage.
- Les 7 scripts des tests à l'écran (tâche 25) tournent sans erreur contre un serveur de cette branche, une base
  neuve par script, comme dans le job `tests-ecran`.

## Points à faire valider

1. **Flux temps réel et version des jetons** : la lecture commune fait une petite requête de plus par tour (la
   version des comptes), pour tous les flux du processus à la fois. Choix de l'application.
2. **Purge horaire avec plusieurs processus** : seul le processus qui tient le verrou fait les tâches de fond ;
   si ce processus change, la purge peut repasser plus tôt qu'une heure après la précédente. Sans effet sur ce qui
   est effacé (mêmes durées).
3. **Journal du bannissement sans e-mail** : la décision de la tâche 26 est gardée ; la tâche 29, partie d'avant
   cette décision, avait encore l'e-mail dans cette ligne. À confirmer.
4. **Numéros de INSTALLATION.md** (§ 10 à 12) : les rapports des tâches 27, 29 et 30 citent encore « § 10 ».
5. Les points à faire valider des rapports des tâches 25 à 30 restent ouverts ; ce rapport n'en tranche aucun.

## Résultat final

- CI de la branche intégrée (exécution 49407545898, commit ab10f2d) : les 12 jobs au vert.
  - `backend` : 944 réussis, 7 sautés.
  - `charge`, sur PostgreSQL 16 avec 2 processus : essai des verrous, 3 réussis (aucun sauté) ; passage court,
    49 requêtes, 0 échec.
  - `tests-ecran` : les 7 thèmes au vert.
  - `frontend`, `sauvegarde`, `docker` : au vert.
- Le résultat de la CI de la tâche 30 (ajouté à son rapport après coup) est repris dans cette branche.
