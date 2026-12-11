# L6 (EQ02-455) : exercices, veille, hébergement — rapport

Branche `lot-L6`, partie de `main` (sans dépendre de `lot-L3` ni de `lot-L5`). Pas de PR.

## Ce qui est fait

1. **Programme annuel des exercices** (décret 19-59, art. 47). L'autorité du territoire (président de l'APC, wali)
   programme un exercice : date et type de risque (C1 à C10). Rappel automatique 7 jours avant à l'autorité et au
   secrétaire général. À partir de la date prévue, « Lancer » déclenche le plan du type prévu **en exercice** (même
   chemin que `POST /api/plans`, marqueur `[EXERCICE]` dans les notifications et le journal). Annulation avec un motif
   en puces et une précision dictée. Le SG lit le programme ; le wali lit aussi celui des communes de sa wilaya.
   Les scénarios et l'entraînement par l'IA (IA1, IA2, IA4) ne sont pas codés ici.
2. **Cellule de veille de la wilaya** (art. 21). Nouveau rôle `veille`, rattaché à la wilaya, créé par
   l'administrateur. La cellule émet un bulletin : type de risque, niveau, source, communes et zones à risque citées
   (listes du serveur), durée ; précision en choix rapides et dictée. Le bulletin prévient le wali, le président de
   l'APC des communes citées (toutes si aucune), le SG de ces territoires et la Protection civile (PCO et PCF du module
   1). Il ne change **pas** l'état des zones citées : la Protection civile décide de leur mise sous surveillance (écran
   « Zones surveillées » existant). Levée avec un motif.
3. **Hébergement provisoire, module 7** (art. 16 ; loi 24-04, art. 68) — **partie à faire passer par un ordre de
   changement avant la fusion**. Structure seulement : le PCF du module 7 recense les sites d'après un document de la
   Protection civile (référence obligatoire) ; aucun site n'est pré-rempli. Pendant un plan qui mobilise le module 7,
   son PCO ou son PCF ouvre un site, tient son occupation (0 à la capacité) et le ferme. L'autorité et le SG lisent les
   totaux (sites ouverts, capacité, occupation) par plan.

**Lien avec L3 (mise en alerte).** L3 est sur `lot-L3`, pas sur `main` : je n'ai pas branché le bulletin de veille sur
la mise en alerte. À faire après la fusion de L3 : depuis un bulletin en cours, proposer à l'autorité la mise en alerte
du territoire cité (choix de produit à valider).

## Routes

| Méthode | Route | Droit | Rôle |
|---|---|---|---|
| GET | `/api/exercices?annee=` | `exercice:lire` | P/APC, wali, SG |
| POST | `/api/exercices` | `exercice:programmer` | P/APC, wali (titulaire) |
| GET | `/api/exercices/{id}` | `exercice:lire` | idem lecture |
| POST | `/api/exercices/{id}/annuler` | `exercice:programmer` | autorité du territoire de l'exercice |
| POST | `/api/exercices/{id}/lancer` | `exercice:programmer` | idem, à partir de la date prévue |
| GET | `/api/veille/bulletins?en_cours=` | `veille:lire` ou `veille:emettre` | cellule, autorités, SG, PCO/PCF |
| GET | `/api/veille/choix` | `veille:emettre` | cellule |
| POST | `/api/veille/bulletins` | `veille:emettre` | cellule |
| GET | `/api/veille/bulletins/{id}` | lecture | idem |
| POST | `/api/veille/bulletins/{id}/lever` | `veille:emettre` | cellule de la même wilaya |
| GET | `/api/hebergement/sites` | `hebergement:lire` | (OC) |
| POST | `/api/hebergement/sites` | `hebergement:gerer` | PCF du module 7 (OC) |
| POST | `/api/hebergement/sites/{id}/retirer` | `hebergement:gerer` | PCF du module 7 (OC) |
| GET | `/api/plans/{id}/hebergement` | `plan:lire` | (OC) |
| POST | `/api/plans/{id}/hebergement/{site}/ouvrir` | `hebergement:gerer` | PCO/PCF du module 7 (OC) |
| PUT | `/api/plans/{id}/hebergement/{site}` | `hebergement:gerer` | PCO/PCF du module 7 (OC) |
| POST | `/api/plans/{id}/hebergement/{site}/fermer` | `hebergement:gerer` | PCO/PCF du module 7 (OC) |

