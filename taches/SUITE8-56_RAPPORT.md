# Suite 8 — tâche 56 : données du serveur de la faculté

Branche `suite8-56-donnees` (partie de `main`, f8a77f2).

## Ce qui est fait

`backend/scripts/donnees_serveur.py` remplit une base **vide** (SQLite ou PostgreSQL, selon `DATABASE_URL`) en
appelant l'API de l'application dans le même processus (pas d'insertion SQL) :

1. l'application prépare la base comme à son démarrage (tables, référentiels, administrateur créé à partir de
   `SEED_ADMIN_EMAIL` / `SEED_ADMIN_PASSWORD`) ;
2. l'administrateur crée les comptes (`POST /api/utilisateurs`) : autorités avec leur rôle, comptes de module **sans
   rôle** avec leur profil (règle D9 de l'application) ; les deux citoyens s'inscrivent par la page d'inscription
   (`POST /api/auth/register`, avec les deux cases cochées) ;
3. désignations du semestre en cours (`POST /api/designations`) par l'autorité de la vraie vie : le président de l'APC
   d'El Kseur désigne les 13 directeurs de la commune, le wali les 13 directeurs de la wilaya (décret 19-59, art. 43),
   puis chaque directeur (PCF) désigne ses deux suppléants (PCO n° 1 et n° 2) et ses cinq agents ;
4. moyens : chaque directeur saisit les moyens de `MOYENS_DEMO` de son module (`POST /api/moyens`), dans la commune et
   dans la wilaya.

Le journal, l'historique des désignations et les notifications sont donc ceux de l'application (208 « DESIGNATION_FAITE »,
213 « COMPTE_CREE »).

Commandes :

```
python scripts/donnees_serveur.py                      # remplit ou complète
python scripts/donnees_serveur.py --verifier           # compte sans rien écrire (code 0 si conforme, 1 sinon)
python scripts/donnees_serveur.py --csv /chemin/comptes_serveur.csv
```

Durée mesurée (SQLite, hachage des mots de passe par défaut) : environ 1 min 30.

## Comptes créés (216 en tout, rien d'autre)

| Rôle | Nombre | Adresses |
|---|---|---|
| administrateur | 1 | `SEED_ADMIN_EMAIL` (par défaut `admin@cadm.dz`) |
| wali | 1 | `wali@cadm.dz` |
| président de l'APC | 2 | `apc.elkseur@cadm.dz`, `apc.bejaia@cadm.dz` |
| secrétaire général | 2 | `sg.elkseur@cadm.dz` (commune), `sg.wilaya@cadm.dz` (wilaya) |
| directeur (PCF) | 26 | El Kseur : `pcf.elkseur@cadm.dz` (module 1), `pcf.m<n>.elkseur@cadm.dz` ; wilaya : `directeur.m<n>@cadm.dz` |
| suppléant (PCO) | 52 | `resp.m<n>.<unité>@cadm.dz` (n° 1), `resp2.m<n>.<unité>@cadm.dz` (n° 2) |
| agent | 130 | `agent.m<n>.<unité>@cadm.dz` (rang 1), `agent<r>.m<n>.<unité>@cadm.dz` (rangs 2 à 5) |
| citoyen | 2 | `citoyen.elkseur@cadm.dz`, `citoyen.bejaia@cadm.dz` |

Règle des adresses : `<unité>` vaut `elkseur` ou `wilaya` ; le rang 1 n'a pas de chiffre. Les adresses déjà utilisées par
`DemoAccounts.tsx` et les scripts d'essai (`resp.m1.elkseur`, `pcf.elkseur`, `pcf.m2.elkseur`, `agent.m1.elkseur`,
`agent2.m1.elkseur`, `directeur.m1`, `apc.elkseur`, `sg.elkseur`, `sg.wilaya`, `wali`, `citoyen.elkseur`…) sont gardées.

Personnes : noms fictifs tirés de `_PRENOMS` / `_NOMS` (app/seed.py), au format « Prénom Nom » pour que la fiche du plan
les découpe bien. Le titre réel du directeur (`titre_autorite`, ex. « Directeur de la Santé et de la Population ») est
dans la colonne `fonction` du CSV et sera repris comme fonction dans la fiche du plan (tâche 57) : le compte n'a pas de
champ « titre ».

