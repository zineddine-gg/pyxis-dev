# Suite 3, tâche 19 : conformité aux textes

Branche : `suite3-19-conformite`, partie de la base de la suite 3 (`suite2-17-documents` + `origin/references-textes`,
commit `04b0f63`). Rien n'est poussé sur `main`. Aucun code nouveau : seulement l'audit, des commentaires et des textes
corrigés, et un test.

## Ce qui est fait

1. **`docs-projet/AUDIT_CONFORMITE.md`** : une ligne par article utile du décret 19-59 (32 lignes), de la loi 24-04
   (21 lignes) et de la loi 18-07 (21 lignes). Colonnes : article cité mot pour mot, ce qu'il demande, ce que fait le
   code (fichier, route, test), état (conforme / choix de l'application / manque / hors périmètre). Les citations
   viennent des textes de `references/textes/` et un test les vérifie toutes.
2. **Décret 25-63** : il est pris en application des articles 73 et 76 de la loi 24-04 et traite des « plans
   particuliers d'intervention et des plans internes d'intervention » ; le mot ORSEC n'y apparaît pas. Il ne traite donc
   pas des plans ORSEC ; l'audit le dit et ne va pas plus loin.
3. **Hors périmètre** (déjà décidé) : plans national et inter-wilaya et CIGEC (décret 19-59, art. 5, 6, 19 à 26 ;
   loi 24-04, art. 82), sites sensibles (décret 19-59, art. 11, 12, 41, 44), plan des décombres (loi 24-04, art. 83),
   PPI (loi 24-04, art. 73 à 76, et décret 25-63), défense nationale (décret 19-59, art. 49).
4. **Commentaires et textes corrigés** (un choix de l'application y était présenté comme « la loi dit ») ; aucun
   comportement ne change :
   - décret 19-59, art. 10 (`redaction/models.py`, `redaction/service.py`) : l'article dit seulement « Le plan ORSEC
     communal est visé par le wali » ; l'entrée en vigueur au visa et l'archivage sont un choix de l'application ;
   - art. 22 (`plans/service.py`) : citation exacte ; le comptage des wilayas par type de plan est un choix (L1) ;
   - art. 37 et 48 (`plans/rappels.py`) : le PCF de la commune rend compte au wali ; reprendre les comptes rendus des
     modules dans le rapport est un choix ;
   - art. 46 al. 3 (`moyens/controle.py`, `plans/models.py`, `ConsultationPlanPage.tsx`) : l'alinéa demande des
     ressources « disponibles et opérationnelles à tout moment », pas un contrôle périodique ;
   - loi 24-04, art. 2 et 21 (`plans/alerte_autorite.py`) : joindre les consignes à l'alerte est un choix ;
   - loi 18-07 : « aucun nom de personne (loi 18-07) » devient « choix de l'application ; loi 18-07, art. 9 » dans
     6 fichiers de code, dans le PDF du point supérieur et dans les textes d'écran `psup.noNames` et
     `pc.accord.text` (français et arabe, `messages_ar.py` compris).

## Tests

- `backend/tests/test_suite3_conformite.py` (13) : l'audit couvre les articles attendus et chaque ligne a un état ;
  chaque citation de la colonne « Article » est retrouvée mot pour mot dans les textes (le test refuse une phrase
  inventée) ; le décret 25-63 ne contient pas « ORSEC » ; les formulations corrigées ne reviennent pas.
- `test_suite2_arabe.py`, `test_points_superieurs.py`, `test_postes_commandement.py`, `test_visa_wali.py`,
  `test_alerte_evacuation_l3.py`, `test_requisitions_moyens.py` : réussis.
- Écrans : `tsc` sans erreur, lint avec les 2 avertissements habituels d'`AssistantPage` (non touché), aucune clé sans
  arabe.
- Suite complète et CI : voir « Résultat final ».

## Routes, tables, écrans touchés

Aucune route ni table. Textes : `psup.noNames`, `pc.accord.text` (fr et ar), une ligne du PDF du point supérieur, une
aide de la page de consultation du plan.

## Points à faire valider

Le détail et les propositions sont à la fin de `docs-projet/AUDIT_CONFORMITE.md` (points 1 à 12). En bref :

1. **Deux phases.** Le décret 19-59 (art. 15) en prévoit trois, la loi 24-04 (art. 69) deux, « urgence » et
   « évaluation et contrôle » ; l'application garde urgence et relèvement (choix validé, non modifié). Le décret 19-59
   a été pris sous la loi 04-20, abrogée par la loi 24-04 (art. 91), et aucun nouveau décret n'est dans
   `references/`.
2. **Guide de l'art. 13** : absent de `references/` ; le canevas 2022 en tient lieu ?
3. **Ordre de priorité de la loi 24-04, art. 68** : non appliqué.
4. à 12. **Loi 18-07, vrais manques, aucun code écrit** : base du traitement et consentement à l'inscription (art. 7) ;
   mineurs (art. 8) ; notice d'information incomplète et dont une phrase n'est plus vraie (art. 9 et 32) ; durées de
   conservation hors GPS (art. 9 e) ; déclaration à l'autorité nationale et contrat d'hébergement (art. 12 à 14, 39) ;
   blessés décrits dans les signalements (art. 18) ; accès, export, rectification et effacement par le citoyen
   (art. 34, 35) ; registre et notification des violations (art. 38, 43) ; adresse électronique dans le journal.
   La notice « Confidentialité » de l'accueil promet une demande d'accès « depuis votre espace citoyen » qui n'existe
   pas : je ne l'ai pas réécrite, car le responsable du traitement et les durées doivent venir de vous.

## Résultat final

- CI GitHub Actions sur `suite3-19-conformite` (run 49325397831, lancé à la main car les déclencheurs de la base ne
  couvrent pas encore `suite3-*`, ajout de la tâche 18) : **verte**. Backend : 770 tests passés, 5 ignorés.
  Frontend : vérification des types, lint et build passés.
- Conflit attendu à l'intégration (tâche 24) : la première ligne de `backend/app/modules/moyens/controle.py`, modifiée
  aussi par la tâche 18 ; les deux versions seront gardées.