Erreurs : 403 rôle ou territoire, 404 objet d'un autre territoire, 409 état (déjà lancé, déjà levé, site déjà ouvert,
module 7 non mobilisé…), 422 saisie (date passée, durée hors liste, occupation au-delà de la capacité…).

## Tables et colonnes

Nouvelles tables (créées au démarrage par `create_all`, pas de colonne ajoutée à une table existante) :

- `exercices_programmes` : territoire, année, date prévue, type, statut (`prevu`, `lance`, `annule`), créé par/le,
  plan lancé, lancé le, annulé le/par, motif et précision d'annulation, date du rappel.
- `bulletins_veille` : wilaya, auteur, type, niveau, source, précision, communes (JSON, vide = toute la wilaya), zones
  (JSON), début, fin, créé le, levé le/par, motif de levée.
- `sites_hebergement` (OC) : territoire, nom, capacité, référence du document de la Protection civile, créé par/le,
  actif, retiré le/par, motif de retrait.
- `occupations_sites_hebergement` (OC) : plan, site (paire unique), ouvert le/par, occupation, mis à jour le/par,
  fermé le/par.

Nouveau rôle `veille` et permissions `exercice:programmer`, `exercice:lire`, `veille:emettre`, `veille:lire`,
`hebergement:gerer`, `hebergement:lire` (`backend/app/core/access/permissions.py`).

## Événements

