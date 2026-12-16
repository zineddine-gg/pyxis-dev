# Suite 6, tâche 46 : défauts connus

Branche `suite6-46-corrections`, partie de `suite6-45-evaluation`.

## 1. Impression du plan ORSEC

**Page blanche après chaque feuille.** `.canv-document` est une grille avec un espace (`gap`) entre les feuilles.
Chaque feuille fait exactement 297 mm : l'espace ajouté la faisait déborder d'une ligne sur la page suivante, d'où une
page blanche après chaque feuille (379 pages au lieu de 190 pour la commune, 387 au lieu de 194 pour la wilaya).
Corrigé comme indiqué : pendant la préparation de l'impression et à l'impression, `display: block; gap: 0; padding: 0`
(`consultation.css`).

**Contenu coupé sur les feuilles trop pleines.** Avant, l'écran ne vérifiait que les feuilles numérotées
(`.canv-sheet[data-page]`) : les 5 feuilles du sommaire n'étaient jamais vérifiées, et une feuille qui débordait
était seulement signalée. Maintenant (`ajustementImpression.ts`, appelé par `ConsultationPlanPage.tsx`) :
- toutes les feuilles sont vérifiées, sommaire compris ;
- une feuille trop pleine est réduite, elle seule, par pas de 4 %, jusqu'à ce que son contenu tienne dans la feuille
  A4 (propriété CSS `zoom` sur l'intérieur de la feuille, variable `--canv-echelle`) ;
- le nombre de pages ne change pas : le sommaire et les renvois « انظر الصفحة » restent justes ;
- seule une feuille qui ne tiendrait pas même à 60 % est encore signalée avant d'imprimer (avec son numéro, ou son
  rang entre parenthèses pour une feuille sans numéro) ;
- les réductions sont retirées après l'impression ou sur « Annuler ».

Les seuils 4 % et 60 % sont des **choix de l'application** (60 % : en dessous, le texte devient trop petit pour être
lu sur papier).

**Sens droite-gauche.** `direction: inherit` sur `.canv-document` annulait l'attribut `dir="rtl"` quand l'interface
est en français. Remplacé par `direction: rtl`, aussi dans la règle d'impression.

**Vérification « en produisant le PDF pour de vrai ».** Pas possible ici : l'environnement de développement n'a aucun
navigateur, et leur téléchargement y est bloqué volontairement. Je ne l'ai pas contourné. À la place :
- les règles CSS et l'ajustement sont testés (l'ajustement est exécuté avec Node sur des feuilles simulées) ;
- un script pour le PC compte les pages du vrai PDF et trouve les pages blanches :
  `tests-ecran/compter_pages_pdf.py` (bibliothèque standard seulement). Il est lui-même testé sur des PDF produits
  avec fpdf2 (4 pages dont une blanche : il trouve la 3e).

À faire sur le PC (Chrome ou Edge) :
1. Ouvrir le plan ORSEC de la commune, cliquer « Imprimer », choisir « Enregistrer au format PDF », sans en-têtes ni
   pieds de page.
2. `py tests-ecran\compter_pages_pdf.py plan_commune.pdf --attendu 190`
3. Même chose pour la wilaya avec `--attendu 194`.
4. Regarder à l'œil les feuilles qui étaient coupées : les 5 du sommaire et, pour la commune, les pages 9, 19, 20, 21,
   25, 26, 28 et 182 ; pour la wilaya, 4, 9, 15, 19, 20, 21, 25, 26, 28, 175 et 186. Leur texte doit être entier,
   un peu plus petit.

Le script ne voit pas une coupure au bas d'une feuille : c'est l'étape 4. `zoom` est pris en charge par Chrome, Edge
et Firefox (depuis la version 126).

## 2. Mots français dans l'écran arabe

