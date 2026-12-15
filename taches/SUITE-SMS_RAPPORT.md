# SMS par SMS Gate en mode serveur local (branche `suite-sms-local`)

Demande de l'utilisateur (15/12/2026) : envoyer les SMS de CADM par SMS Gate (application Android open source
« SMS Gateway for Android », capcom6/android-sms-gateway) **en local**, pour qu'aucun message ne passe par un service
cloud (données confidentielles des usagers). Le passage par l'opérateur mobile algérien de la carte SIM est accepté.

Précision de l'utilisateur (15/12, pour la revue de sprint du 16/12) : les SMS servent **seulement à deux cas** :
1. **dire au PCF que le plan ORSEC est déclenché** ;
2. **donner une consigne aux citoyens d'un territoire**, par exemple aux citoyens d'El Kseur : « ne prenez pas la
   RN27 pour aller à Béjaïa, il y a des inondations ».

Base : `suite4-31-integration` (eb2665e). Branche `suite-sms-local` (le motif `suite-*` déclenche déjà la CI : aucune
modification de `ci.yml`, donc pas de conflit avec la suite 5). Rien n'a été touché à l'IA ni à l'analyse des photos.

## Constat avant la tâche

CADM n'envoyait **aucun SMS** : les notifications restent dans l'application (`notifier`, colonne `canal = "app"`).
Le SMS aux citoyens (D32) est cité dans `evacuations/service.py` et dans le bilan du sprint 8 comme « non fait ». Les
textes « SMS » de `i18n/admin.ts` et `i18n/index.ts` ne sont utilisés par aucun écran. Il n'y avait donc pas d'envoi
existant à remplacer : l'envoi par SMS Gate est **ajouté à côté** des notifications.

## Fait

