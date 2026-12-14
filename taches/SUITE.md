# Suite du travail après la réunion des lots L1 à L6 (12/12/2026)

`main` contient les 6 lots réunis (L1 à L6) ET les corrections de la relecture de L3 et L5 (12/12, commit a5ee663) :
alertes d'exercice sans diffusion au public, zone d'évacuation exigée par le serveur pour C1, C2, C4, C5, C6, C9, anomalies
réservées à l'autorité et à la Protection civile, 4 mesures du relèvement (art. 18 ; loi art. 80), page citoyenne, textes
arabes. Les 6 tâches ci-dessous peuvent toutes être faites.

Choix validés par l'utilisateur (12/12), à garder : la reprise des activités économiques (mesure du relèvement) est suivie
par le module 13 ; une alerte d'EXERCICE est refusée s'il existe déjà un plan ou une alerte (réel ou exercice) du même type
sur le territoire, alors qu'une alerte RÉELLE n'est refusée que par un plan ou une alerte réels du même type.

Choix validés par l'utilisateur (14/12, suite 4, tâche 26), à garder : une fiche de module vide reste vide, jamais
remplie à partir d'une autre phase ou d'un autre module (03ب sans le responsable ni le suppléant de l'urgence) ; un plan
approuvé et visé est lu et imprimé dans une copie de son document figée à l'approbation définitive (réserves et moyens à
signaler compris) ; fiche 7ج rattachée aux phases, clé de la grille 09ج1 et annexes en français sous un titre arabe
validées ; le PCF ne reçoit pas chaque signalement (décret 19-59, art. 32 et 39) ; motifs de bannissement validés ;
la CI tourne sur Node 24 LTS ; aucune adresse électronique dans le journal, seulement l'identifiant du compte
(loi 18-07, art. 9).

Lire d'abord `CONSIGNES.md` (règles du projet). Les rapports des lots sont dans `taches/L3_RAPPORT.md`, `L5_RAPPORT.md`,
`L6_RAPPORT.md`.

Règles pour ces tâches :
- **Une branche par tâche, partie de `main`** : `suite-1-scenario`, `suite-2-relecture`, `suite-3-wali`, `suite-4-ci`,
  `suite-5-traductions`, `suite-6-documentation`. Ne jamais pousser sur `main`, jamais de force push.
