# Suite 6, tâche 39 : l'écran de l'assistant

Branche : `suite6-39-ecran`, partie de `suite6-37-socle` (qui contient la tâche 38 et son correctif).

## En une phrase

L'écran de l'assistant affiche maintenant les réponses tirées des données (tâche 38) comme elles sont : choix à
toucher, fiches de personnes avec un bouton d'appel, tableaux lisibles sur téléphone, lien vers la page. Chaque réponse
dit d'où elle vient. À l'ouverture, quelques questions sont proposées selon le rôle et la situation.

## Ce qui change dans le code existant (à reporter à la main)

| Fichier | Retouche |
|---|---|
| `frontend/.../citizen/AssistantPage.tsx` | 45 lignes ajoutées, 5 changées, affichage seulement : 4 champs dans `Message` (origine, blocs, message enregistré, choix pris) ; l'appel passe par `askAssistantStreamComplet` (même route, même flux, avec `choix` et `langue`) ; une réponse de l'assistant est affichée par `<ContenuReponse>` ; `<SuggestionsAssistant>` dans l'accueil ; `<DicteeAssistant>` à côté de la zone de saisie ; l'export masque les numéros ; une fonction `choisir` (un choix devient la question suivante) |
| `backend/app/main.py` | 1 import et 1 ligne : la route `GET /api/assistant/base/suggestions` |
| `backend/tests/test_lint_suite11.py` | `AssistantPage.tsx` peut changer, mais au plus 8 lignes retirées et 60 ajoutées, et seuls les composants `components/assistant/` et `data/assistantBaseApi.ts` peuvent y être importés |

`frontend/src/data/assistantApi.ts` (le client de l'équipe) n'est pas touché. Tout le reste est nouveau :

- `frontend/src/data/assistantBaseApi.ts` : types des blocs, flux complet (l'événement de fin porte les blocs),
  « Afficher à nouveau », questions proposées, masquage des numéros (même motif que le serveur) ;
- `frontend/src/presentation/components/assistant/` : `ContenuReponse`, `ReponseBase` (+ `.css`), `SourceReponse`,
  `SuggestionsAssistant`, `DicteeAssistant` ;
- `backend/app/modules/assistant_ia/base/suggestions.py` et `router.py` ;
- textes `s6.*` en français et en arabe dans `frontend/src/application/i18n/suite6.ts`.

## Ce qui est fait, point par point

- **Choix sous la réponse** : des boutons, pris au clavier (Tab, Entrée) et lus par le lecteur d'écran
  (`aria-pressed` sur le choix pris). Ils ne restent ouverts que sous la dernière réponse ; une fois la suite choisie,
  ils sont désactivés et une phrase le dit. Le choix part au serveur avec son identifiant (`choix`), le serveur vérifie
  qu'il appartient bien à la conversation (tâche 38).
- **Fiches de personnes** : nom, fonction, disponibilité, et un bouton « Appeler » en `tel:` quand le compte a le droit
  de voir le numéro (c'est le serveur qui décide). Lien vers la page de la fiche.
- **Tableaux** : légende, total, « voir tout » vers la page ; sous 560 px de large, chaque ligne devient une carte
  (le nom de la colonne devant chaque valeur), sans défilement horizontal.
- **À l'ouverture** : au plus 4 questions, selon le rôle (citoyen, agent, PCO, PCF, APC, SG, wali, admin) ; quand un
  plan est en cours sur son territoire, le PCO et le PCF voient d'abord « plans en cours » et « bilan des victimes ».
  Mention « EXERCICE » quand seul un exercice est en cours. Chaque question proposée est testée dans les deux langues
  et pour chaque rôle : elle mène toujours à une réponse des données, jamais à un refus.
- **Réponse de base affichée d'un coup** : le serveur envoie le texte en un seul morceau puis les blocs ; aucun effet
  de frappe.
- **Dictée** : bouton « Dicter » (français ou arabe, détection automatique par le service de transcription existant) ;
  le texte dicté va dans la zone de saisie, à relire avant d'envoyer. Sans réseau, le bouton laisse la place à un message
  clair (« Pas de réseau : … »).
- **Source toujours visible** : « Données de l'application » (avec le nom de la donnée lue), « Réponse tirée des
  documents officiels » ou « Conseil de l'IA, à vérifier », plus le badge EXERCICE.
- **Historique** : une réponse des données est gardée sans numéro (loi 18-07) ; dans une ancienne conversation, le
  bouton « Afficher à nouveau » relit les données avec les droits du moment (rien n'est enregistré).
- **Export** (38.4) : les numéros de téléphone sont remplacés par « [numéro masqué] » / « [رقم مخفي] ».

## Vérifications

- `tests/test_suite6_ecran_assistant.py` : 22 tests (questions proposées × rôles × langues, route et droits, plan en
  cours, exercice, textes FR/AR identiques, règles des composants, export masqué, même masquage que le serveur).
- `tests/test_lint_suite11.py` : passe avec la nouvelle règle.
- Frontend : `npx tsc -b --noEmit` sans erreur ; `npm run lint` : les 2 avertissements déjà présents dans
  `AssistantPage.tsx` (lignes 201 et 221), rien de nouveau ; `npm run build` réussi.
- Pas de navigateur dans cet environnement : l'écran n'a pas été vu en vrai. Le thème 10 des tests à l'écran
  (tâche 48) le couvrira.

## À faire sur le PC

1. `cd frontend && npm run dev`, ouvrir l'assistant avec `pcf.elkseur@cadm.dz`, cliquer une question proposée.
2. Demander « numéro du responsable du module 1 » : la fiche doit montrer « Appeler » ; sur téléphone, le bouton ouvre
   l'appel.
3. Passer en arabe : les blocs, les choix et la source doivent être de droite à gauche.

## Points à faire valider

1. Le texte dicté est mis dans la zone de saisie, pas envoyé directement : j'ai préféré qu'on le relise, la dictée se
   trompe sur les noms propres.
2. Pas de bouton « Appeler » dans l'export ni dans l'historique : les numéros n'y sont pas gardés.
3. 4 questions proposées au plus ; la liste par rôle est un choix de l'application, à revoir avec l'équipe.
