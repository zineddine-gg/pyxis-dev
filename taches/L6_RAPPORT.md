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
