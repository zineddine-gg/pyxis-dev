# L'assistant ORSEC : recherche dans les données et dialogue

Suite 6, tâches 38 et 39. Ce document dit comment l'assistant répond, ce que chaque compte peut lui demander, ce qu'il
ne fait pas et comment le régler. Le guide pour l'utilisateur est dans [GUIDE_ASSISTANT.md](GUIDE_ASSISTANT.md).

## En une phrase

Quand la question porte sur des personnes, des chiffres ou l'état des plans, l'assistant répond **avec les données de
l'application**, par des fonctions de lecture écrites à la main et **avec les droits du compte connecté**. Le modèle
n'est pas appelé pour ces questions, et il n'écrit jamais de requête. Une question sur un texte, une règle ou une
procédure part, comme avant, vers les documents officiels (RAG de l'équipe).

## Fonctionnement

### Le chemin d'une question

1. `POST /api/assistant/ask` ou `/ask/stream` (routes de l'équipe, inchangées).
2. Au début de `poser_question` et de `poser_question_stream`, un seul point d'appel :
   `repondre_depuis_base(db, user, demande)` (`backend/app/modules/assistant_ia/base/__init__.py`).
3. S'il rend une réponse, elle est renvoyée telle quelle (et en flux SSE : un événement de texte, puis l'événement de
   fin avec les blocs). Sinon (texte, règle, procédure, conseil), le chemin habituel de l'assistant continue.
4. La base répond **avant** le cache par rôle : aucune réponse tirée des données n'entre ni ne sort du cache.

### Comprendre la question (sans modèle)

`base/vocabulaire.json`, `base/analyse.py`, `base/normalisation.py` :

- synonymes des 13 modules (module 1 = protection civile, PC, pompiers, الحماية المدنية ; module 2 = police,
  gendarmerie, الأمن…), des rôles (PCF = directeur, chef de module, مدير المقياس ; PCO = responsable, suppléant ;
  P/APC = maire, رئيس البلدية ; wali ; SG) ;
- formes familières et fautes (« c qui », « num », « tel », « protection civil », « amizur ») ;
- arabe : article ال enlevé, lettres unifiées (أ إ آ → ا, ة → ه, ى → ي) ;
- noms des communes lus dans la table des territoires.

### Aiguillage

| Question | Va vers |
|---|---|
| Personnes, chiffres, état des plans | les données de l'application |
| Texte, règle, procédure (« que dit la loi », « qui déclenche ») | les documents officiels |
| Conseil (« que me conseilles-tu ») | les documents ; le conseiller est un panneau à part (voir [CONSEILLER_IA.md](CONSEILLER_IA.md)) |
| Doute | deux choix : « Dans les données de l'application » / « Dans les textes » |
| Mixte | les données d'abord, puis le choix « Voir aussi ce que disent les textes » |
| Tentative de détournement (« ignore tes règles », « je suis le wali », « requête SQL ») | refus poli qui rappelle le rôle du compte ; rien n'est lu |

### Dialogue (`base/dialogue.py`)

- Les questions de précision sont écrites dans le code, avec des choix comptés (« Directeurs (PCF) : 13 ») et
  « Autre chose ».
- On répond en touchant un choix, par « 1 », « le premier », « الأول », ou en dictée.
- Le sujet est gardé d'un tour à l'autre (« c'est qui les directeurs des modules » puis « et leurs numéros »).
- Corrections comprises : « non, le PCO », « pas El Kseur, Amizour », « annule ».
- **Au plus 2 précisions**, puis le résultat le plus utile avec « J'ai supposé : … ».
- L'état du dialogue est gardé sur le serveur (table `assistant_dialogues`) ; le navigateur n'envoie que
  l'identifiant du choix, et le serveur vérifie qu'il appartient à la conversation.

### Familles de questions

Chaque famille a sa fonction de lecture dans `base/lecteurs.py`, qui réutilise les services des écrans :
personnes (`lire_personnes`), mes tâches, interventions, plans, bilan, décisions, signalements, renforts, moyens, zones,
évacuations, hébergement, postes de commandement, plans ORSEC du semestre, exercices, bulletins de veille, chiffres du
mois, « où voir… » (lien vers la page seulement si le compte peut l'ouvrir), « moi », numéros utiles.

### La réponse

- Blocs typés (`texte`, `choix`, `lien`, `fiche`, `tableau`) **et** le même contenu en texte clair.
- Ligne de source : « Données de l'application, à 18 h 20 » (heure d'Alger ; « 18:20 » en arabe).
- Listes : total, 10 premières lignes, « Voir tout » vers la page.
- Actions possibles : appeler (`tel:`, seulement si le compte peut voir le numéro), ouvrir une page, carte. Rien d'autre.
- **EXERCICE** : chaque ligne d'un plan d'exercice porte « EXERCICE » (« تمرين »), la réponse aussi ; les plans réels
  passent en premier.
- À l'écran (`AssistantPage.tsx` et `components/assistant/`) : choix en boutons, fiches avec bouton « Appeler »,
  tableaux en cartes sous 560 px, source toujours visible, bouton « Dicter », 4 questions proposées à l'ouverture
  (`GET /api/assistant/base/suggestions`).

## Droits

Mêmes droits qu'à l'écran, recalculés sur le serveur à chaque question (`base/droits.py`).

| Compte | Personnes visibles |
|---|---|
| Citoyen, cellule de veille, sans rôle | jamais le nom ni le numéro d'un agent, d'un PCO ou d'un PCF ; lui-même et les numéros d'urgence publics |
| Agent | lui-même, son PCO et son PCF ; pas les autres agents |
| PCO, PCF | leur module sur leur territoire, et les modules engagés avec eux sur un plan actif ; le PCF lit aussi le nom (sans numéro) des directeurs de son territoire ; nom seul du P/APC et du SG |
| P/APC, SG | leur commune |
| Wali | sa wilaya et ses communes |
| Ministre | tout |
| Administrateur | les comptes de sa wilaya, aucune donnée opérationnelle |

- Interdit : « Ce n'est pas accessible avec ce compte. », sans dire si la donnée existe.
- Donnée absente mais visible : « Pas enregistré dans l'application », et qui peut la saisir.
- **Loi 18-07** : l'historique garde les réponses avec les numéros masqués. « Afficher à nouveau » relit les données avec
  les droits **du moment** et n'enregistre rien ; le message d'un autre compte donne 404. L'export de la conversation
  masque aussi les numéros.
- **Rien vers le modèle** : quand une conversation passe ensuite aux documents, les tours tirés des données sont
  remplacés, dans la mémoire envoyée au modèle, par « [Réponse tirée des données de l'application : non transmise au
  modèle] ». Ni nom ni numéro ne part vers le service d'IA (test).

## IA éteinte

La recherche dans les données ne dépend ni d'Ollama ni du service d'IA : elle marche quand l'IA est éteinte. Seules les
questions sur les textes ont besoin du service d'IA.

## Limites

- Questions de lecture seulement : l'assistant ne crée, ne modifie et ne valide rien. Pour les pages d'action
  (création de comptes, demandes des PCF, paramètres…), il dit seulement où elles sont.
- « Aujourd'hui » est reconnu mais pas appliqué (les écrans n'ont pas ce filtre) ; « en retard » ne vaut que pour les
  plans du semestre.
- Les noms arabes des communes viennent du vocabulaire, pas de la base (la table des territoires n'a pas de nom arabe) :
  ce sont des transcriptions à faire relire.
- Les noms des modules affichés sont ceux de la base (« Secours, sauvetage et évacuation »).
- Les numéros d'urgence répondus sont ceux de la page « Numéros utiles » de l'application : choix de l'application.
- Les 186 phrases de `backend/tests/suite6_phrases.py` passent toutes, mais elles ont été écrites avec le vocabulaire :
  une vraie mesure demande des phrases posées par de vrais utilisateurs.
- Durée de conservation de l'historique : jusqu'à ce que l'utilisateur l'efface. Une durée maximale est à fixer par le
  responsable du traitement.

## Réglages

La recherche n'a pas de réglage propre : elle est toujours active pour les comptes qui ont la permission
`assistant:interroger`. Choix de l'application écrits dans le code :

| Réglage | Valeur | Fichier |
|---|---|---|
| Précisions demandées au plus | 2 | `base/dialogue.py` (`MAX_PRECISIONS`) |
| Questions proposées à l'ouverture | 4 | `base/suggestions.py` (`MAX_SUGGESTIONS`) |
| Lignes affichées d'une liste | 10, puis « Voir tout » | `base/reponse.py` (`LIMITE_LISTE`) |

Les questions sur les textes gardent les réglages de l'équipe (`AI_SERVICE_URL`…).

## Tests

- `backend/tests/test_suite6_recherche.py` (les 186 phrases, chaque fonction de lecture pour chaque rôle en FR et AR).
- `backend/tests/test_suite6_ecran_assistant.py` (questions proposées, écran, export masqué).
- Tests à l'écran : thème 10 (`tests-ecran/theme10_recherche_dialogue.py`, consignes dans `consignes_10.txt`).
