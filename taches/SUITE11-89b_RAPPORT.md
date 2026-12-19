# Suite 11, tâche 89b : espace pro en arabe (P2.5)

Branche `suite11-89b-pro-arabe`, partie de `suite11-89a-chargement-leger`. `main` n'est pas touché.

## Ce qui est fait
- **Plus aucun `window.confirm` dans l'espace pro** (24 questions, dans 18 fichiers). Elles passent par une fenêtre
  partagée et traduite (`pro/confirmer.tsx`, `pro/useConfirmer.ts`) : texte et boutons « Annuler » / « Confirmer » en
  français ou en arabe, de droite à gauche en arabe, bouton rouge pour retirer, désactiver, effacer ou déclarer « hors
  de contrôle ». Le focus va sur « Annuler » (Entrée par erreur ne confirme rien) ; Échap ou un appui à côté =
  « Annuler ». Cibles de 44 px.
- **Déconnexion avec des actions hors ligne non envoyées** : la question était écrite en français seulement ; elle
  est maintenant traduite (FR et AR) et passe par la même fenêtre.
- **Noms des 13 modules** : en arabe, le nom arabe officiel du référentiel (celui de `seed.py`) est affiché là où le
  serveur n'envoie que le nom français (accueil, en-tête, comptes, comptes rendus, rapports, suivi du plan, demandes
  de comptes, coordination, alertes du module, rédaction). Ce n'est pas une traduction : c'est le nom arabe déjà
  enregistré (`i18n/modulesOrsec.ts`). Un module renommé par l'administrateur garde son nom tel quel.
- **Groupe de rôle** de l'en-tête et **types de catastrophe** des alertes de l'autorité : traduits.
- Petite courbe de niveau : sa description pour le lecteur d'écran était en français seulement.
- Vérifié par un script : les 6 803 clés françaises ont leur version arabe (vérifié avant les ajouts de cette tâche) ; chaque clé utilisée par un écran
  existe ; chaque entrée du menu pro a sa traduction ; les numéros utiles et les badges de rôle étaient déjà traduits.
- Non traduits, comme demandé : textes officiels, noms de communes, noms saisis par les utilisateurs (zones, moyens).

## Tests
- `test_traductions_suite5`, `test_lint_suite11`, `test_pages_legales`, `test_suite2_arabe` : **34 réussis**.
- 12 fichiers qui lisent les écrans touchés (127 tests) : **124 réussis, 3 en échec**, les mêmes 3 qu'au départ de la
  suite (vérifié sur `a557a51`) : `test_suite7_proposition_moyens` (2 tests, la coupure simulée de l'IA coupe aussi
  le client de test dans cet environnement) et `test_suite6_avis::test_journal_et_statistiques_anonymes_exercice_a_part`.
- `tsc -b --noEmit` sans erreur ; `oxlint` : seulement les 2 avertissements déjà présents d'`AssistantPage`.

## Fichiers d'IA modifiés
- Aucun.

## Points à valider
- Pas vu dans un navigateur en arabe (le navigateur de test ne peut pas ouvrir un serveur local) : à regarder.
- « Échanges d'information » : le type de catastrophe d'un plan reste en français (le serveur n'envoie pas son code).
- Les libellés de plans (« Plan communal — … ») envoyés tout faits par le serveur restent en français à quelques
  endroits (évacuations, points au niveau supérieur).