Notifications (ajoutées en fin d'`Evenement`, toutes ouvertes aux autorités) : `EXERCICE_PROGRAMME`,
`EXERCICE_RAPPEL`, `EXERCICE_ANNULE` (avec `[EXERCICE]`), `BULLETIN_VEILLE`, `BULLETIN_VEILLE_LEVE`.

Journal : `EXERCICE_PROGRAMME`, `EXERCICE_ANNULE`, `EXERCICE_LANCE` (marqueur exercice), `BULLETIN_VEILLE_EMIS`,
`BULLETIN_VEILLE_LEVE`, et pour l'OC `HEBERGEMENT_SITE_AJOUTE`, `HEBERGEMENT_SITE_RETIRE`, `HEBERGEMENT_SITE_OUVERT`,
`HEBERGEMENT_OCCUPATION`, `HEBERGEMENT_SITE_FERME` (marqueur exercice repris du plan).

Tâche périodique : `rappeler_exercices` (boucle `tasks.py` et beat Celery `cadm.rappeler_exercices`, toutes les heures).

## Écrans (FR et AR)

- **Exercices** (`/pro/exercices`, groupe « Plans et rapports ») : année en puces, programmation (date, type en puces),
  lancer, annuler (motif en puces, choix rapides, dictée).
- **Bulletins de veille** (`/pro/veille`, groupe « Risques » ; accueil et premier niveau pour la cellule) : émission
  tout en puces (type, niveau, source, communes, zones, durée), précision en choix rapides et dictée ; liste en cours
  ou tous ; levée avec motif.
- **Hébergement provisoire** (`/pro/hebergement`, groupe « Suivi », module 7 et autorités) (OC) : sites recensés,
  ajout et retrait (PCF du module 7), occupation par plan actif.
- Notifications : titres FR/AR, bip, lien vers l'écran. Rôle « Cellule de veille » dans le formulaire de
  l'administrateur (rattachement wilaya).

## Tests

Lancés ici (seulement L6 et les fichiers touchés) :

- `backend/tests/test_exercices_veille_l6.py` (3 tests : exercice programmé, rappelé puis lancé en plan d'exercice ;
  rappel périodique et annulation ; bulletin de veille, destinataires, lecture par territoire et levée).
- `backend/tests/test_hebergement_l6.py` (1 test, OC : recensement, droits, ouverture pendant un plan C2, occupation,
  refus pour un plan C8 qui ne mobilise pas le module 7, retrait).
- `tests/test_access.py`, `tests/test_users.py`, `tests/test_comptes_sans_role.py`.

Résultat : **22 passed**. `test_users.py::test_roles_and_permissions_matrix` mis à jour (rôle `veille`, et trois
droits de lecture du SG). Front : `tsc -b --noEmit` sans erreur, `npm run lint` sans erreur (aucun avertissement dans
les fichiers L6), `vite build` réussi. La suite complète reste à lancer sur ton PC.

## Choix à valider (choix de l'application, pas de la loi)

1. C'est l'autorité titulaire (P/APC, wali) qui programme, lance et annule ; le SG lit seulement.
2. Exercice programmable cette année ou la suivante ; lancement à partir de la date prévue, pas avant.
3. Rappel une seule fois, 7 jours avant (ou tout de suite si la date est plus proche), à l'autorité et au SG.
4. Bulletin : 3 niveaux (vigilance, vigilance renforcée, danger), 7 sources, durées 6, 12, 24, 48 ou 72 h, début au
   plus tard 72 h après l'émission.
5. Le bulletin ne met pas de zone sous surveillance : il prévient ; la Protection civile décide.
6. Destinataires du bulletin : wali, P/APC des communes citées, SG, PCO et PCF du module 1. Dans le menu, seuls les
   modules 1 voient l'écran de veille (le serveur laisse lire les PCO/PCF de tous les modules de leur territoire).
7. Hébergement (OC) : seul le PCF du module 7 recense un site, avec une référence de document obligatoire ; le PCO ou
   le PCF du module 7 tient l'occupation ; un site ouvert dans un plan actif ne peut pas être retiré.
8. L'écran existant des abris citoyens (`SheltersPage`) n'est pas touché.

## Séparer la partie hébergement (OC)

Elle est dans son propre commit. Si l'OC est refusé : `git revert` de ce commit, ou à la main supprimer
`backend/app/modules/hebergement/`, `backend/tests/test_hebergement_l6.py`, `frontend/src/presentation/pro/pages/HebergementPage.tsx`,
`frontend/src/{domain,data,application}/hebergement*.ts`, `frontend/src/application/i18n/hebergement.ts`, puis les
lignes marquées « OC » dans `main.py`, `permissions.py`, `App.tsx`, `menu.ts`, `i18n/index.ts` et `test_users.py`
(`hebergement:lire` du SG). Les tables `sites_hebergement` et `occupations_sites_hebergement` restent vides tant que
personne ne saisit de document.

## Corrections du 11/12 (relecture avec le décret 19-59 et la loi 24-04)

1. **Bulletin et surveillance** : un bulletin peut mettre sous surveillance des zones qu'il cite (`zones_surveillance`,
   colonne JSON de `bulletins_veille`), par le circuit de la surveillance des zones (D29 : état, historique,
   Protection civile prévenue, journal `ZONE_ETAT_MODIFIE`). Seules les zones à l'état normal passent sous
   surveillance ; la levée du bulletin ne lève pas la surveillance (la Protection civile garde la main). Écran : cases
   « Mettre sous surveillance » parmi les zones citées ; `/api/veille/choix` donne l'état de chaque zone. Remplace le
   choix n° 5 ci-dessus.
2. **Niveaux du bulletin** : écrits comme un choix de l'application (modèle et écran fr/ar). Le décret 19-59 (art. 21)
   ne fixe pas de niveaux ; les trois niveaux de la loi 24-04 (art. 21) sont géographiques (national, local, par site).
3. **Avis de la Protection civile** (art. 47, « en concertation avec les services de la protection civile ») :
   `POST /api/exercices/{id}/avis` {avis: favorable | reserves, precision} par le seul PCF du module 1 du territoire de
   l'exercice (précision de 5 caractères au moins pour des réserves ; l'avis peut changer jusqu'à l'arrêt) ;
   `POST /api/exercices/{id}/arreter` par l'autorité, après l'avis ; seul un exercice arrêté se lance (409 sinon).
   Le PCF du module 1 lit le programme de son territoire. Permission `exercice:avis`. Colonnes `avis_pc`,
   `avis_precision`, `avis_par_id`, `avis_le`, `arrete_le`, `arrete_par_id` (`exercices_programmes`, dans
   `_ADDED_COLUMNS`). Événements `EXERCICE_AVIS_DEMANDE` (PCF du module 1), `EXERCICE_AVIS_DONNE` (autorité),
   `EXERCICE_ARRETE` (SG, PCF du module 1) ; journal `EXERCICE_AVIS`, `EXERCICE_ARRETE`. Écran « Exercices » : avis en
   puces + choix rapides + dictée pour le PCF du module 1 (menu ouvert au PCF du module 1), « Arrêter l'exercice » puis
   « Lancer » pour l'autorité.