Documentation lue le 15/12 (https://docs.sms-gate.app/getting-started/local-server/, `/features/sending-messages/`) :
`POST http://<ip du téléphone>:8080/message`, authentification Basic (identifiant et mot de passe affichés par
l'application), corps `{"textMessage": {"text": …}, "phoneNumbers": ["+213…"]}` (E.164), `id` facultatif (un id déjà
reçu est refusé : conflit), `simNumber` 1 à 3, réponse 202. C'est l'appel que Zineddine a essayé le 15/12 depuis son PC
(SMS reçu).

- **Les deux cas, et seulement eux (réglages par défaut)** :
  - `SMS_GATE_EVENEMENTS=["PLAN_DECLENCHE","CONSIGNES"]` et `SMS_GATE_ROLES=["directeur_module","citoyen"]` : un SMS
    ne part que si l'événement **et** le rôle du destinataire sont dans ces listes. Au déclenchement d'un plan,
    `PLAN_DECLENCHE` va aussi aux PCO, au P/APC, au wali… : seul le **PCF** (`directeur_module`) reçoit le SMS.
    `CONSIGNES` va aux **citoyens** du territoire du plan, avec les consignes du type de catastrophe (texte réglé par
    l'administrateur dans Modules > Consignes aux citoyens). Aucun code nouveau dans les plans : ce sont les
    notifications déjà envoyées au déclenchement (`plans/service.py`, `_notifier_declenchement`).
  - **Jamais d'exercice aux citoyens** : la règle existante (un plan d'exercice n'envoie pas `CONSIGNES`) est gardée,
    et le module SMS refuse en plus toute notification d'exercice (« [EXERCICE] ») à un citoyen. Le PCF reçoit
    l'exercice, marqué « [EXERCICE] ».
  - **Numéros fictifs de la démonstration** (0555… / 0661… posés par `seed.py` sur les comptes de démonstration) :
    **jamais de SMS**, ils peuvent appartenir à de vraies personnes. Seul un vrai numéro mis sur un compte reçoit.
  - **Liste blanche facultative** `SMS_GATE_NUMEROS` : si elle n'est pas vide, seuls ces numéros reçoivent un SMS
    (vérifié à la mise en file et à l'envoi). Conseillée pour la démonstration. Une liste sans numéro valide : personne.
- **Nouveau module `backend/app/modules/sms/`** :
  - `models.py` : table `sms_envois` (créée au démarrage, `create_all`) : notification, état (`a_envoyer`, `envoye`,
    `echec`, `abandonne`), référence envoyée à la passerelle, essais, dernière erreur, dates. **Ni numéro ni texte** :
    le numéro est lu sur le compte au moment de l'envoi, le texte sur la notification ; la ligne disparaît avec sa
    notification (`ON DELETE CASCADE`).
  - `passerelle.py` : appel HTTP de la passerelle. L'adresse du service cloud (`*.sms-gate.app`) est **refusée**
    (l'envoi reste désactivé) ; aucun proxy des variables d'environnement (`trust_env=False`) et aucune redirection
    suivie : la demande va droit au téléphone, à l'adresse réglée. Numéro du compte converti en `+213…`.
  - `service.py` : `preparer` met les SMS en file **dans la même transaction** que la notification (une action
    annulée n'envoie rien) ; `envoyer_en_attente` fait un essai par SMS et par tour (50 au plus), enregistre après
    chaque SMS, réessaie jusqu'à `SMS_GATE_ESSAIS_MAX`, abandonne un SMS plus vieux que `SMS_GATE_VALIDITE_MINUTES`
    ou dont le compte n'a plus de numéro autorisé. Le même identifiant est renvoyé à chaque essai : si le serveur
    s'arrête entre l'envoi et l'enregistrement, la passerelle refuse le doublon (409, compté comme envoyé).
- **`notifier`** (`notifications/service.py`) appelle `preparer` après avoir écrit les notifications. Désactivé
  (`SMS_GATE_ACTIF=false`, par défaut) : `preparer` ne fait rien (aucune ligne, aucun appel réseau) ; le comportement
  actuel ne change pas.
- **Tâche de fond** : `envoyer_sms` en fin de tour (`app/tasks.py`, boucle asyncio) et dans le worker Celery
  (`app/worker.py`, `cadm.envoyer_sms`, même intervalle que les relances).
- **Journal** : `SMS_ENVOYE`, `SMS_ECHEC`, `SMS_ABANDONNE` (objet `notification`), avec l'identifiant du compte
  destinataire, l'événement, le nombre d'essais et le motif ; **jamais le numéro ni le texte** (loi 18-07, art. 9) ;
  marqueur `exercice` quand la notification est d'exercice.
- **Réglages** (`app/core/config.py`, environnement seulement, jamais dans le code) : `SMS_GATE_ACTIF`, `SMS_GATE_URL`,
  `SMS_GATE_UTILISATEUR`, `SMS_GATE_MOT_DE_PASSE`, `SMS_GATE_NUMEROS`, `SMS_GATE_SIM`, `SMS_GATE_EVENEMENTS`,
  `SMS_GATE_ROLES`, `SMS_GATE_ESSAIS_MAX`, `SMS_GATE_VALIDITE_MINUTES`, `SMS_GATE_LONGUEUR_MAX`,
  `SMS_GATE_DELAI_SECONDES`. Décrits dans `docs-projet/INSTALLATION.md` § 13 et, en commentaire, dans les deux
  `.env.example`.
- `scripts/vider_activite.py` vide aussi `sms_envois` (avant `notifications`).

Aucune route, aucun écran, aucun événement de notification ajouté. Pas de texte d'écran nouveau (français / arabe).
Rien n'a été touché à l'IA ni à l'analyse des photos.

## Tests

`backend/tests/test_suite6_sms.py` (50 tests, faux serveur SMS Gate avec `httpx.MockTransport`, aucun envoi réel) :
- **les deux cas** : réglages par défaut (`PLAN_DECLENCHE`, `CONSIGNES` ; PCF, citoyen) ; au déclenchement, le PCF et
  le citoyen reçoivent le SMS, pas le PCO, l'agent, le P/APC ni le wali ;
- **démonstration d'El Kseur** (jeu de démonstration) : consigne du type C2 réglée sur « Ne prenez pas la RN27 pour
  aller à Béjaïa : inondations. », vrais numéros (inventés pour le test) sur `pcf.elkseur` et `citoyen.elkseur`, plan
  C2 déclenché par `apc.elkseur` : **exactement 2 SMS**, `PLAN_DECLENCHE` au PCF, `CONSIGNES` avec « RN27 » au
  citoyen ; même résultat **sans liste blanche** (les numéros fictifs des autres comptes restent muets) ; plan
  d'exercice : rien au citoyen ;
- jamais d'exercice aux citoyens ; numéros fictifs de la démonstration jamais appelés ; liste blanche (à la mise en
  file et à l'envoi ; liste sans numéro valide : personne) ;
- désactivé par défaut (aucune ligne, aucun appel) ; envoi au serveur local (adresse `/message`, accès Basic, numéro
  `+213…`, texte, identifiant) et journal sans numéro ni texte ; carte SIM ; événement hors liste et compte sans
  numéro ; liste réglable ; action annulée sans SMS ; exercice marqué ; texte coupé ; passerelle injoignable puis
  échec après les essais (même identifiant) ; refus définitif (400) ; doublon (409) ; redirection non suivie ; SMS
  trop ancien ; compte sans numéro au moment de l'envoi ; notification effacée ; adresse cloud ou invalide refusée,
  adresses locales acceptées ; réglage incomplet ; aucun proxy ; numéros ; tâche dans le tour asyncio et le worker
  Celery ; réglages documentés.

Résultats : voir « Résultat final ».

## Démonstration du 16/12 : ce qu'il faut faire

Une étape par ligne. Aucune valeur secrète ici : l'identifiant et le mot de passe sont ceux affichés par
l'application SMS Gate (écran « Local Server »).

1. Branche : `suite-sms-local` (partie de `suite4-31-integration`). La récupérer : `git fetch origin && git checkout suite-sms-local`.
2. Téléphone passerelle : application SMS Gate ouverte, « Local Server » activé, « Start Service », même Wi-Fi que le PC.
3. Noter l'adresse affichée par l'application (elle peut changer d'un jour à l'autre : la relire le jour même).
4. Dans `.env` à la racine (Docker) ou `backend/.env` (sans Docker), ajouter :
   - `SMS_GATE_ACTIF=true`
   - `SMS_GATE_URL=http://<IP du téléphone>:8080` (par exemple `http://192.168.1.50:8080`)
   - `SMS_GATE_UTILISATEUR=<identifiant affiché par l'application>`
   - `SMS_GATE_MOT_DE_PASSE=<mot de passe affiché par l'application>`
   - `SMS_GATE_NUMEROS='["+213XXXXXXXXX"]'` (le ou les numéros qui recevront les SMS pendant la démo)
   - `TACHES_PERIODIQUES=true` (déjà vrai par défaut) ; facultatif : `INTERVALLE_TACHES_SECONDES=15` pour que le SMS
     parte plus vite (60 s par défaut).
5. Redémarrer le serveur : `docker compose up -d --build backend` (ou, sans Docker, arrêter puis relancer
   `uvicorn app.main:app` dans `backend/`).
6. Mettre un vrai numéro sur le PCF : se connecter en `pcf.elkseur@cadm.dz`, page « Mes numéros » (`/pro/profil`), **premier** numéro (le SMS va au premier numéro du compte).
7. Mettre un vrai numéro sur le citoyen : en administrateur, Comptes > Liste des comptes, `citoyen.elkseur@cadm.dz`,
   premier téléphone. Le même numéro peut servir aux deux comptes (essayé : accepté).
8. Régler la consigne : en administrateur, Modules > Consignes aux citoyens, type **C2 (inondation)** : « Ne prenez pas
   la RN27 pour aller à Béjaïa : il y a des inondations. »
9. Cas 1 et cas 2 ensemble : se connecter en `apc.elkseur@cadm.dz` et déclencher un plan **C2 réel** (pas un exercice)
   sur El Kseur (la zone d'évacuation est demandée pour une inondation).
10. Attendre jusqu'à l'intervalle des tâches (60 s par défaut) : le PCF reçoit « CADM : … déclenché (inondation) :
    votre module est mobilisé… », le citoyen reçoit « CADM : … déclenché (inondation). Consignes : Ne prenez pas la
    RN27… ».
11. Vérifier : journal de CADM, actions `SMS_ENVOYE` (une par SMS, sans numéro ni texte) ; en cas d'échec,
    `SMS_ECHEC` avec le motif (par exemple « passerelle injoignable » : mauvaise IP ou téléphone hors du Wi-Fi). Le
    journal du serveur écrit aussi « SMS désactivés : … » si un réglage manque.

Rappels : un plan d'exercice n'envoie rien aux citoyens ; un compte qui garde son numéro fictif (0555… / 0661…) ne
reçoit rien ; l'adresse cloud de SMS Gate (`api.sms-gate.app`, affichée dans le Swagger du téléphone) est refusée,
seule l'adresse locale réglée dans `SMS_GATE_URL` est appelée.

## Pas fait

- **Envoi d'une consigne à la main** (texte libre tapé au moment de la crise, sans déclencher de plan) : pas fait. La
  consigne envoyée est celle du type de catastrophe, réglée par l'administrateur avant le déclenchement.
- **Écran d'administration** (état de la passerelle, SMS en échec, envoi d'essai) : pas fait, les réglages sont dans
  l'environnement comme demandé. L'état se lit dans le journal (`SMS_*`) et la table `sms_envois`.
- **Accusé de remise** (état « Delivered » lu sur le téléphone) : pas fait. « Envoyé » veut dire « accepté par le
  téléphone » (202), pas « reçu par le destinataire ».
- **SMS en arabe** : le texte est celui de la notification, écrit en français par le serveur.
- **Essai avec un vrai téléphone depuis CADM** : impossible ici (pas de téléphone sur le réseau de la CI). Fait
  seulement à la main par Zineddine (appel direct depuis son PC, SMS reçu le 15/12).

## Points à faire valider

1. **Rôles** : seul le PCF (`directeur_module`) reçoit le SMS du déclenchement ; pas le PCO (`responsable_module`).
   Ajouter `responsable_module` à `SMS_GATE_ROLES` si le PCO doit aussi le recevoir.
2. **Autres consignes aux citoyens** : seules les consignes envoyées au déclenchement (`CONSIGNES`) partent par SMS.
   L'alerte d'une autorité aux citoyens (`ALERTE_AUTORITE`) et les zones interdites ne partent pas par SMS ; à
   ajouter à `SMS_GATE_EVENEMENTS` si voulu.
3. **Volume** : sans liste blanche, tous les citoyens du territoire qui ont un vrai numéro reçoivent le SMS. Un
   téléphone envoie à son rythme et Android peut limiter le nombre de SMS d'une application (non vérifié ici) ; pour
   une commune entière, un seul téléphone ne suffit sans doute pas.
4. **Délai** : les SMS partent avec la tâche de fond, jusqu'à `INTERVALLE_TACHES_SECONDES` (60 s par défaut).
5. **Texte** : « CADM : » + le message de la notification, coupé à 459 caractères (environ 3 SMS) avec « … ».
6. **Validité** : un SMS non parti après 60 min n'est plus envoyé ; 5 essais au plus.
7. **HTTP en clair sur le réseau local** : le mode local de l'application parle en HTTP ; l'identifiant et le texte
   circulent en clair sur le réseau local. Réseau local fermé (Wi-Fi protégé, pas d'invité) à prévoir.
8. **Mode serveur privé** de SMS Gate (hébergé par la wilaya) : accepté par le code (toute adresse sauf
   `*.sms-gate.app`), non essayé.

## Résultat final

- Branche **`suite-sms-local`**, commit `f4bbfdc` (partie de `suite4-31-integration`, `eb2665e`). `main` et les
  branches `suite5-*` ne sont pas touchées.
- **CI verte** sur `f4bbfdc` (run 49538499557) : les 12 travaux réussis (backend, frontend, docker, sauvegarde,
  charge, tests d'écran des 7 thèmes).
- En local : `test_suite6_sms.py` 50 tests verts ; suite complète 974 verts, 25 sautés, 2 rouges
  (`test_memoire_modeles.py`, dictée) qui sont aussi rouges sur la base `eb2665e` en local (faster-whisper absent
  ici) et verts en CI.
- Reste à faire par l'équipe : l'essai avec le vrai téléphone, en suivant « Démonstration du 16/12 » ci-dessus.
