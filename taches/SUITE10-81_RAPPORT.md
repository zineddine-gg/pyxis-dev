# Suite 10, tâche 81 : loi n° 25-11 à la place de la loi de 2018 (données personnelles)

Branche `suite10-81-loi-25-11`, partie de `suite10-80-integration`. Demande du 19/12 : ne plus citer la loi 18-07
dans l'application, citer la loi n° 25-11 du 24 juillet 2025 (Journal officiel n° 48).

## Ce que dit la loi 25-11
Elle **modifie et complète** la loi de 2018 sur la protection des données personnelles ; elle ne la remplace pas. Ses
propres articles (1 à 8) changent les articles 3 et 6, ajoutent les articles 27 bis, 41 bis à 41 bis 3 et 45 bis à
45 bis 14, et abrogent les articles 10 et 11. Les autres articles (7, 8, 9, 32, 34, 35, 38…) restent ceux du texte de
2018. D'où les règles suivies :
- **Écrans, messages, notifications (fr et ar)** : « loi 25-11 » sans numéro d'article (un « art. 35 de la loi 25-11 »
  serait faux). Les pages légales gardent leurs articles, avec la phrase « les numéros d'articles renvoient au texte
  modifié et complété par cette loi ». Date : « loi n° 25-11 du 24 juillet 2025 ».
- **Documentation et audit** : « loi 25-11 (texte consolidé), art. N ».
- **Article 11 abrogé** : la page « Confidentialité » ne le cite plus ; la règle (aucune décision sur la seule base d'un
  traitement automatique) reste écrite comme choix de l'application.

## Ce qui est fait
- 101 fichiers : commentaires, textes des écrans (fr et ar), messages du serveur et leur arabe, documentation
  (`AUDIT_CONFORMITE.md`, `ASSISTANT.md`, `ANALYSE_PHOTO.md`, `AUDIT_SECURITE.md`, `INSTALLATION*.md`, `LOTS_L1_L6.md`).
- **Assistant (textes officiels)** : `Loi_18-07.txt` remplacé par `Loi_25-11.txt`, texte consolidé : articles 10 et 11
  retirés, articles 3 et 6 modifiés, 27 bis, 41 bis à 41 bis 3 et 45 bis à 45 bis 14 ajoutés depuis le Journal
  officiel (94 articles). La recherche comprend « 41 bis ».
- **Conseiller** : le titre affiché devient « Loi n° 25-11 (données personnelles, texte consolidé) » ; les articles 10
  et 11 ne peuvent plus être cités. L'identifiant interne `loi_18-07` reste (contrat avec le service d'IA de l'équipe).
- **Audit de conformité** : partie « 3 bis » sur ce que la loi 25-11 ajoute (délégué, registre, carnet, violation) et
  point 13 à valider ; le texte de la loi est dans `references/textes/loi_25-11.txt` (PDF :
  `references/loi_25-11_JO48_2025.pdf`).
- **Page « Cookies »** : la clé `cadm-brouillon-signalement` (brouillon du signalement, tâche 74) est décrite (fr et ar).
  Le test des pages légales l'exigeait. Les dictionnaires `LEG_*` restent les derniers de `i18n/index.ts`.

## Ce qui garde « 18-07 », volontairement
- `references/textes/loi_18-07.*` : texte officiel de 2018, base des articles non modifiés (bibliothèque, pas l'appli).
- Identifiants internes `loi_18-07` du conseiller (`conseil_ia/articles.json`, `ai-service/eval/conseil/catalogue.json`).
- Rapports des tâches passées (`taches/`), qui racontent ce qui a été fait à l'époque.

## Fichiers d'IA modifiés (à signaler à Sami)
`assistant_ia/textes_officiels.py` et `textes_officiels/Loi_25-11.txt`, `conseil_ia/articles.py` (titre, articles
abrogés), commentaires d'`assistant_ia/base/`. À reporter dans le service de l'équipe : ne plus proposer
`loi_18-07:10` ni `loi_18-07:11` (catalogue d'évaluation).

## Tests (ciblés, deux lancements)
1. `test_suite2_arabe`, `test_suite4_donnees_personnelles`, `test_suite6_conseiller`, `test_suite6_integration`,
   `test_suite6_sms`, `test_suivi_gps`, `test_textes_officiels`, `test_pages_legales`, `test_suite3_conformite`,
   `test_traductions_suite5`, `test_lint_suite11`, `test_documentation_lots` : **183 réussis, 2 échecs anciens**
   (`test_suite6_integration` : 2 tests qui échouent déjà sur 9e4acef).
2. `test_suite6_recherche`, `test_access`, `test_admin_wilaya`, `test_comptes_sans_role`, `test_suite3_securite`,
   `test_suite5_analyse_photo`, `test_suite9_outils_67b`, `test_suite8_kit_serveur` : **192 réussis, 2 échecs** :
   `test_ia_eteinte_la_recherche_marche` (ancien) et `test_routes_ouvertes_a_tout_compte_sont_relues` (routes de la
   tâche 70 non listées : corrigé sur la branche 70, 495dde5).
- Écran : `tsc` sans erreur ; `oxlint` : seulement les 2 avertissements déjà présents.

## Points à valider
1. Les numéros d'articles retirés des messages courts (« loi 25-11 » seul) : à garder ainsi, ou à écrire
   « art. 35 du texte modifié » ?
2. Point 13 de l'audit : délégué à la protection des données, registre des activités, motif dans le journal, rappel
   du délai de 5 jours pour une violation.
