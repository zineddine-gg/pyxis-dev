# Suite 4, tâche 27 : données personnelles (loi n° 18-07 du 10 juin 2018)

Branche : `suite4-27-donnees-personnelles`, partie de `suite3-24-integration`. Rien n'est poussé sur `main`. L'IA
n'est pas touchée ; les 13 modules et les 2 phases ne changent pas. Tous les textes nouveaux sont en français et en
arabe ; les durées par défaut sont un **choix de l'application**.

## Ce qui est fait

1. **Inscription (art. 7 et 8).** Deux cases obligatoires : « J'ai lu la notice « Confidentialité » » et « J'ai 18 ans
   ou plus, ou l'accord de mon représentant légal ». Le serveur refuse l'inscription sans l'une ou l'autre (message fr
   et ar) et garde la date de l'accord (`utilisateurs.consentement_le`). La notice est dépliable sur la page
   d'inscription. L'ancienne case « J'accepte les conditions et la politique de confidentialité » renvoyait vers des
   liens vides (`#cg`, `#conf`) : elle est remplacée par ces deux cases.
2. **Notice « Confidentialité » (art. 9 a-b, 18 a, 32), fr et ar,** sur l'accueil et à l'inscription
   (`NoticeConfidentialite.tsx`) : responsable du traitement et contact (réglages de l'administrateur, sinon « à
   renseigner par l'administrateur »), finalités, données collectées (aucun champ de santé), base légale (mission
   d'intérêt public, art. 7 ; intérêts vitaux pour les blessés, art. 18 a), destinataires, durées (lues dans les
   réglages), droits et délai de 10 jours. La phrase « … ne sont transmises à aucun serveur » est retirée (fr et ar).
   Route publique `GET /api/confidentialite` (et `/referentiel` pour les libellés fr/ar des motifs).
3. **Durées de conservation (art. 9 e)** dans `parametres` (`_ADDED_COLUMNS`), réglables page Paramètres :
   signalements clos ou rejetés 24 mois (6 à 120), comptes citoyens sans connexion 36 mois (6 à 120), journal des
   actions 60 mois (12 à 120), adresses IP du journal d'accès 30 jours (1 à 365). Purge périodique
   (`donnees_personnelles/purge.py`), au plus une fois par heure dans la boucle des tâches et dans Celery beat :
   - signalement : photo supprimée, description et adresse vidées, position arrondie au centième (environ 1 km),
     `anonymise_le` daté ; le signalement reste compté dans les statistiques ;
   - compte citoyen : nom « Compte effacé », adresse `compte-<id>@compte-efface.invalid`, téléphones et commune
     vidés, mot de passe aléatoire, compte désactivé, notifications supprimées, ses signalements anonymisés ;
   - journal : lignes plus anciennes que la durée **et** que le déclenchement du plus ancien plan non levé, sauf
     celles d'un plan non levé ; la suppression passe par une trace `journal_purges` que les déclencheurs de la base
     vérifient (le journal reste en ajout seul pour tout le reste) ; ligne `JOURNAL_PURGE` au journal ;
   - fichiers `cadm-acces.log.*` du dossier `JOURNAL_ACCES_DOSSIER` (nouveau réglage) ;
   - rien de ce qui sert à un plan non levé (signalements de sa commune ou de sa wilaya, lignes du plan) n'est effacé.
