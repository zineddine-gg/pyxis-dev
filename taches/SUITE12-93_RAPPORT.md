# Suite 12, tâche 93 : l'assistant du citoyen donne les secours, les consignes et les abris

Branche `suite12-93-secours-citoyen`, partie de `deploiement-2112` (`ff9b571`, la version installée sur la station).
`main` et `deploiement-2112` ne sont pas touchés. Rien n'est poussé sur GitHub.

## Le problème (essai du 20/12 sur la station, compte citoyen)
| Question | Réponse avant | Cause |
|---|---|---|
| « il y a des abris a elkseur ? » | « Pas accessible avec ce compte. » | `lire_hebergement` lit les sites du personnel (droit `hebergement:lire`) : le citoyen ne l'a pas. |
| « il y a un feu de foret je dois me refugier je vais ou » | « Pas accessible avec ce compte. » | « foret » est reconnu comme le module 10 (mot « forets » du vocabulaire) : la question devient « personnes du module 10 », interdite au citoyen. |
| « je dois faire quoi il y aa un feu » | « aucun élément… » + article 35 de la loi 24-04 | Aucun mot connu : la question part vers les textes de loi, qui ne parlent pas des gestes à faire. |

## Ce qui est fait
- **Nouveau `backend/app/modules/assistant_ia/base/secours.py`** : reconnaît une demande d'aide (feu, feu de forêt,
  inondation, séisme, « au secours », « je vais où », « me réfugier », « حريق », « وين نروح »…, mots dans
  `vocabulaire.json`, section `secours_citoyen`, fautes de frappe rattrapées).
- **Compte citoyen (ou sans rôle)** : une demande d'aide passe avant tout le reste et reçoit, dans cet ordre :
  1. « En danger ? Appelez tout de suite la Protection civile : 14 ou 10 21 » et une fiche avec un bouton
     « Appeler » par numéro (plus le 10 70 des forêts quand il y a un feu) ;
  2. le plan ORSEC **réel** déclenché sur sa commune, s'il y en a un (jamais un exercice), avec ses consignes ;
  3. les consignes du type de catastrophe (table fixe de `seed.py`, déjà montrées au citoyen), en arabe avec
     `messages_ar.py` ; un feu sans mot « forêt » reçoit celles des feux de forêts ;
  4. « Si les secours demandent d'évacuer, partez tout de suite et allez au lieu qu'ils indiquent » ;
  5. les sites d'hébergement d'urgence de la commune (citée dans la question, sinon celle du compte), les unités de
     la Protection civile et de santé de la commune, avec leur source ; sans site dans la commune : la plus proche ;
  6. le tableau des 9 numéros d'urgence, et les liens « Abris et ressources », « Numéros utiles », « Signaler »,
     « Consignes ».
- **« Il y a des abris à … ? »** (citoyen) : plus de refus ; mêmes sites que la page « Abris et ressources ».
- **Autres comptes** : rien ne change (« que faire en cas de séisme » d'un PCF va toujours aux textes) ; seul un
  refus sur une demande d'aide est remplacé par les numéros.
- « Afficher à nouveau » rejoue la réponse ; « et à Amizour ? » ensuite donne les abris d'Amizour.
- Aucun appel au service d'IA, aucun nom de personne, lecture seule. Textes en français et en arabe (`textes.py`).

## D'où viennent les données (rien d'inventé)
- **Abris et secours** : plan d'intervention « Inondation » 2024-2025 de la Protection civile de Béjaïa (fiches 09-03,
  04-05, 07-03, 07-04), déjà dans `inondation/referentiel.py` et sur la page citoyen. La réponse le dit.
- **Numéros** : ceux que l'appli affiche déjà (`ContactsPage.tsx`, `NUMEROS_URGENCE`). Vérifiés le 20/12 :
  - 14 et 1021 : la Protection civile « invite les citoyens à contacter immédiatement son numéro vert 1021 ou le
    numéro d'urgence 14 » (L'Écho d'Algérie, 18/08/2025) ;
  - 1070 : numéro vert gratuit pour signaler un feu ou un danger en forêt (Algérie Presse, 02/07/2023, conservation
    des forêts ; 20/08/2023, campagne de la Protection civile à Oran).
  - Les sites officiels n'ont pas pu être ouverts d'ici (protectioncivile.dz ne répond pas, Radio Algérie refuse la
    lecture automatique) : ces confirmations viennent de la presse qui cite ces services.
- **Gestes face au feu** : les consignes C4 déjà dans l'appli (« Éloignez-vous du feu, dans le sens opposé au vent… »).
  Je n'ai trouvé aucune page officielle lisible d'ici qui donne une liste de gestes ; je n'en ai donc ajouté aucun.

## Tests
- `backend/tests/test_suite12_secours_citoyen.py` : **20 réussis** (les 3 phrases du 20/12, 10 demandes d'aide en
  français, darija et arabe, abris d'El Kseur, commune sans site, arabe, plan réel contre exercice, « Afficher à
  nouveau » et suite sur Amizour, comptes professionnels inchangés, détection, routes `/ask` et `/ask/stream` sans
  appel au service d'IA).
- Fichiers voisins lancés ensemble (134 tests) : `test_suite6_recherche`, `test_suite6_integration`,
  `test_suite6_ecran_assistant`, `test_suite10_citoyen`, `test_assistant_ia`, `test_suite2_arabe` et le nouveau :
  **131 réussis, 3 échecs qui existaient déjà sur `deploiement-2112`** (vérifié en relançant sans mes changements) :
  - `test_ia_eteinte_la_recherche_marche` : le test coupe `httpx.Client`, qui coupe aussi le client de test
    (TestClient est un `httpx.Client` dans la version actuelle de Starlette) ;
  - `test_conseiller_documente_les_reglages_reels` : `CONSEILLER_IA.md` ne dit pas « 21 actions » ;
  - `test_patch_equipe_reflete_le_code_de_la_branche` : le patch d'équipe ne correspond plus à `AssistantPage.tsx`.
- `test_assistant_ia.py` : la question du citoyen « Que faire en cas de crue soudaine ? » reçoit maintenant les
  secours ; le test du chemin vers les textes utilise « Qui déclenche le plan ORSEC communal ? ».
- Aucun écran modifié : pas de `tsc` ni de `lint` à relancer.

## Points à valider
1. **Gestes face au feu** : les consignes C4 de l'appli sont gardées telles quelles. Si tu as un document de la
   Protection civile ou de la DGF avec la liste officielle, je la mets à la place (table fixe de `seed.py`).
2. **Abris pour un feu** : les sites viennent du plan « Inondation » (seuls sites publiés). La réponse dit qu'ils
   ouvrent sur décision des autorités. D'accord pour les montrer aussi pour un feu ou un séisme ?
3. **Feu sans « forêt »** (« il y a un feu ») : il reçoit les consignes des feux de forêts et le 10 70. D'accord, ou
   seulement le 14 et le lien « Consignes » (fiche « Incendie » des bâtiments) ?
4. **Comptes professionnels** : seul un refus est remplacé par les numéros ; « que faire en cas de séisme » d'un PCF
   va toujours aux textes. Faut-il aussi les secours pour eux ?
5. **Mise à jour de la station** : à fusionner puis à installer avec `mettre_a_jour.sh` (branche `suite12-92`) quand
   tu valides. Seul le serveur change (Python), pas le site.
