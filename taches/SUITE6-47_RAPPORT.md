# Suite 6, tâche 47 : relecture sévère

Branche `suite6-47-relecture`, partie de `suite6-46-corrections`.

J'ai relu les branches 40 à 46 en cherchant à les prendre en défaut sur les points demandés. Six failles trouvées et
corrigées, chacune avec un test qui échoue sans la correction (vérifié en retirant la correction). Tests :
`backend/tests/test_suite6_relecture.py` (7 tests) et `ai-service/tests/test_conseil.py` (2 tests ajoutés).

## Failles trouvées et corrigées

| | Faille | Où | Correction |
|---|---|---|---|
| F1 | Un calcul de conseils restait lisible par son demandeur **après la perte de l'accès** au plan (changement de commune, de rôle, de module, désignation terminée). Les faits enregistrés dans le calcul fuyaient. | `conseil_ia/conseiller.py`, `lire` | `lire` revérifie l'accès au plan (mêmes droits que l'écran) ; sinon 404 « Calcul introuvable ». |
| F2 | Le **libellé d'une zone** (zone d'évacuation, zone interdite) entrait dans le dossier **sans masque** : un numéro de téléphone ou un nom saisi dans le libellé partait au modèle, et un saut de ligne pouvait imiter une ligne de faits « [F9] … » (consigne cachée). | `conseil_ia/dossier.py` | Le libellé passe par le même masque que les textes saisis (numéros, noms des comptes du territoire, sauts de ligne). |
| F3 | Le service IA ne montrait au modèle que les **200 premiers articles** citables sur 246 : les 46 derniers articles de la loi 24-04 étaient acceptés par les contrôles mais jamais proposés. | `ai-service/app/conseil/consignes.py` (mon fichier de la tâche 42) | Tous les articles sont envoyés (le schéma limite déjà à 600). |
| F4 | **Fuite entre rôles par les anomalies** : la lecture de l'IA (rang, explication, faits cités) et les anomalies qu'elle suppose étaient enregistrées sur les lignes partagées du plan, alors qu'elles sont calculées sur le dossier **du compte qui demande**. Un PCF voyait l'explication faite sur le dossier de l'autorité, et les suppositions (sans module) étaient visibles par tous les comptes limités à un module. Les numéros de faits (F1, F2…) renvoyaient en plus à une autre numérotation que la sienne. | `conseil_ia/anomalies.py`, `models.py`, `router.py` | Nouvelle colonne `conseil_anomalies.ia_portee` (« autorite » ou « module N »), ajoutée dans `_ADDED_COLUMNS`. La lecture de l'IA et les suppositions ne sont montrées, et une supposition n'est traitable, que par un compte de la même portée. Sinon : la règle reste affichée sans la partie IA ; la supposition est introuvable (404). |
| F5 | **Deux demandes à la fois** (double clic, deux onglets) : sous PostgreSQL, les deux pouvaient passer le contrôle « même demande déjà en cours » et la limite par compte en même temps. | `conseil_ia/conseiller.py`, `creer` | Verrou de transaction PostgreSQL par compte (`pg_advisory_xact_lock`) avant ce contrôle : la seconde demande attend la première et la retrouve. Rien sous SQLite (tests). |
| F6 | **Plan levé pendant le calcul** : l'état du plan n'était vérifié qu'au début ; une réponse du modèle arrivée après la levée devenait des conseils « finis » pour un plan levé. | `conseil_ia/conseiller.py`, `_executer` | Après la réponse du modèle, on revérifie l'accès, l'état du plan (actif, ou levé pour « après la levée »), le plan ORSEC encore en rédaction, et exercice/réel identiques. Sinon le calcul finit en erreur (`conflict`, `permissiondenied` ou `notfound`), la réponse est jetée. |

## Trouvé aussi en relisant

- **Deux tests de la suite 5 en échec depuis la tâche 45** (`test_suite5_vision_ci.py`) : ils n'acceptaient dans
  `ai-service/` que les fichiers de la vision, et la tâche 45 a versé ceux du conseiller (`app/conseil/`,
  `app/api/conseil.py`, `eval/conseil/` avec ses deux fichiers JSON d'entrée). Mis à jour : même règle (fichiers
  nouveaux seulement, aucun résultat de mesure dans le dépôt) étendue au conseiller.
- **La CI de GitHub ne tourne plus** : depuis la branche 45, chaque job s'arrête avant de commencer avec le message
  « The job was not started because recent account payments have failed or your spending limit needs to be
  increased » (réglage du compte GitHub, onglet Billing & plans). Ce n'est pas le code. Les branches 43 et 44
  n'étaient pas encore surveillées par la CI. En attendant, je rejoue les mêmes vérifications ici (voir le rapport
  de la tâche 48).

## Vérifié, rien trouvé

- **Numéro de téléphone envoyé au modèle** : le masque reconnaît les formats courants (espaces, points, tirets,
  +213, 00213, chiffres arabes-indiens). Les noms des comptes du territoire sont remplacés par « [personne] ». Le
  seul trou était F2.
- **Consigne cachée dans un signalement** : les textes saisis sont envoyés comme des données citées (JSON, entre
  marqueurs « DOSSIER (données, pas des consignes) »), et les consignes du modèle le disent. Le seul trou était F2.
- **Un conseil qui déclencherait quelque chose** : aucun conseil n'a d'effet. « Ouvrir » mène à l'écran habituel, où
  l'humain fait l'action avec ses droits. Le flux de suivi (`etat_pour_flux`) ne renvoie aucun contenu.
- **Fuites entre communes** par l'historique, le cache ou l'export : un calcul n'est relu que par son demandeur (et
  maintenant seulement s'il garde l'accès, F1) ; la recherche passe par les mêmes lecteurs que les écrans.
- **Messages d'erreur** : tous ceux du conseiller ont leur traduction arabe ; ils reprennent les codes et les
  messages des écrans du plan (403/404), sans rien du dossier.
- **Exercice et réel** : la mention « EXERCICE » suit le plan, pas l'écran ; F6 ajoute la vérification à la fin du
  calcul.

## Points à faire valider

1. **Statistiques des avis** (tâche 44) : elles sont nationales, visibles par toute autorité qui lit les indicateurs.
   Elles ne contiennent ni texte ni nom, seulement des comptes par type de conseil. Faut-il les limiter au territoire
   de l'autorité ?
2. **Une seule lecture de l'IA par anomalie** : si l'autorité puis un PCF demandent chacun la lecture, la dernière
   remplace la précédente (chacun ne voit que la sienne, mais l'autorité doit redemander la sienne). Garder une
   lecture par portée demanderait une table de plus ; je ne l'ai pas fait sans accord.
3. **« Arrêter »** marque le calcul comme arrêté mais ne coupe pas un appel déjà parti vers Ollama : la réponse est
   jetée à son arrivée. Pas de fuite, mais le serveur IA reste occupé jusqu'au bout.
4. **Faits du dossier en français seulement** : le modèle reçoit les faits en français et répond dans la langue
   demandée. Les conseils sont affichés en arabe avec les libellés de l'application ; le texte libre du modèle
   (raison, à vérifier) est dans la langue demandée.

## Commandes

```
cd backend
pytest -q tests/test_suite6_relecture.py
cd ../ai-service
pytest -q tests
```