| Ce qu'on voyait | Cause | Correction |
|---|---|---|
| Badge « DIRECTEUR DE MODULE (PCF) » | libellé du rôle envoyé par le serveur, affiché tel quel | traduit par `tc()` ; les libellés de rôle du serveur sont reliés aux traductions de l'écran (`ROLES_AR` dans `contenu.ts`) |
| « MODULE 1 · EL KSEUR » | « Module » écrit en dur, nom de commune non traduit | clé `s3.module` (« الوحدة 1 ») et `tc()` sur la commune |
| « Élevé » dans le document du plan | le libellé français du niveau passé à `traduireContenu`, qui ne le connaissait pas | traduit par son code (`zr.niveau.eleve` : « مرتفع ») |
| « (en rédaction) », « (soumis à l'approbation) »… dans un message arabe | l'état du plan inséré en français dans un message composé | les états du plan ont leur version arabe ; une valeur insérée est traduite par le serveur |

Trouvés en cherchant les autres :
- même libellé de rôle brut dans le menu du citoyen, l'accueil de l'administrateur, le surtitre des pages, la ligne
  « fonction » d'un compte, les délégations (« (module 3) » écrit en dur aussi), le choix des comptes d'une fiche et
  le badge des phases du plan inondation ;
- « visiteur » écrit en dur dans la page « Accès refusé » ;
- nom de la wilaya non traduit dans l'accueil de l'administrateur ;
- serveur : les niveaux de risque et de veille, les rôles et leurs familles n'avaient pas de version arabe quand ils
  sont insérés dans un message.

Noms des communes : les communes de la démonstration et leurs voisines (El Kseur « القصر », Oued Ghir, Amizour,
Aokas, Tichy, Souk El Tenine, Darguina, Sidi Aïch, Akbou, Tazmalt, Seddouk, Barbacha, Adekar, Timezrit, Toudja, Tala
Hamza) ont leur nom arabe dans `content.ts`. Les 52 communes ne sont pas toutes couvertes (voir points à valider).

**Test qui empêche le retour** (`test_suite6_corrections.py`) :
- aucun `{…role_libelle}`, `{…niveau_libelle}` ou `{…etat_libelle}` affiché sans `tc()` dans les écrans ;
- aucun « Module ${…} » ni « (module ${…}) » écrit en dur ;
- chaque état du plan, niveau de risque ou de veille, rôle et famille de rôle a une version arabe sans mot français ;
- un message composé avec l'état du plan sort entièrement en arabe (hors sigles ORSEC, PCO, PCF, APC).

Le test a d'ailleurs trouvé deux cas de plus pendant le travail (choix des comptes d'une fiche, plan inondation).

## 3. `test_lint_suite11` sous Windows

`node_modules/.bin/oxlint` est un script « #!/usr/bin/env node » : Windows ne sait pas l'exécuter directement
(erreur 193). Le test lance maintenant `node node_modules/oxlint/bin/oxlint`, le vrai point d'entrée, de la même façon
sur tous les systèmes, et lit la sortie en UTF-8.

## Tests

- `backend/tests/test_suite6_corrections.py` : 14 tests (impression, ajustement exécuté avec Node, compteur de pages
  du PDF, mots français, lint).
- `test_suite3_canevas.py` mis à jour (l'ancienne vérification des seules feuilles numérotées est remplacée).
- Ensemble corrections + canevas + lint + arabe + traductions : 66 passés, 1 ignoré.
- Frontend : `tsc` propre, lint avec seulement les 2 anciens avertissements d'`AssistantPage.tsx`.

## Points à faire valider

1. Réduction à 60 % au plus d'une feuille trop pleine (au lieu de la couper ou d'ajouter des pages, ce qui
   changerait les numéros du sommaire).
2. Les noms arabes des communes ajoutés sont des transcriptions courantes, pas une liste officielle : à relire.
   Les autres communes restent en caractères latins dans l'écran arabe.
3. Restent en français, volontairement : le contenu du plan inondation de la DPC (le document source est en
   français), les rapports PDF (en français par choix antérieur), les motifs prédéfinis que l'écran traduit déjà par
   leur code.
