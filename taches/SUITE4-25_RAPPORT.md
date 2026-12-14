# Suite 4, tâche 25 : kit de test à l'écran

Branche : `suite4-25-kit-test`, partie de `suite3-24-integration` (commit `0f60e6a`, CI verte). Rien n'est poussé
sur `main`. L'IA n'est pas touchée ; les 13 modules et les 2 phases ne changent pas ; aucun mot de passe n'est
changé ni écrit dans un fichier du dépôt.

## Ce qui est fait

1. **Dossier `tests-ecran/`** : un script de préparation par thème, en Python (bibliothèque standard seule, rien à
   installer), qui passe uniquement par l'API (adresse dans `TEST_API`, `http://127.0.0.1:8123` par défaut).
   Chaque script vérifie d'abord que la base est propre, prépare le thème, contrôle ce qu'il a fait, puis affiche
   « Prêt. » et ce qu'il a créé. En cas de problème il affiche la raison en une ligne et rend le code 1. La console
   Windows affiche les accents et l'arabe (sortie en UTF-8).
   - `theme1_crise.py` : crise en direct (signalement, circuit PCO → PCF, renfort de PCF à PCF, messages entre
     PCF, décisions du PCF).
   - `theme2_temps_reel.py` : temps réel et suivi GPS ; option `--en-direct MINUTES` pour continuer à envoyer des
     positions pendant qu'on regarde la carte.
   - `theme3_releve.py` : relèvement (mesures de l'art. 18 et de l'art. 80, comptes rendus) ; le compte rendu du
     module 7 est laissé à remettre à l'écran.
   - `theme4_exercice_veille.py` : exercice C2 programmé et arrêté, plan C4 déclenché en exercice, vrai signalement
     d'un citoyen pendant l'exercice (le script vérifie qu'il arrive chez le PCO **sans** « [EXERCICE] » et que les
     notifications du plan d'exercice l'ont), bulletin de la cellule de veille.
   - `theme5_plan_orsec.py` : plan ORSEC de la commune (El Kseur) **et** plan de la wilaya (Béjaïa) ouverts, 13
     fiches remplies par leur rédacteur, remises et validées ; contrôles bloquants tous passés ; PDF vérifié.
   - `theme6_kpi.py` : signalements et plans aux états connus (El Kseur et Béjaïa), chiffres des KPI vérifiés.
   - `theme7_arabe.py` : parcours en arabe (signalements, plan, engagement, point de situation, message entre PCF,
     intervention, demande interne, plan ORSEC) ; le script échoue si une notification n'a pas de texte arabe.
2. **`consignes_1.txt` à `consignes_7.txt`** : commande de préparation, comptes à ouvrir, étapes à l'écran et ce
   qu'on doit voir, avec les vérifications en arabe.
3. **`tests-ecran/README.md`** : lancement sous Windows (`py tests-ecran\themeN_….py`), base propre, mots de passe.
4. **Job `tests-ecran` de la CI** : pour chacun des 7 scripts, un serveur neuf (base SQLite neuve avec le jeu de
   démonstration) sur le port 8123, puis le script ; le job échoue si un script s'arrête en erreur. Les branches
   `suite4-*` lancent la CI.

## Corrections faites en chemin (avec un test chacune)

1. **Nom de fichier accentué au téléchargement** : l'export PDF du plan ORSEC de la wilaya
   (« ORSEC-BÉJAÏA-V1.pdf ») envoyait un en-tête `Content-Disposition` en latin-1, non conforme ; un nom hors du
   latin-1 aurait donné une erreur 500. Nouveau `app/core/piece_jointe.py` (RFC 6266 : nom ASCII + `filename*` en
   UTF-8), utilisé par tous les téléchargements (point de situation, alertes, rapports, traces GPS, modèle et export
   du plan ORSEC, comptes à créer). Test : nom accentué lisible et plus aucun en-tête écrit à la main.
