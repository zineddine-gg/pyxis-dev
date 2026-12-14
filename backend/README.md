# API CADM (FastAPI + PostgreSQL)

Serveur Python de la plateforme de gestion des catastrophes, recentré sur la **chaîne du plan ORSEC**
(ordre de changement n° 04, puis sprints 3 et 6) : dix rôles, contrôle d'accès côté serveur par rôle, module et territoire.

| Rôle | Fonctionnalités |
|---|---|
| Citoyen | Signaler (type, description, commune ou GPS, photo, personnes), suivre ses signalements, recevoir les consignes de sa commune |
| Agent de module | Disponibilité, tâches (états et compte rendu), **alerte à son PCO** (hors de contrôle ou très grave, le « message radio »), réponse aux appels des plans |
| Responsable de module (PCO) | **Protection civile (module 1)** : reçoit seule les signalements, vraie ou fausse alerte, type et gravité, part en premier, **demande des renforts avec leurs missions** (OC-11). **Autres modules** : prévenus après la confirmation, acceptent ou refusent un renfort. Tous : envoyer ses agents, alertes du terrain, clôturer, déclarer « hors de contrôle » (prévient le PCF) |
| Directeur de module (PCF) | Situations hors de contrôle remontées par les PCO, **demande au président de l'APC de déclencher le plan**, effectifs — ne traite pas les alertes des citoyens |
| Président de l'APC, wali, ministre | Demandes de déclenchement, déclencher / changer la phase / lever le plan de leur niveau, propositions d'escalade, effectifs, demander le niveau supérieur ; le président de l'APC (commune) et le wali (wilaya) disent au PCF du module 4 « Communication et information » quoi annoncer à la population (sprint 6, D16 : avant, c'était le secrétaire général, dont les anciens messages restent lisibles) |
| Compte sans rôle (sprint 6, D9) | Créé par l'administrateur dans sa wilaya, sans rôle ni module : profil « responsable » (futur directeur ou suppléant : un fixe de 9 chiffres en 034 et deux mobiles de 10 chiffres en 05, 06 ou 07) ou « agent » (deux mobiles). Se connecte et lit son profil (`GET /api/auth/me`) et ses désignations (`GET /api/designations/moi`), aucun autre accès (403) jusqu'à sa désignation. Indicatifs du fixe : `TELEPHONE_FIXE_INDICATIFS` |
| Désignations (sprint 6, OC-10) | Le **secrétaire général** de la wilaya (plan de wilaya) ou de la commune (plan communal) désigne le **directeur (PCF)** de chacun des 13 modules parmi les comptes existants ; le directeur reçoit ses droits à ce moment. Le directeur désigne ses **deux suppléants (PCO)** et ses **agents** ; il recense ses moyens matériels dans « Moyens ». L'administrateur ne donne plus les rôles de module (403) : il crée les comptes sans rôle. Désignation pour le semestre en cours (effet immédiat) ou pour le prochain (à partir du 15/11 ou du 15/05 : un directeur désigné d'avance prépare son équipe et la fiche de son module avant l'échéance) |
| Semestres ORSEC (sprint 6, OC-10) | Plan « ORSEC S1 / S2 » ; **bascule automatique** des désignations le 1er janvier et le 1er juillet (au démarrage et toutes les minutes) ; un groupe (directeur, suppléants, agents) sans désignation prévue est reconduit et signalé ; pendant un plan déclenché, l'équipe du territoire reste en place jusqu'à la levée. Rappel au SG un mois et demi avant ; plan non remis à l'échéance signalé au SG, à l'autorité et à l'administrateur (« la pénalité sera décidée plus tard ») ; historique : rôles datés par semestre, anciens plans, plans déclenchés et bilans |
| Administrateur (rattaché à une wilaya) | Comptes de sa wilaya (jamais un administrateur ni le ministre), communes et voisinage de sa wilaya, historique des signalements de la wilaya et bannissement d'un auteur abusif, modules et organismes, consignes aux citoyens, délai de relance (la table « type → modules » est fixe depuis l'OC-11) |
| Moyens matériels | Le PCO recense ceux de son module dans sa commune et indique leur état ; le PCF et les autorités consultent ceux de leur territoire |

