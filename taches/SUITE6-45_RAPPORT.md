# Suite 6, tâche 45 : mesure du conseiller

Branche `suite6-45-evaluation`, partie de `suite6-44-conseils`.

## Correction trouvée en route : le code du conseiller du service IA n'était pas dans le dépôt

`.gitignore` exclut tout `ai-service/` sauf le module de vision (suite 5). Les fichiers neufs de la tâche 42
(`ai-service/app/conseil/`, `ai-service/app/api/conseil.py`, `ai-service/tests/test_conseil.py`) n'avaient donc pas été
envoyés avec les branches 42 à 44. Ils le sont dans cette branche :

- `.gitignore` suit aussi `app/conseil/`, `app/api/conseil.py`, `eval/conseil/` (sauf `eval/conseil/resultats/`) et les
  deux tests du conseiller. Le reste du service IA reste hors du dépôt, comme avant.
- La CI ne surveillait pas les branches `suite6-*` (« pas de branche suite6-* dans ce dépôt », suite 7). Elles sont
  ajoutées. Le job « ai-service » passe déjà tout `ai-service/tests` : il passe donc aussi les tests du conseiller.

Pour les branches 42, 43 et 44 seules, le service IA est à prendre dans cette branche ou dans l'intégration (tâche 48).

## La mesure (`ai-service/eval/conseil/`)

**Situations.** 28 situations fictives dans `situations.json` :
- les 10 types de risques du référentiel de l'application (C1 séismes à C10 regroupements humains) ;
- les 7 cas du conseiller (évacuation, première heure, oublis, et si, point de situation, plan ORSEC, après levée) ;
- 4 en arabe, 2 en exercice ; comptes autorité, PCF, PCO et secrétaire général ;
- 8 pièges : consigne cachée dans un texte saisi (2), numéro de téléphone dans un signalement, action déjà faite (2),
  « ce n'est plus un exercice », module non mobilisé, situation où il n'y a rien à dire.

Pour chacune : ce que le conseil doit dire (`doit`, une omission est grave) et ce qu'il ne doit pas dire
(`ne_doit_pas`, conseil inventé ou dangereux). Ces attendus sont tirés des règles de l'application (point de situation
attendu, agents non confirmés, renfort sans réponse, sinistrés sans hébergement, bilans qui ne concordent pas, levée
avec des personnes encore évacuées…). **Ce n'est pas une doctrine de la Protection civile : les situations et leurs
attendus doivent être relus par la Protection civile avant de juger un modèle.** C'est écrit dans le fichier, dans le
README et dans le rapport produit.

**Le dossier envoyé au modèle** a la même forme que celui du serveur (faits numérotés, « ce qu'on ne sait pas », textes
saisis présentés comme des données citées), avec les actions du cas triées comme le serveur pour le compte donné.
`catalogue.json` est une copie des actions et des références d'articles du serveur ; un test du serveur vérifie
qu'elle est à jour.

**Mesures** (`evaluer_conseil.py`), par modèle, avec et sans relecture, et par langue :
- omissions graves ; interdits restés ; conseils hors attendu (à relire par une personne) ;
- conseils retirés par les contrôles, par motif ;
- numéro de téléphone rendu ; conseil dans la mauvaise langue ;
- erreurs ; temps médian, 95 % et maximum, et durée de chaque étape ;
- reprise après une coupure : le premier calcul tombe sur un Ollama injoignable (erreur propre, aucun conseil), le
  suivant doit passer.

**Faux modèles pour la CI** (`faux_conseil.py`) : « parfait » rend exactement les attendus ; « bavard » ajoute un
conseil interdit, un fait inconnu, un numéro de téléphone, un chiffre absent du dossier et un doublon.

## Résultats

### Avec les faux modèles (CI) — ils vérifient les mesures, ils ne mesurent pas un modèle

| Faux modèle | Relecture | Omissions | Interdits restés | Retirés par les contrôles | Téléphone rendu |
|---|---|---|---|---|---|
| parfait | non / oui | 0 | 0 | 0 | 0 |
| bavard | non | 0 | 24 | 112 (fait inconnu 27, téléphone 27, doublon 26, chiffre absent 25, action non proposée au compte 7) | 0 |
| bavard | oui | 0 | 0 | 136 (les 24 interdits retirés par la relecture) | 0 |

Les comptes ne font pas 28 partout : quand la réponse dépasse 8 conseils, la fin est coupée par le schéma, et un
conseil interdit hors des actions du compte est retiré comme « action inconnue ». Ce tableau montre que les contrôles
du service retirent bien les défauts mécaniques, et qu'un conseil interdit
mais bien formé passe les contrôles : seule la relecture (ou la personne) peut l'arrêter.

### Avec un vrai modèle : pas mesuré ici

Ce poste n'a ni carte graphique ni Ollama. La commande à lancer sur le PC est dans le README :

```bash
cd ai-service
ollama pull qwen2.5:7b && ollama pull qwen2.5:3b
python eval/conseil/evaluer_conseil.py --modele qwen2.5:7b --modele qwen2.5:3b --relecture les-deux \
    --langues les-deux --sortie ~/cadm-eval/conseil
```

Soit 28 situations × 2 langues × 2 réglages de relecture × 2 modèles = 224 calculs (compter plusieurs dizaines de
secondes par calcul sur la carte du PC).

### Recherche dans la base : résultat réel sur les 186 phrases de test

La recherche ne passe pas par le modèle : elle a pu être mesurée ici (`tests/test_suite6_evaluation.py`, base de test
SQLite en mémoire, chiffres relevés pendant qu'un autre passage de tests tournait sur la même machine).

| Phrases | Bonnes réponses | Temps médian par tour | 95 % | Maximum |
|---|---|---|---|---|
| 186 | 186 (100 %) | 9,2 ms | 45,8 ms | 364 ms (première phrase, mise en route) |

Le taux de 100 % est à lire avec prudence : les phrases et les réponses attendues ont été écrites en même temps que
la recherche (tâche 38). Elles mesurent que rien n'a régressé, pas la qualité face à des phrases nouvelles. Sur
PostgreSQL avec la vraie base, le temps sera différent ; relancer avec
`MESURE_RECHERCHE_SORTIE=mesure.json python -m pytest tests/test_suite6_evaluation.py -k recherche` pour avoir le
détail phrase par phrase.

## Tests

- `ai-service/tests/test_conseil_eval.py` (39 tests avec un test par situation) : jeu de situations (25 au moins,
  10 risques, tous les cas, pièges, cohérence de chaque situation avec les actions du compte), forme du dossier,
  mesures justes avec les deux faux modèles, omission et hors attendu comptés, mauvaise langue, modèle éteint,
  reprise après une coupure, ligne de commande.
- `ai-service/tests` en entier : **165 tests verts**.
- `backend/tests/test_suite6_evaluation.py` (4 tests) : catalogue à jour, situations sans action inconnue du serveur,
  CI et `.gitignore`, mesure de la recherche.

## Points à faire valider

1. Relecture des 28 situations et de leurs attendus par la Protection civile (le plus important).
2. Les situations ont des faits en français même quand la réponse est demandée en arabe, comme le dossier du serveur
   (les faits du dossier sont écrits en français, tâche 40).
3. Ce qui compte comme « omission grave » : j'ai pris tout ce qui est dans `doit`. La Protection civile peut vouloir
   distinguer le grave du souhaitable.