2. **Notifications sans texte arabe** pendant le parcours en arabe :
   - consignes d'un plan déclenché (« Plan communal — El Kseur déclenché (inondations). Consignes : … ») ;
   - fiche demandée sans date limite ;
   - point de situation sans précision.

   La traduction accepte maintenant une valeur vide dans un modèle, et les modèles et libellés manquants sont
   ajoutés (`messages_ar.py`, section « Suite 4, tâche 25 »). Test : chaque type de plan × 3 niveaux × avec ou sans
   consignes est traduit, sans mot français restant hors des noms de lieu.

## Tests ajoutés

`backend/tests/test_suite4_tests_ecran.py` : un test par thème sur une base de démonstration neuve (ce que le
script laisse dans la base), arrêt du script sur une base pas propre, compte de veille créé une seule fois, nom de
fichier accentué, notifications du parcours en arabe, job `tests-ecran` de la CI (les 7 scripts, port 8123, base
neuve, branches `suite4-*`).

## Vérifications

- Les 7 scripts lancés chacun contre un vrai serveur (uvicorn, port 8123) sur une base neuve, comme dans la CI :
  tous finissent sans erreur.
- Suite complète sur la machine de travail : 862 réussis, 15 sautés, aucun échec.

## Points à faire valider

1. **« Base propre »** : un script ne peut pas remettre la base à zéro par l'API. Il s'arrête sans rien modifier si
   un plan est déjà déclenché (thème 5 : si un plan ORSEC existe déjà) et demande de remettre la copie de la base de
   démonstration. Il faut donc remettre la copie avant chaque thème.
2. **Compte de la cellule de veille** : la base de démonstration n'en a pas. Le thème 4 le crée par l'administrateur
   (`veille.bejaia@cadm.dz`, wilaya de Béjaïa, même mot de passe que les comptes de démonstration) ; il faut donc le
   mot de passe de l'administrateur (`TEST_MOT_DE_PASSE_ADMIN` ou `SEED_ADMIN_PASSWORD`). Aucun mot de passe
   existant n'est changé. Faut-il ajouter ce compte au jeu de démonstration et à DemoAccounts.tsx ?
3. **Plans ORSEC du thème 5** : préparés jusqu'à « fiches validées » ; la commission, l'approbation et le visa
   restent à faire à l'écran (ils demandent un PV, une délibération et un scan). Responsable, suppléants et membres
   sont pris dans les comptes proposés par l'application, les moyens dans l'inventaire ; aucune mission n'est
   classée en relèvement (les missions restent celles du canevas).
4. **KPI « confirmés »** : le tableau de bord ne compte que les signalements au statut « confirmé » ; un signalement
   passé en intervention n'y est plus compté (il compte dans « interventions actives »). Le thème 6 est préparé en
   conséquence. Est-ce le sens voulu ?
5. **Point de situation en arabe** : le texte arabe garde en français les noms des modules et le libellé du plan
   qu'il cite ; et si un nom de module contient une virgule, le découpage de la liste peut se tromper. Non corrigé
   ici (il faudrait passer les identifiants au lieu du texte) ; à traiter dans une prochaine tâche si besoin.
6. **Traductions ajoutées** (consignes types des plans et noms des types en arabe) : traductions de l'application,
   à faire relire.
7. **Langue des consignes** : les fichiers `consignes_<n>.txt` sont en français, pour la personne qui teste ; la
   règle « fr et ar » vise les textes de l'application. À confirmer.
8. **Vu pour la tâche 26** : le document arabe du plan ORSEC (CanevasFeuilles.tsx) imprime les consignes des types
   de plan en français. Réglé par la décision 3 de la suite 4 (annexes en français sous un titre arabe : validé),
   rien à changer.

## Résultat final

CI de la branche (commit `238b5f1`, exécution 49371388206) : tous les jobs au vert, dont les 7 scripts
`tests-ecran` lancés chacun sur une base neuve (port 8123), `backend`, `frontend`, `docker`, `charge` et
`sauvegarde`.