Règles appliquées par la couche métier (services) : RG-O02 à RG-O21 de l'OC-04 — routage vers le PCO de la
Protection civile (repli : le PCO le plus proche, jamais le PCF) ; une fois l'alerte confirmée, les autres modules de
l'intervention sont prévenus et partent sur demande de renfort (OC-11), agents du module et de la commune du PCO, chaîne **agent → PCO → PCF → président de l'APC** quand la situation échappe au module (sans PCF, la demande
part directement au président de l'APC), relance, déclenchement avec englobement, mobilisation, appel des agents et cascade d'alerte,
escalade proposée, phases, levée, exercices. Les autorités ne reçoivent que des événements de plan. Chaque décision est
inscrite au journal, en ajout seul.

## Architecture en couches

Un module par domaine, chaque module découpé en couches
`router (API) -> service (règles métier, transactions, journal, notifications) -> repository (accès aux données) -> models (tables)`.

```
app/
  main.py, seed.py, migrations.py (OC-04, OC-10), tasks.py (relance, révision, bascule semestrielle)
  core/            config, database (sessions, transaction atomic), security, exceptions, access/ (rôles, permissions)
  modules/
    auth/          comptes, rôles, rattachements, disponibilité
    territoires/   commune → wilaya → national, voisinage
    organismes/    13 modules, organismes, catégories C1–C10, table type → modules
    signalements/  signalements, routage vers les modules, historique de la wilaya et bannissement (moderation.py)
    interventions/ interventions, affectations des agents, demandes de renfort et missions (modèles)
    renforts/      OC-11 : missions suggérées par module et par type (DPC et équipe), demande, réponse, suivi
    plans/         demandes de déclenchement, plans, mises en alerte, participations, escalade, paramètres
    moyens/        moyens matériels des modules par commune
    notifications/ notifications (interrogées toutes les 10 s par le front)
    journal/       journal des décisions (ajout seul)
    designations/  OC-10 : semestres (periodes.py, horloge.py), désignations (service.py), bascule et avis (bascule.py),
                   historique (historique.py), routes /api/periodes, /api/designations, /api/admin/horloge
    incidents/, missions/, alertes/, renforts/, plans_orsec/
                   sprints 1-2, hors périmètre de l'OC-04 : tables gardées, routes débranchées
```

## Installation

1. **Base de données** : SQLite pour essayer tout de suite (`DATABASE_URL=sqlite:///./cadm-dev.db`), ou
   PostgreSQL avec pgAdmin (WAMP ne contient que MySQL/MariaDB : installez PostgreSQL, l'installeur inclut pgAdmin).
2. **Environnement Python** (dossier `backend/`) :
   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. **Configuration** : copiez `.env.example` en `.env` et réglez `DATABASE_URL`, `DEMO_PASSWORD` et `JWT_SECRET`
   (obligatoire depuis la suite 3 : le serveur refuse de démarrer avec la valeur d'exemple ou un secret de moins de
   32 caractères ; `python -c "import secrets; print(secrets.token_hex(32))"`). Voir `docs-projet/AUDIT_SECURITE.md`.
   Avec PostgreSQL, la base `cadm` est créée automatiquement au premier démarrage.

## Lancer

```
.venv\Scripts\activate
uvicorn app.main:app --reload --port 8000
```

Documentation interactive : http://127.0.0.1:8000/docs. Le frontend (`npm run dev` à la racine) envoie ses appels `/api` vers ce serveur.

Au démarrage : création des tables et des colonnes manquantes, référentiel (rôles, niveau national, wilaya de Béjaïa,
ses communes et ses wilayas limitrophes, modules, organismes, catégories, table type → modules, paramètres), migration
des comptes des sprints 1-2 (voir `docs/OC-04_plan_implementation.md`) et jeu de démonstration si `SEED_DEMO_DATA=true`.
La relance des demandes de déclenchement tourne en tâche de fond (`TACHES_PERIODIQUES=true`) ; à la main : `python -m app.tasks`.

**Semestres ORSEC (OC-10).** Au démarrage, chaque compte de module existant reçoit sa désignation du semestre en cours
(ses droits ne changent pas), les plans existants sont rattachés à leur semestre, puis la bascule s'applique (même
fonction que la tâche de fond, toutes les `INTERVALLE_TACHES_SECONDES`, et que le bouton de démonstration). Au tout
premier passage, le semestre en cours est seulement noté : ni reconduction ni retard pour un semestre commencé avant la
règle. Avec `PLANIFICATEUR=celery`, la bascule tourne dans le worker (`cadm.appliquer_periode`, toutes les 10 minutes).

**Horloge de démonstration (revue).** `DEMO_HORLOGE=true` (jamais en production, absent de Docker et du `.env` livré)
ajoute à l'espace administrateur « Avancer au prochain semestre » : le serveur passe au 1er jour du semestre suivant et
applique la vraie règle de bascule ; « Revenir à la date réelle » ne défait rien (la bascule ne recule jamais : repartir
d'une copie de la base pour rejouer). Une base avancée le reste (`horloge_avancee`, bandeau sur les pages) et un
avertissement s'affiche au démarrage. Sans ce réglage, les routes `POST /api/admin/horloge/...` répondent 404. Pour la
démonstration, gardez `PLANIFICATEUR=asyncio` (le worker Celery garde l'heure réelle).

Comptes de démonstration (mot de passe `DEMO_PASSWORD`) : voir le tableau du `README.md` à la racine
: à El Kseur et à Béjaïa, un PCO et un agent par module (`resp.m1.elkseur@` … `resp.m13.bejaia@`,
`agent.m1.elkseur@` … `agent.m13.bejaia@`), `apc.elkseur@`, `apc.bejaia@`, `citoyen.elkseur@`, `citoyen.bejaia@` ;
`pcf.elkseur@`, `pcf.bejaia@`, `pcf.m2.elkseur@` … `pcf.m13.bejaia@` (PCF des communes, un par module), `directeur.m1@` …
`directeur.m13@` (PCF de la wilaya), `sg.elkseur@`, `sg.bejaia@`, `sg.wilaya@` (secrétaires généraux), `wali@`, `ministre@cadm.dz`. Les communes fictives A à E ne servent qu'aux tests
(`tests/jeu_de_test.py`).
Agents supplémentaires : `agent2.m1.elkseur@` … `agent6.m1.elkseur@` (Protection civile), `agent2.m10.…`, `agent3.m10.…`,
et `agent2.mN.…` pour chacun des autres modules, de même à Béjaïa. Chaque compte de démonstration a deux numéros fictifs.
Administrateur (wilaya de Béjaïa) : `admin@cadm.dz` / valeur de `SEED_ADMIN_PASSWORD` (`backend/.env`). Les administrateurs créés avant cette règle sont
rattachés à la wilaya de Béjaïa au démarrage.

Les comptes créés par les versions précédentes sont migrés vers les rôles actuels (le gestionnaire et le PCO deviennent
responsables du module 1, les intervenants des agents de module, l'agriculteur un citoyen ; prévisionniste et
exploitant sont désactivés). Ils gardent leur mot de passe.

Pour repartir de zéro avec SQLite : arrêtez le serveur, supprimez `cadm-dev.db`, relancez.

`sql/schema.sql` contient le schéma en SQL, pour le consulter ou le créer depuis pgAdmin (*Query Tool*).

## Tests

```
.venv\Scripts\python -m pytest
```

Tests unitaires des services (sans HTTP), tests d'API (permissions, codes 400 / 403 / 409) et scénario de recette de
bout en bout (`tests/test_orsec_scenario.py`). Les tests utilisent une base SQLite en mémoire et ne touchent pas à votre base.

Couverture (KPI-03, objectif 80 % au global, 90 % sur la chaîne ORSEC, le rapport et la rédaction du plan) :

```
.venv\Scripts\python -m pytest --cov=app --cov-report=term-missing --cov-fail-under=80
```

Sprint 6 (OC-10) : `tests/test_designations.py` (désignations SG → directeur → suppléants et agents, refus expliqués,
plan déclenché, administrateur), `tests/test_cycle_semestre.py` (semestres, bascule, reconduction, bascule reportée,
rappel, retards, horloge de démonstration, reprise), `tests/test_historique.py` (rôles de l'époque, périmètre). Ils
fixent la date (fixture `jour`) : leur résultat ne dépend pas du jour où la suite est lancée.

Sprint 3 : `tests/test_sprint3.py` (rapport de levée, rapport général, rédaction du plan, contrôles CC-01 à CC-08,
moyens), `tests/test_interventions_completes.py`, `tests/test_dictee_metrics.py` (dictée vocale, métriques).
Dictée vocale (facultative) : `pip install -r requirements-dictee.txt` puis `python scripts/telecharger_modele_dictee.py`
(voir `docs/dictee_vocale.md`).

Le détail des scénarios, des règles de déclenchement, des contrôles de droits et de la couverture est décrit dans
[`docs/TESTS.md`](../docs/TESTS.md).
