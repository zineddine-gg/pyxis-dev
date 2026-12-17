# Suite 8, tâche 57 : plan ORSEC S2 2026 d'El Kseur et de la wilaya de Béjaïa, en vigueur

Branche `suite8-57-plan-s2-2026` (partie de `suite8-56-donnees`).

## Ce qui est fait

`backend/scripts/plan_serveur.py`, à lancer après `scripts/donnees_serveur.py`, sur la même base :

```bash
cd backend
python scripts/donnees_serveur.py      # tâche 56 : comptes, désignations, moyens
python scripts/plan_serveur.py         # tâche 57 : les deux plans jusqu'à « en vigueur »
```

Le script passe par les vrais services de l'application (API appelée dans le même processus) : droits, contrôles,
journal et notifications sont ceux de l'application. Il lit `DONNEES_MOT_DE_PASSE` comme la tâche 56 (variable
d'environnement ou `backend/.env`) et refuse une base qui a déjà de l'activité (signalements, plans déclenchés…).

Pour chaque territoire (commune d'El Kseur, puis wilaya de Béjaïa), dans l'ordre demandé :

1. **Fiches** : le SG ouvre le plan du semestre en cours (S2 2026). Chaque directeur (PCF) remplit sa fiche : lui-même
   responsable, avec le titre de son module ; ses deux suppléants ; ses cinq agents (numéros fictifs de la tâche 56) ;
   ses moyens ; les missions du canevas rangées par phase. Il la remet, le SG la valide. Le script s'arrête si un seul
   contrôle (CC-01 à CC-12) n'est pas au vert.
2. **Commission** : convocation par le SG (heure du lancement, lieu « siège de l'APC / de la wilaya, réunion d'essai »),
   accusé de lecture puis présence des 13 directeurs, deux remarques d'essai (modules 2 et 3). Le secrétariat (directeur
   du module 1) rédige le PV ; le SG le relit et le clôt.
3. **Soumission** par le SG.
4. **Cachets et signatures** déposés par chaque signataire (Mon profil) juste avant son acte : P/APC, wali, chef de la
   Protection civile (secrétariat).
5. **Commune** : approbation du P/APC (arrêté et délibération « SPÉCIMEN 01/2026 », scan fictif), visa du wali (scan
   fictif), puis signature et cachet du secrétariat **en dernier**. **Wilaya** : approbation du wali, puis le secrétariat.
6. Les deux plans sont **en vigueur**, verrouillés, et l'équipe du semestre est figée.

Un second lancement ne change rien (il reprend là où le plan en est, ou s'arrête si tout est fait).

### Images fictives

- Cachet : deux cercles, « CACHET FICTIF », la qualité (P/APC, WALI, PROTECTION CIVILE), « JEU D'ESSAI ».
- Signature : un trait ondulé sans lettre ni nom.
- Les deux sont barrés d'une bande rouge et du mot **SPÉCIMEN** sur toute la largeur.
- Scans du plan signé et du visa : PDF d'une page « SPECIMEN — document fictif ».
- Aucun nom réel, aucune armoirie, rien qui imite un vrai document. La police intégrée de Pillow n'a pas toujours le
  « É » : l'accent est tracé à part, le rendu est le même sur tout serveur.

### Changements dans l'application

- **Secrétariat du plan de wilaya** : le directeur du module 1 de la wilaya (Protection civile) dépose un cachet et une
  signature et signe le secrétariat après l'approbation du wali, comme le chef de l'unité pour la commune après le visa.
  Il est prévenu à l'approbation. Messages en français et en arabe ; case « أمانة مخطط تنظيم النجدة للولاية » sur la
  fiche « التأشيرة » du plan de wilaya, marquée « إضافة من التطبيق ».
- **PDF du plan** (`export.pdf`) : dernière page « Approbation, visa et secrétariat », avec pour chaque acte le nom, le
  territoire, la date et les copies figées du cachet et de la signature.
- **Moyens** (`donnees_serveur.py`) : les modules 4, 5, 6, 11, 12 et 13 n'avaient aucun moyen dans `MOYENS_DEMO`, donc
  CC-11 restait orange. Deux moyens génériques fictifs par module sont ajoutés (`MOYENS_COMPLEMENT`) : 72 lignes au lieu
  de 48. Choix du jeu de données, à remplacer par l'inventaire réel.
- **Missions** : aucune mission type n'est classée en relèvement par l'application, donc CC-12 restait orange. Le script
  range une mission type par module en relèvement (`MISSIONS_RELEVE`), choisie d'après son libellé. Aucun texte n'est
  ajouté ni modifié.

## Tests

`backend/tests/test_suite8_plan_serveur.py` (19 tests), sur une base SQLite neuve remplie par les deux scripts :

- les deux plans en vigueur, verrouillés, semestre S2 2026, numéros « SPÉCIMEN » ;
- les 12 contrôles au vert ; les 26 fiches complètes (responsable, 2 suppléants, 5 agents, numéros fictifs, moyens,
  missions par phase) ;
- commission : 13 convoqués, 13 lectures, 13 présents, remarques, PV rédigé par le secrétariat puis clos par le SG,
  avant la soumission (journal) ;
- actes : bons signataires (P/APC, wali, chef PC de la commune ; wali, directeur du module 1 de la wilaya), dans le bon
  ordre, cachet et signature déposés avant chaque acte ;
- verrou : fiche non modifiable, équipe figée (service et écran du directeur), ni second visa ni second secrétariat ;
- PDF : page des actes et images présentes ;
- images : SPÉCIMEN sur plus de 80 % de la largeur, bande rouge d'un bord à l'autre, y compris sur les copies figées ;
- second passage sans effet ; refus sans mot de passe ; ni mot de passe ni nom réel dans le script ;
- secrétariat de wilaya sur la base de démo : refusé avant l'approbation (message arabe), refusé aux autres comptes,
  accepté après, une seule fois ; case à l'écran ; messages traduits.

Rejoués aussi : tests de la tâche 56, cachets et dossier d'approbation (suite 7), messages arabes (suite 2), exports.
Un test de la suite 7 attendait un refus pour le directeur du module 1 de la wilaya : il vise maintenant le directeur
du module 2. Écran : `tsc` et `lint` sans nouvel avertissement.

## Ce qui manque

- Le PDF du serveur (`export.pdf`) est en français ; le document arabe reste l'impression de l'écran du plan, qui
  montrait déjà les cachets.
- Si l'installation se fait après le 31/12/2026, le script ouvre le plan du semestre en cours à ce moment (S1 2027),
  pas S2 2026.

## Points à faire valider

1. **Secrétariat du plan de wilaya** : qui signe ? J'ai mis le directeur de la Protection civile de la wilaya (module 1),
   après l'approbation du wali. Le dossier réel ne montre que la case communale.
2. **Missions en relèvement** : le classement de `MISSIONS_RELEVE` est un choix du jeu de données. Pour le module 1
   (« Évacuer les sinistrés vers les lieux sûrs ») et le module 12 (« Mettre à disposition les moyens de transport »),
   aucune mission type ne relève clairement du relèvement.
3. **Moyens ajoutés** aux modules 4, 5, 6, 11, 12 et 13 : génériques et fictifs.
4. **Moyens du plan de wilaya** : la fiche reprend tous les moyens de la wilaya, communes comprises (comportement
   existant de l'application). La fiche wilaya du module 1 liste donc 18 lignes (9 de la wilaya, 9 d'El Kseur).
5. **Date de la délibération** : le jour du lancement (la règle refuse une date future).