4. **Rapport après l'exercice** (art. 48) : la levée du plan d'exercice produit déjà le rapport de levée. Il est
   maintenant relié à l'exercice programmé : `ExerciceOut.rapport_id` / `rapport_reference` (lien « Rapport » sur
   l'écran), bloc `exercice_programme` (date, avis de la Protection civile, arrêt) dans le contenu du rapport, à l'écran
   des rapports et dans le PDF.
5. **Rôle veille** : déjà créé (`veille`, `veille:emettre` + `veille:lire`, wilaya, attribué par l'administrateur, aucun
   compte prérempli). **Occupation des sites** (partie OC) : reprise dans le point de situation — formulaire du PCO du
   module 7 (occupation des sites ouverts de son territoire, bouton pour la reprendre dans « hébergés »), message au
   PCF et journal du point, bilan du plan (`BilanOut.hebergement` : sites ouverts, places, occupation). Le chiffre
   « hébergés » reste saisi par le PCO (des sinistrés peuvent être hébergés hors des sites recensés). Code dans
   `hebergement/occupation.py`, appelé sans dépendance dure depuis `plans/points_situation.py` (rien si la partie OC
   est retirée).

Tests : `test_exercices_veille_l6.py` (5 tests) et `test_hebergement_l6.py` (2 tests) : 7 passed ; voisins
(`test_users`, `test_access`, `test_comptes_sans_role`, `test_points_situation`, `test_surveillance_zones`,
`test_module_supplementaire`, `test_points_superieurs`, `test_designations`) : 93 passed. Front : `tsc -b --noEmit` et
`npm run lint` sans erreur (aucun avertissement dans les fichiers touchés).

## Relecture des corrections (11/12)

1. **Zones d'un bulletin limité à des communes** : le serveur n'accepte que des zones de ces communes (422 « Zone hors
   des communes du bulletin ») ; avant, une zone d'une autre commune pouvait passer sous surveillance sans que ses
   autorités reçoivent ni lisent le bulletin. Bulletin sans commune (toute la wilaya) : inchangé.
2. **Bulletin à venir** : la mise sous surveillance est refusée (422) pour un bulletin dont le début est plus tard ; elle
   se fait quand le bulletin commence (choix de l'application). Le bulletin à venir sans zone à surveiller reste permis.
3. **Exercices déjà programmés sans avis** (avant la correction, ou quand aucun PCF du module 1 n'était désigné) :
   ils attendent un avis et ne se lancent pas tant qu'ils ne sont pas arrêtés. Nouvelle route
   `POST /api/exercices/{id}/avis/relancer` (autorité du territoire ; 409 si l'avis est déjà donné, l'exercice arrêté,
   lancé ou annulé, ou si aucun PCF du module 1 n'est désigné) : nouvel `EXERCICE_AVIS_DEMANDE` (« Avis toujours
   attendu »), journal `EXERCICE_AVIS_RELANCE`. Le rappel automatique (7 jours avant) redemande aussi l'avis s'il manque.
   Écran « Exercices » : bouton « Redemander l'avis » (fr/ar) pour l'autorité.
4. **Annulation** : le PCF du module 1 du territoire reçoit aussi `EXERCICE_ANNULE`.
5. **Droit `exercice:avis`** : accordé au rôle de directeur de module (le module n'est pas dans le rôle) ; la description
   dit qu'il ne sert qu'au PCF du module 1, ce que le serveur contrôle.

Aucune colonne ni événement nouveau. Tests : `test_exercices_veille_l6.py` (10 tests) et `test_hebergement_l6.py`
(2 tests) : 12 passed ; voisins (`test_users`, `test_access`, `test_comptes_sans_role`, `test_surveillance_zones`,
`test_points_situation`) : 52 passed. Front : `tsc -b --noEmit` et `npm run lint` sans erreur.
