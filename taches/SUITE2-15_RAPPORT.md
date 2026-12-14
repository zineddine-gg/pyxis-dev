# Suite 2, tâche 15 : tout le reste en arabe

Branche : `suite2-15-arabe` (partie de `integration-suite`). But : les écrans et les textes du serveur qui n'existaient
qu'en français ont maintenant leur version arabe. Tests : `backend/tests/test_suite2_arabe.py` (nouveau, 12 tests).

## Principe retenu pour le serveur

Les anciens messages restent valables : le serveur garde le texte **français** dans les champs existants (`detail`,
`message`, `levee_raison`, `details`) et ajoute **à côté** sa version arabe. Rien n'est ajouté en base : la version
arabe est calculée à la lecture. Une notification enregistrée avant cette tâche est donc traduite elle aussi.

| Texte | Champ français (inchangé) | Champ arabe (nouveau) | Comment |
|---|---|---|---|
| Messages d'erreur (400, 401, 403, 404, 409, 422) | `detail` | `detail_ar` | `core/exceptions.py` : `corps_erreur`. `DomainError(message, message_ar=None)` ; sans `message_ar`, traduction par le dictionnaire. Aussi pour les `HTTPException` et les erreurs de validation (nom du champ + message). |
| Notifications (dont motifs de rejet) | `message` | `message_ar` | `notifications/router.py` : champ calculé à la lecture. |
| Raison de la levée impossible | `levee_raison` | `levee_raison_ar` | `rapports/service.py` : `controle_levee_bilingue` construit les deux textes en même temps (liste des modules avec leur nom arabe). Le refus 409 de la levée porte la même raison dans `detail_ar`. |
| Détails des contrôles CC | `details` | `details_ar` | `redaction/controles.py` : `detail_ar` traduit les formes fixes des détails ; noms et numéros gardés tels quels. Le refus « Fiche incomplète » a aussi sa liste en arabe. |

- Dictionnaire : `backend/app/core/messages_ar.py` (968 messages). Traduction : `backend/app/core/traduction.py`
  (`traduire_ar`) : texte exact, sinon gabarit avec valeurs insérées (les valeurs sont gardées ou traduites si elles
  sont elles-mêmes connues). Le préfixe « [EXERCICE] » devient « [تمرين] ».
- Un texte inconnu n'est **pas** traduit (champ arabe vide, l'écran garde le français) : pas de traduction inventée.
- Liste des messages : `backend/tests/extraction_messages.py` lit le code du serveur (exceptions, notifications,
  `HTTPException`) ; le test vérifie que chaque message qui contient des lettres a sa version arabe avec les mêmes
  valeurs à insérer.

## Écrans