- Faire les tâches dans l'ordre 4, 1, 2, 3, 5, 6, une à la fois, et pousser chaque branche quand elle est finie
  (la 4 d'abord : une base où toute la suite passe sert aux autres).
- Chaque correction de code a son test. Rien d'inventé : aucune donnée des autorités (zones, abris, consignes, numéros),
  aucune règle présentée comme « la loi dit » si ce n'est pas écrit dans le décret 19-59 ou la loi 24-04.
- Ne pas toucher à l'IA (`assistant_ia`, rag, AssistantPage) ni aux 13 modules et aux 2 phases.
- Si une règle n'est pas claire, ne pas trancher seul : l'écrire dans « points à faire valider » du rapport.
- À la fin de chaque tâche : un fichier `taches/SUITE-<n>_RAPPORT.md` (fait, tests et résultats, points à valider).

## Tâche 1 : scénario complet de bout en bout (branche `suite-1-scenario`)
Nouveau fichier `backend/tests/test_scenario_complet_l1_l6.py`, qui joue par l'API, avec les comptes de démonstration
d'El Kseur (fixtures de `tests/conftest.py`) :
1. Crise réelle : signalement d'un citoyen → confirmation par la Protection civile → mise en alerte du territoire par le
   P/APC (L3) → déclenchement du plan inondation (C2) avec sa zone d'évacuation (L3) → la Protection civile installe la
   tente (L4) → le PCO du module 1 demande un renfort du module 2 à son PCF → le PCF m1 valide → le PCF m2 accepte et
   choisit ses agents par leur nom → module 2 engagé, PCO m2 dans la tente (L1 + L4) → demande interne d'agents et de
   moyens (L4) → points de situation, passage en gravité critique et délais (L1) → « évacuation non faite » signalée par
   la Protection civile puis traitée par l'autorité (L3) → réquisition puis restitution (L4) → passage en relèvement,
   mesures de relèvement des modules (L5) → levée → rapport de levée (écran ET PDF) qui contient toutes les sections.
2. Exercice : exercice programmé par le P/APC → avis de la Protection civile → arrêt par l'autorité → lancement (plan
   d'exercice) → aucune notification au public, aucune donnée mélangée avec une crise réelle en cours → levée →
   rapport relié à l'exercice (L6).
3. Représentant : le P/APC délègue au SG (L2), le SG agit sur la crise, le P/APC est informé de ses actes.
Vérifier à chaque étape les droits (un compte d'une autre commune reçoit 403/404) et les notifications attendues.
Si le scénario révèle un défaut, le corriger avec un test.

## Tâche 2 : relecture croisée de L1, L2 et L4 (branche `suite-2-relecture`)
Ces lots ont été codés par Claude Code. Les relire avec un regard neuf (les rapports sont dans l'historique Git et dans
les commentaires du code) :
- L1 : renforts validés par le PCF, modules « en attente » / « engagés », délais selon la gravité, plusieurs plans par
  territoire (un par type).
- L2 : visa du wali sans refus, secrétariat de la commission par la Protection civile, suppléant n° 1 qui prend la place
  du directeur, représentant du wali ou du P/APC.
- L4 : tente du PCO et poste fixe du PCF (GPS avec accord, historique), renfort de PCF à PCF, demande interne du PCO à
  son PCF, messages entre PCF, réquisitions, contrôle des moyens (rappel après 6 mois), type de moyen « réserve ».
Chercher : droits trop larges ou trop stricts, fuites entre territoires, mélange exercice / réel, états incohérents,
courses, anciennes données illisibles, erreurs 500, textes arabes manquants. Corriger ce qui est confirmé (un test par
correction) ; lister le reste dans le rapport.

## Tâche 3 : le wali a la main sur les plans rattachés (branche `suite-3-wali`)
Décision de l'utilisateur : quand le wali déclenche le plan de wilaya d'un type, les plans communaux du même type sont
rattachés à ce plan (`plan_englobant_id`) et **le wali prend en charge** : il doit pouvoir DÉCIDER sur ces plans
rattachés (évacuation, traitement des anomalies, gravité, changement de phase, réquisitions, lecture de tout), pas
seulement les voir. Vérifier chaque action, corriger ce qui manque, garder les droits du P/APC sur son plan, prévenir le
P/APC des décisions du wali sur son plan, tout journaliser. Tests avec un plan de wilaya + un plan communal rattaché,
et avec deux plans de types différents.

## Tâche 4 : la suite complète au vert (branche `suite-4-ci`)
Lancer toute la suite (`cd backend && python -m pytest -q`) et la CI (`.github/workflows/ci.yml` : pytest, lint, build,
compileall). Corriger ce qui casse. Les tests de dictée et de traduction qui demandent les modèles (absents du dépôt)
doivent être sautés proprement, pas échouer.

## Tâche 5 : audit du français et de l'arabe (branche `suite-5-traductions`)
Tous les écrans touchés par L1 à L6 : aucun texte en dur, tout passe par `frontend/src/application/i18n/*.ts` en
français ET en arabe. Points connus : libellés des contrôles du plan (CC-01 à CC-12, envoyés en français par le serveur),
anciens textes en dur de `presentation/pro/renforts.tsx`, types de risque affichés en français sur la page citoyenne en
arabe. Terminologie arabe à garder : relèvement = « التعافي » (pas « إعادة التأهيل »), urgence = « الاستعجال ».
Le document du plan ORSEC (`ConsultationPlanPage`) est toujours en arabe. Pour les textes officiels (missions, consignes),
reprendre ce qui existe déjà en arabe dans l'appli ; ne pas inventer de traduction d'un texte officiel : le signaler.

## Tâche 6 : documentation technique (branche `suite-6-documentation`)
Un fichier `docs-technique/LOTS_L1_L6.md` pour l'équipe (front, back, pôle IA) : par lot, les nouveaux modules, routes
(méthode, chemin, qui peut l'appeler), tables et colonnes, événements de notification, écrans, réglages de l'admin, et
les choix de l'application (ce qui ne vient pas des textes). Court et exact : relire le code, ne rien supposer.
