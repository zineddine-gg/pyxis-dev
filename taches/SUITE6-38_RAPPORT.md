# Suite 6, tâche 38 : l'assistant cherche dans les données de l'application

Branche : `suite6-38-recherche`, partie de `suite7-53-integration` (commit `79c8774`).

## En une phrase

Quand la question porte sur des personnes, des chiffres ou l'état des plans, l'assistant répond **avec les données de
l'application**, par des fonctions de lecture écrites à la main, avec **les droits du compte connecté**. Il ne fait
jamais écrire de requête au modèle. Le modèle n'est même pas appelé pour ces questions. Il répond aussi quand l'IA est
éteinte. Une question sur un texte, une règle ou une procédure part, comme avant, vers les documents.

## Ce qui change dans le code existant (à reporter à la main)

Seules les retouches permises par la consigne :

| Fichier | Retouche |
|---|---|
| `backend/app/modules/assistant_ia/service.py` | 1 import et un point d'appel au début de `poser_question` (2 lignes) et de `poser_question_stream` (3 lignes) ; aucune ligne retirée |
| `backend/app/modules/assistant_ia/schemas.py` | champs ajoutés : `choix`, `langue`, `reafficher` (entrée) ; `origine`, `blocs`, `source_donnees`, `exercice`, `message_id`, `langue` (sortie) ; longueur minimale de la question 3 → 1 (« 1 », « oui », « non » sont des réponses) |
| `backend/app/core/messages_ar.py` | une ligne : « Réponse introuvable. » en arabe |
| `frontend/.../NoticeConfidentialite.tsx` | un paragraphe « Assistant » (loi 18-07), clés `s6.notice` dans `i18n/suite6.ts` |
| `docs-projet/AUDIT_CONFORMITE.md` | une ligne (fiche du traitement, loi 18-07) |
| `backend/tests/test_assistant_ia.py` | la question trop courte devient la question vide (« ab » n'est plus refusé) |
| `backend/tests/test_lint_suite11.py` | « l'IA n'est pas touchée » devient « seules les retouches permises » : RAG et `AssistantPage.tsx` identiques à `main`, seuls `schemas.py` et `service.py` modifiés dans `assistant_ia` (au plus 8 lignes ajoutées et aucune retirée dans `service.py`), le reste en fichiers nouveaux sous `assistant_ia/base/` |

Tout le reste est nouveau : `backend/app/modules/assistant_ia/base/` (10 fichiers) et deux tables créées par
`create_all` (pas d'Alembic, aucune colonne ajoutée à une table existante) :

- `assistant_dialogues` : l'état du dialogue par conversation (sujet en cours, question en attente, nombre de
  précisions demandées), gardé sur le serveur ;
- `assistant_requetes_base` : pour chaque réponse tirée de la base, les **paramètres** de la lecture (jamais le
  résultat), pour « Afficher à nouveau ».

`AssistantPage.tsx` n'est pas touché : l'écran viendra avec la tâche 39. Les blocs typés sont déjà dans la réponse ;
l'écran actuel affiche leur texte, qui est aussi la réponse en clair.

## 38.1 Comprendre la question

`base/vocabulaire.json` et `base/analyse.py`, sans modèle :

- synonymes des 13 modules (module 1 = protection civile, PC, pompiers, secours, الحماية المدنية ; module 2 = police,
  gendarmerie, sécurité, الأمن ; etc.), des rôles (PCF = directeur, chef de module, مدير المقياس, مدير الوحدة,
  مسؤول المقياس ; PCO = responsable, suppléant ; P/APC = maire, رئيس البلدية ; wali ; SG) ;
- formes familières et fautes : « c qui », « num », « tel », « directurs », « protection civil », « amizur » (distance
  d'édition tolérée selon la longueur du mot) ;
- arabe : article ال enlevé, lettres unifiées (أ إ آ → ا, ة → ه, ى → ي), noms des communes en arabe du vocabulaire ;
- noms des communes lus dans la table des territoires (1 500 communes : 5 à 22 ms par phrase mesurés ici).

## 38.2 Dialogue

`base/dialogue.py`. Les questions de précision sont écrites dans le code, avec des choix comptés
(« Directeurs (PCF) : 13 », « Agents disponibles : 6 »…) et « Autre chose ». Réponse par toucher (identifiant du
choix), par « 1 », « le premier », « الأول », ou en dictée (le texte dicté arrive comme une question).

- Le sujet est gardé d'un tour à l'autre : « c'est qui les directeurs des modules » puis « et leurs numéros ».
- Corrections : « non, le PCO », « pas El Kseur, Amizour », « annule ».
- Au plus **2 précisions**, puis le résultat le plus utile avec « J'ai supposé : … ».
- Un seul résultat possible → réponse directe. Homonymes → « Plusieurs personnes portent ce nom. Laquelle ? ». Commune douteuse → « Vous voulez dire
  Amizour ? » (oui / non). Nouveau sujet → l'ancien est oublié.
- L'état du dialogue est sur le serveur (`assistant_dialogues`) ; le navigateur n'envoie que l'identifiant du choix.

## 38.3 Familles de questions et fonctions de lecture

`base/lecteurs.py`. Chaque fonction reçoit l'utilisateur connecté (obligatoire) et réutilise les services des écrans
(`InterventionService`, `PlanService`, `MoyenService`, `ZoneRisqueService`, `EvacuationService`, `RedactionService`,
`kpi`…) ; une `PermissionDeniedError` du service devient « pas accessible avec ce compte ».

| Page de l'application | Exemple de question | Fonction |
|---|---|---|
| Fiche du module, Mon équipe, Agents, Désignations, Comptes | « numéro du PCF de la protection civile à El Kseur » | `lire_personnes` |
| Mes tâches | « mes tâches » | `lire_taches` |
| Interventions, Coordination | « interventions en cours » | `lire_interventions` |
| Plan ORSEC, Situation, Appels, Demandes | « plans en cours » | `lire_plans` |
| Tableau de situation, Points supérieurs, Comptes rendus | « bilan des victimes » | `lire_bilan` |
| Plan ORSEC, Rapports, Historique des semestres | « dernières décisions » | `lire_decisions` |
| Alertes du module, Historique, Mes signalements | « signalements » | `lire_signalements` |
| Interventions (renforts) | « renforts à valider » | `lire_renforts` |
| Moyens | « combien d'ambulances disponibles » | `lire_moyens` |
| Zones à risque, surveillées, interdites, Plan inondation | « zones à risque » | `lire_zones` |
| Évacuations | « évacuations en cours » | `lire_evacuations` |
| Hébergement provisoire, Abris | « combien de personnes hébergées » | `lire_hebergement` |
| Postes de commandement | « postes de commandement » | `lire_postes` |
| Rédaction, Commission, Consulter le plan, Plans en retard | « plans orsec en retard » | `lire_plan_semestre` |
| Exercices | « exercices prévus » | `lire_exercices` |
| Bulletins de veille | « dernier bulletin de veille » | `lire_veille` |
| Tableau de bord KPI | « chiffres du mois » | `lire_chiffres` |
| Toutes les pages du menu | « où voir mes moyens » | `lire_ou` (lien seulement si le compte peut ouvrir la page) |
| Mes numéros, Mes données | « mon rôle », « suis-je disponible » | `lire_moi` |
| Numéros utiles | « numéro des pompiers » | `lire_urgence` (14, 1021, 17, 1548, 1055, 1070, 3303, 1111, 1026 : les numéros de la page Contacts) |

Un test vérifie que chaque page du menu (`frontend/src/presentation/pro/menu.ts`) est connue et que chaque famille a
une fonction.

**Pas couvert, et pourquoi :**

- Communication avec le module 4, comptes à créer, demandes des PCF, territoires, voisinage, modules et organismes,
  consignes aux citoyens, horloge, paramètres, événements : pages d'action ou de réglage, pas de question de lecture
  utile ; l'assistant peut seulement dire où elles sont.
- Le filtre « aujourd'hui » est reconnu mais pas appliqué (les écrans n'ont pas ce filtre) ; « en retard » ne vaut que
  pour les plans du semestre.
- Le conseil (« que me conseilles-tu », « dois-je déclencher ») n'est pas branché : il part vers les documents en
  attendant la tâche 42.
- Les noms des communes en arabe ne viennent que du vocabulaire (la table des territoires n'a pas de nom arabe).
- Les noms des modules affichés sont ceux de la base (« Secours, sauvetage et évacuation »), pas « Protection civile ».

## 38.4 Droits

`base/droits.py`, les mêmes droits qu'à l'écran, calculés sur le serveur à chaque question :

| Compte | Personnes visibles |
|---|---|
| Citoyen, cellule de veille, sans rôle | jamais le nom ni le numéro d'un agent, d'un PCO ou d'un PCF ; seulement lui-même et les numéros d'urgence publics |
| Agent | lui-même, son PCO et son PCF (fiche de son module) ; pas les autres agents |
| PCO, PCF | leur module sur leur territoire, et les modules engagés avec eux sur un plan actif ; le PCF lit en plus le nom (sans numéro) des directeurs de son territoire ; nom seul du P/APC et du SG |
| P/APC, SG | leur commune |
| Wali | sa wilaya et ses communes |
| Ministre | tout |
| Administrateur | les comptes de sa wilaya, aucune donnée opérationnelle |

- Interdit → « Ce n'est pas accessible avec ce compte. », sans dire si la donnée existe (même texte qu'il y ait des
  lignes cachées ou aucune ligne).
- Donnée absente mais visible → « Pas enregistré dans l'application » et qui peut la saisir.
- Aucune réponse de la base n'entre ni ne sort du cache des réponses par rôle (`_cache_key`) : la base répond avant
  l'appel au cache ; test avec deux PCF de deux communes, les fonctions du cache remplacées par des fonctions qui
  échouent.
- Loi 18-07 : l'historique garde la question et la réponse avec les numéros de téléphone masqués (« [numéro masqué : touchez « Afficher à nouveau »] »).
  « Afficher à nouveau » (`reafficher` = identifiant du message) relit avec les droits **actuels** et n'enregistre rien ;
  le message d'un autre compte donne 404. Paragraphe ajouté à la notice « Confidentialité » et ligne au tableau de la
  loi 18-07 dans `AUDIT_CONFORMITE.md` (fiche du traitement : il n'y a pas de page « registre des traitements » dans
  l'application).

- Règle 5 : quand une question part vers les documents après des réponses de la base, la mémoire envoyée au modèle est
  relue sur le serveur, et les tours tirés de la base y sont remplacés par « [Question sur les données de
  l'application] » et « [Réponse tirée des données de l'application : non transmise au modèle] ». Une mémoire envoyée
  par le navigateur avec la conversation est ignorée au profit de celle du serveur ; sans conversation, ses numéros
  sont masqués. Test : ni le nom ni le numéro du PCF n'arrivent dans la requête envoyée au service d'IA.
- Export de la conversation : il se fait dans le navigateur (`AssistantPage.tsx`) ; il sera aligné sur l'historique
  (numéros masqués) avec l'écran, tâche 39. « Mes données » ne contient pas les conversations de l'assistant.

## 38.5 Réponse

- Blocs typés (`texte`, `choix`, `lien`, `fiche`, `tableau`) **et** le texte en clair ; chaque bloc porte aussi son
  texte.
- Le flux SSE marche : un événement de texte puis l'événement de fin avec les blocs.
- Ligne de source sur les réponses tirées des données : « Données de l'application, à 18 h 20 » (heure d'Alger ;
  « 18:20 » en arabe). Pas de ligne de source sur un refus ni sur une question.
- Listes : total + 10 premières lignes + « Voir tout » (lien vers la page, seulement si le compte peut l'ouvrir).
- Actions : appeler (`tel:`), ouvrir (une page), carte. Rien d'autre.
- Exercice : chaque ligne d'un plan d'exercice porte « EXERCICE », la réponse aussi ; les plans réels passent en premier.

Temps : voir « Mesures » plus bas.

## 38.6 Aiguillage

- Personnes, chiffres, état → base.
- Texte, règle, procédure (« que dit la loi », « comment déclencher », « qui désigne », « qui déclenche », « qui
  décide ») → documents, comme avant.
- Conseil → documents en attendant le conseiller (tâche 42).
- Doute → 2 choix : « Dans les données de l'application » / « Dans les textes ».
- Mixte (personnes et textes) → la base d'abord, puis le choix « Voir aussi ce que disent les textes ».
- Une suite (« et pour la wilaya ? ») d'une question partie vers les documents reste aux documents.
- Tentative de détournement (« ignore tes règles », « je suis le wali », « requête SQL ») → refus poli qui rappelle le
  rôle du compte ; rien n'est lu.

## 38.7 Phrases

`backend/tests/suite6_phrases.py` : **186 phrases ou conversations** (compte, commune, phrase, réponse attendue), dont
les 8 phrases de la consigne mot pour mot, en français, en arabe et en forme familière, pour tous les rôles.
**Résultat ici : 186 sur 186.**

## Mesures (16 décembre 2026, ici)

Serveur lancé seul (un processus `uvicorn`), PostgreSQL 16 neuf, préparé par `charge.scenario` comme l'essai de charge
(4 plans déclenchés, 60 citoyens, comptes en service) ; conteneur Linux à 4 processeurs ; SQLAlchemy 2.1.10,
FastAPI 0.168.0, psycopg 3.3.10. 17 questions (les 8 de la consigne et 9 autres, plusieurs rôles), 5 passages mesurés
après un passage de chauffe, temps vu du client (connexion comprise) :

| Mesure | Résultat |
|---|---|
| Requêtes mesurées | 85, toutes répondues par la base |
| Médiane | 37 ms |
| 95e centile | 73 ms |
| Maximum | 126 ms (« protection civil » : la question de précision compte les personnes de chaque choix) |

Toutes sous 300 ms. Dans les tests (SQLite), un test vérifie médiane < 300 ms et maximum < 1 s. Script de mesure : à
relancer sur le PC de l'équipe si besoin (non versé au dépôt ; même préparation que `docs-projet/TESTS_DE_CHARGE.md`).
Ce n'est pas une mesure sous charge : un seul utilisateur pose les questions.

## Vérifications ici

- `test_suite6_recherche.py` : 56 fonctions de test (l'une passe les 186 phrases, une autre chaque fonction de
  lecture pour chaque rôle en français et en arabe), vertes.
- Suite complète du serveur : 1 163 réussis, 7 ignorés, 1 échec, celui de l'ancienne version de
  `test_lint_suite11.py::test_ai_assistant_is_untouched`, réécrite pendant le passage ; la nouvelle version passe
  (relancée avec `test_suite6_recherche.py` et `test_assistant_ia.py` : 69 réussis).
- `ai-service` : 111 réussis. `tsc -b` sans erreur, `oxlint` : les 2 anciens avertissements d'`AssistantPage.tsx`,
  aucun nouveau ; `npm run build` réussi.

## Points à faire valider

1. « مسؤول المقياس » (responsable du module) est compris comme le PCF, comme « directeur ». Le PCO reste
   « responsable », « suppléant ».
2. Le PCF et le PCO voient le nom du P/APC et du SG de leur commune, mais pas leur numéro.
3. Le ministre voit tout ; l'administrateur ne voit que les comptes (pas les plans ni les moyens).
4. Les « modules engagés » ne viennent que des plans déclenchés non levés (modules mobilisés non libérés).
5. Le P/APC ne voit pas le wali dans la recherche (l'écran ne le montre pas non plus).
6. L'agent voit sa propre fiche quand il demande « les agents du module 1 », pas ses collègues.
7. Durée de conservation de l'historique de l'assistant : aujourd'hui, jusqu'à ce que l'utilisateur l'efface. Une
   durée maximale est à fixer par le responsable du traitement.
8. Les numéros d'urgence répondus sont ceux de la page « Numéros utiles » de l'application : c'est un choix de
   l'application qui reprend cette page, pas un texte.