Numéros (choix de l'application, même convention que `telephones_fictifs`) :
- deux mobiles par compte : `0555` + 6 chiffres et `0661` + 6 chiffres (crc32 de l'adresse) ; si deux adresses tombent
  sur le même nombre, la seconde prend le nombre suivant libre (règle déterministe) ;
- un fixe fictif `03400` + rang (9 chiffres, indicatif 034 suivi de 00) **pour les 78 directeurs et suppléants
  seulement** : l'application exige un fixe pour le profil « responsable », refuse un fixe pour le profil « agent » et ne
  donne de fixe qu'à un compte créé sans rôle (voir « points à faire valider »).

Mots de passe : jamais dans le code. `DONNEES_MOT_DE_PASSE` (tous les comptes ci-dessus) et `SEED_ADMIN_PASSWORD`
(administrateur), lus dans l'environnement ou dans `backend/.env`. Le script refuse de tourner si l'un manque ou fait
moins de 10 caractères.

`comptes_serveur.csv` (séparateur `;`) : `adresse, role, module, territoire, nom, fonction`, **sans mot de passe**, écrit
par défaut dans le dossier personnel (`~/comptes_serveur.csv`) ; le nom est aussi dans `.gitignore`.

## Garde-fous

- Base avec activité (signalements, plans déclenchés, alertes, mises en alerte, demandes de déclenchement,
  interventions, évacuations, points de situation, anciens incidents) : refus, avant toute écriture.
- Second passage : rien n'est recréé (comptes repérés par adresse, désignations par semestre, moyens par désignation).
  Le plan ORSEC rédigé (tâche 57) n'est pas de l'activité : le script peut être relancé après.
- `--verifier` lit avec un moteur à part et n'écrit rien (le test compare le fichier avant et après).
- Dans ce processus seulement : `SEED_DEMO_DATA=false` et `TACHES_PERIODIQUES=false` (pas de comptes du seed de
  démonstration ni de tâche de fond pendant le remplissage).

## Tests (`backend/tests/test_suite8_donnees_serveur.py`, 14 tests)

Effectifs exacts sur une base neuve (par rôle, par module et par unité, moyens, aucune activité) ; désignations faites
par la bonne autorité et journalisées ; numéros uniquement dans les plages fictives et sans doublon, fixe pour les
responsables seulement ; adresses connues gardées et noms fictifs ; CSV hors du dépôt sans mot de passe ; second passage
sans doublon ; `--verifier` sans écriture ; base vide ; refus sans mot de passe ou avec un mot de passe trop court
(4 cas) ; refus d'une base avec activité.

## Ce qui manque à cause de ce jeu de données, et ce que fait l'application

- **Pas de ministre** : les points de situation envoyés au ministre et les demandes d'appui au niveau national n'ont
  personne pour les lire (je n'ai pas repassé chaque écran sur ce jeu de données : à vérifier sur le serveur). Les
  scripts d'essai qui se connectent en `ministre@cadm.dz` échouent à la connexion.
- **Pas de walis des wilayas voisines** : l'appui d'une wilaya voisine n'a personne pour répondre.
- **Commune de Béjaïa sans équipe** : seuls le président de l'APC et un citoyen y sont rattachés (plus les agents de la
  wilaya, voir ci-dessous). Pas de `sg.bejaia`, pas de `pcf.*.bejaia`, `resp.*.bejaia`, `agent.*.bejaia` : le plan ORSEC
  de la commune de Béjaïa ne peut pas être ouvert (pas de SG) ni ses fiches remplies. `DemoAccounts.tsx` affiche encore
  `sg.bejaia`, `pcf.bejaia`, `pcf.m7.bejaia`, `resp.m1.bejaia`, `resp.m3.bejaia`, `agent.m1.bejaia` : je ne l'ai pas
  changé (il sert aussi aux PC de démonstration).
- **Pas de cellule de veille** (`veille.bejaia@cadm.dz`) : le thème d'essai qui l'utilise ne peut pas tourner sur ce
  serveur.
- **Moyens** : `MOYENS_DEMO` n'a de moyens que pour les modules 1, 2, 3, 7, 8, 9 et 10 (24 lignes par unité, 48 en tout) ;
  les modules 4, 5, 6, 11, 12 et 13 n'ont aucun moyen recensé. *Corrigé par la tâche 57 : deux moyens fictifs par
  module ajoutés (`MOYENS_COMPLEMENT`), 72 lignes en tout.*
- **Semestre** : les désignations sont celles du semestre en cours au moment du lancement (« ORSEC S2 2026 » le 16
  décembre 2026). Au 1er janvier, la bascule de l'application ouvre S1 2027 : sans reconduction préparée, les comptes
  redeviennent sans rôle (règle de la bascule déjà en place, `app/seed.py`).

## Points à faire valider

1. **Agents de la wilaya rattachés à la commune de Béjaïa** : l'application exige qu'un agent soit rattaché à une
   commune de l'unité. J'ai pris le chef-lieu (Béjaïa). Autre choix possible : El Kseur, pour que seuls la wilaya et
   El Kseur aient des comptes de module.
2. **Fixe pour tous les comptes** : la demande parle d'un fixe par compte, mais l'application refuse un fixe pour un
   agent et pour un compte créé avec un rôle (wali, P/APC, SG, citoyen, administrateur). Seuls les 78 responsables en
   ont un. Je n'ai pas changé cette règle.
3. **Titre du directeur** : gardé hors du nom du compte (colonne `fonction` du CSV, fonction dans la fiche). Le mettre
   dans le nom (« Prénom Nom — Directeur de… ») gênerait le découpage prénom / nom de la fiche du plan.
4. **Plages 0555 / 0661 et 034 00** : ce sont des choix de l'application, pas des plages réservées par un texte ; des
   numéros réels peuvent exister dans ces plages. Aucun SMS ne doit partir vers eux (passerelle éteinte par défaut).
5. Date d'installation : si le serveur est installé après le 31 décembre 2026, le semestre en cours sera S1 2027 et le
   plan « S2 2026 » de la tâche 57 sera un semestre passé.