4. **« Mes données » (art. 34)** pour tout compte connecté (citoyen, espace pro, et compte sans rôle par l'API) :
   compte, signalements, notifications, demandes, accords et positions GPS, actions du journal (action, objet,
   date) ; export JSON. Consultation et export journalisés.
5. **Demandes de rectification ou d'effacement (art. 35)** : motifs prédéfinis (fr et ar) + précision dictée
   (obligatoire pour « Autre »). Échéance à 10 jours ; une seule demande en cours par type (409). L'administrateur de
   la wilaya est prévenu, reçoit un rappel deux jours avant l'échéance puis un avis de retard (une fois chacun). Il
   marque la demande faite ou la refuse avec un motif ; le citoyen est prévenu. Un effacement fait anonymise le
   compte (et ses signalements, sauf ceux utiles à un plan non levé : leur nombre est rendu à l'administrateur).
   Chaque action est journalisée. Nouvelle permission `donnees:gerer` (administrateur).
6. **Registre des violations (art. 38 et 43)** tenu par l'administrateur de la wilaya : date, nature (liste + précision),
   personnes touchées, mesures (liste + précision), autorité prévenue oui/non et date. Contrôles côté serveur (date
   future refusée, au moins une mesure, précision pour « Autre », date obligatoire si l'autorité est prévenue).
   Inscription et modification journalisées.
7. **Écrans** : page citoyen `/mes-donnees` (et `/pro/mes-donnees`), page administrateur « Données personnelles »
   (demandes avec échéance et retard, registre), section « Données personnelles » de la page Paramètres.
8. **AUDIT_CONFORMITE.md** : lignes des art. 7, 8, 9 a-b, 9 e, 18, 32, 34, 35, 38 passées à « conforme » ; art. 12 à 14
   et 43 : éléments écrits, démarches hors code ; points 4 à 7 et 9 à 11 marqués faits.
9. **INSTALLATION.md** § 10 : réglages à renseigner, purge, `JOURNAL_ACCES_DOSSIER`, rotation des journaux Docker.

## Corrections faites en chemin (avec un test chacune)

- La suppression des traces GPS du suivi (tâche 13) tournait dans la boucle des tâches mais manquait au planificateur
  Celery (`worker.py`) : ajoutée. Un test vérifie maintenant que chaque tâche de la boucle est aussi dans Celery.
- Le changement des réglages écrivait leurs valeurs au journal : les textes (responsable, contact) y sont maintenant
  notés « modifié », sans leur contenu.

## Tests ajoutés ou modifiés

- `backend/tests/test_suite4_donnees_personnelles.py` (20 tests) : inscription refusée sans chaque case, date de
  l'accord ; date de dernière connexion ; notice et réglages (bornes, droits, contact absent du journal) ; « Mes
  données » et export journalisés ; demande de rectification (motifs, échéance, 409, notifications, refus, 404) ;
  effacement (compte et signalement anonymisés, photo supprimée, connexion refusée) ; signalement gardé sous un plan
  non levé ; rappel puis retard une seule fois ; purge des signalements, des comptes inactifs, du journal (lignes d'un
  plan gardées, suppression directe toujours refusée), des fichiers du journal d'accès ; journal d'accès écrit dans le
  dossier choisi ; registre des violations ; tâches périodiques dans Celery ; écrans (notice, cases, routes, textes fr
  et ar, menu arabe).
- `conftest.py`, `test_auth.py`, `test_comptes_sans_role.py`, `test_access.py`, `charge/scenario.py` : l'inscription
  envoie les deux cases ; nouvelles routes publiques et routes « propres » du compte.
- `test_suite3_securite.py` : les quatre routes « Mes données » et demandes de droits sont ajoutées à la liste relue
  des routes ouvertes à tout compte (son propre compte seulement) ; `test_admin_wilaya.py` : les réglages renvoyés
  comprennent le responsable, le contact et les quatre durées.

## Vérifications

- Suite complète (`pytest -n 6`) : 881 réussis, 6 ignorés (outils absents sur cette machine), aucun échec.
- `npx tsc -b` et `npx oxlint` : sans erreur (seuls les 2 avertissements déjà connus de `AssistantPage.tsx`, IA, non
  touchée).

## Points à faire valider

1. **Durées par défaut** (24, 36, 60 mois, 30 jours) : choix de l'application, aucun texte ne les fixe.
2. **Comptes sans date de connexion** (créés avant cette tâche) : la durée part du premier passage de la purge, pour
   ne pas anonymiser d'un coup tous les anciens comptes.
3. **Comptes professionnels** : la purge des comptes inactifs ne touche que les citoyens ; les comptes de la chaîne
   ORSEC sont gérés par l'administrateur (désactivation). À confirmer.
4. **Journal d'accès sur la sortie standard** : sans `JOURNAL_ACCES_DOSSIER`, les adresses IP restent dans les journaux
   de l'hébergement (Docker), hors de portée de l'application ; la rotation est documentée.
5. **Conversations avec l'assistant IA** : non reprises dans « Mes données » ni effacées (l'IA n'est pas touchée). À
   traiter quand l'IA pourra être modifiée.
6. **Détails du journal** : « Mes données » montre l'action, l'objet et la date de chaque ligne, pas ses détails
   (qui peuvent concerner d'autres personnes).
7. **Demandes d'un citoyen sans commune** : sans wilaya connue, la demande est visible par les administrateurs de
   toutes les wilayas. À confirmer.
8. **Responsable du traitement et contact** : texte libre de l'administrateur (200 caractères), seul texte libre
   ajouté : ce sont des noms et des coordonnées, pas un motif.
9. **Ce que protège un plan non levé** : un plan communal garde les signalements de sa commune, un plan de wilaya ceux
   de toutes les communes de la wilaya, et toutes les lignes du journal qui le nomment ; le journal n'est purgé
   qu'avant le déclenchement du plus ancien plan non levé.
10. **Position arrondie au centième** d'un signalement anonymisé (environ 1 km) : gardée pour les statistiques par
    zone. Choix de l'application.

## CI : déclenchement

La branche partait de `suite3-24-integration`, dont la CI ne suivait pas encore les branches `suite4-*` : le premier
envoi n'a lancé aucun passage. Ajout de `"suite4-*"` aux déclencheurs de `.github/workflows/ci.yml` (même ligne que
les tâches 25 et 26), avec un test (`test_suite4_donnees_personnelles.py::test_la_ci_suit_les_branches_de_la_suite_4`).

## Résultat final

CI au vert sur `4091330` (exécution 49387214329) : docker success, charge success, sauvegarde success, backend success, frontend success. Branche poussée, pas de push sur `main`.