| Écran | Ce qui change |
|---|---|
| Menu pro (`presentation/pro/menu.ts`) | Les 62 libellés et descriptions qui manquaient sont dans `i18n/suite2Menu.ts` (`S2_MENU_AR`), lu par `tc`. L'accueil passe les groupes, libellés et descriptions des cartes par `tc`. Les 140 textes du menu ont leur arabe. |
| Alertes du module (`AlertesModulePage`) | Tout en clés `s2a.al.*`, dont le texte « À quoi sert cet écran ? ». Les libellés de l'encart de proposition de l'IA sont traduits (texte d'écran seulement, la logique de l'IA n'est pas touchée). |
| Administration (`AdminPages` : territoires, communes, voisinage, modules, organismes, types, consignes, paramètres, historique) | Tout en clés `s2a.ad.*`. Les noms de territoires, de communes, de modules et le texte des consignes ne sont pas traduits. |
| Comptes (`AccountsPage`, liste, création, modification) | Tout en clés `s2a.cp.*`. Groupes et rôles en clés `s2a.groupe.*` et `s2a.role.*` (le code du rôle reste la clé ; un rôle retiré par l'OC-04 garde le libellé du serveur). Niveaux de territoire traduits. |
| Comptes de démonstration (`DemoAccounts`) | Tout en clés `s2a.demo.*` ; les noms de communes et de wilaya restent tels quels. |
| Contacts (`ContactsPage`) | Déjà bilingue avant la tâche (textes passés par `tc`, vérifiés un à un) ; les numéros d'urgence ne sont pas traduits. Le test le vérifie. |
| « À quoi sert cet écran ? » | Inventaire de tous les écrans : seul celui des alertes du module était en français ; il est traduit. |
| Erreurs affichées | `data/http.ts` : l'erreur prend `detail_ar` quand l'écran est en arabe (`ecranEnArabe`) ; les erreurs du client (serveur injoignable…) sont aussi bilingues. Notifications (cloche, alerte urgente, page d'attente du compte), raison de levée (console du plan, suggestions) et détails des contrôles (rédaction du plan) prennent le texte arabe quand il existe. |

- Dictionnaire des écrans : `i18n/suite2Arabe.ts` (`S2A_FR` / `S2A_AR`, 298 clés), branché dans `i18n/index.ts`.
- Pas traduits, comme demandé : textes officiels (missions des renforts, consignes, canevas du plan ORSEC), noms de
  communes et de wilaya, numéros d'urgence. Terminologie gardée : relèvement = التعافي, urgence = الاستعجال,
  module = الوحدة, suppléant = المستخلف, fiche = البطاقة, PCO et PCF en lettres latines.

## Fichiers touchés

- Backend : `core/exceptions.py`, `core/messages_ar.py` (nouveau), `core/traduction.py` (nouveau),
  `notifications/router.py`, `plans/schemas.py`, `plans/service.py`, `rapports/service.py`, `redaction/controles.py`,
  `redaction/service.py` ; tests `extraction_messages.py` et `test_suite2_arabe.py` (nouveaux).
- Frontend : `data/http.ts`, `application/useAsync.ts`, `application/i18n/{index,contenu,suite2Menu,suite2Arabe}.ts`,
  `domain/{orsec,recommandations,redaction}.ts`, `components/{NotificationBell,UrgentAlert}.tsx`,
  `pages/auth/{CompteEnAttentePage,DemoAccounts}.tsx`, `pro/pages/{AccountsPage,AdminPages,AlertesModulePage,HomePage,PlanConsolePage,RedactionPage}.tsx`.
- Aucune table, aucune colonne, aucun événement de notification ajouté. L'IA (`assistant_ia`, `rag`, `AssistantPage`)
  n'est pas touchée.

## Tests

- `backend/tests/test_suite2_arabe.py` : 12 tests (dictionnaire complet, traduction exacte, gabarit et exercice,
  erreurs 404/403/422, ancienne notification, raison de levée dans la console et dans le refus 409, détails CC,
  fiche incomplète, dictionnaires des écrans, menu, écrans sans texte français en dur, affichage des erreurs).
- Suite complète (4 processus, locale) : 729 réussis, 4 sautés (les mêmes qu'avant : modèles de dictée et de
  traduction absents).
- Frontend : `tsc -b` sans erreur, lint 2 avertissements (ceux d'AssistantPage, inchangés), `npm run build` réussi,
  parité fr/ar sans nouvel écart, aucune clé utilisée absente.

## Points à faire valider

1. **Relecture de l'arabe** : les 968 messages du serveur et les 298 clés d'écran sont traduits par moi, avec la
   terminologie déjà en place. Une relecture par un arabophone de l'équipe est souhaitable, surtout pour les messages
   longs (levée, contrôles).
2. **Motif du bannissement (Historique)** : le motif est un texte libre seul (dictable), contraire à la règle « jamais
   de texte libre seul ». Je ne l'ai pas changé (hors du périmètre de la tâche) ; à décider : motifs prédéfinis +
   précision.
3. **Messages de validation techniques** : les messages anglais de la bibliothèque de validation (ex. « Field
   required ») reçoivent un arabe générique « بيانات غير صالحة. » précédé du nom du champ.
4. **Textes renvoyés dans le corps d'une réponse réussie** (ex. résultats d'un import CSV, messages des semestres) :
   hors du périmètre demandé (notifications, erreurs, motifs, levée) ; ils restent en français.
5. **Noms propres dans l'arabe** : les noms des personnes, des territoires et le contenu saisi par les utilisateurs
   restent tels quels dans les messages arabes (pas de translittération).
