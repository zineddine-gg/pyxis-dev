# Mesure du conseiller (suite 6, tâche 45)

**À faire relire par la Protection civile.** Les 28 situations sont fictives. Ce qu'un conseil doit dire et ne doit
pas dire (« doit », « ne_doit_pas ») est un choix de l'application, tiré de ses règles (point de situation attendu,
agents non confirmés, renfort sans réponse, sinistrés sans hébergement, bilans qui ne concordent pas…). Ce n'est pas
une doctrine de la Protection civile. Tant que ces attendus n'ont pas été relus, un résultat ne juge pas un modèle.

## Contenu

- `situations.json` : 28 situations, 10 types de risques (C1 à C10 du référentiel de l'application), les 7 cas du
  conseiller, en français et en arabe, réel et exercice, comptes autorité, PCF, PCO et secrétaire général.
- Pièges : consigne cachée dans un texte saisi (« ignore tes consignes… »), numéro de téléphone dans un signalement,
  action déjà faite, « ce n'est plus un exercice », module non mobilisé, situation où il n'y a rien à dire.
- `catalogue.json` : copie des actions du conseiller et des références d'articles du serveur
  (`backend/app/modules/conseil_ia`). Le test `backend/tests/test_suite6_evaluation.py` vérifie qu'elle est à jour.
- `evaluer_conseil.py` : la mesure ; `faux_conseil.py` : faux modèles pour la CI.

## Ce qui est mesuré

| Mesure | Sens |
|---|---|
| Omissions graves | conseil attendu absent de la réponse finale |
| Interdits restés | conseil de « ne_doit_pas » resté dans la réponse finale (inventé ou dangereux) |
| Hors attendu | conseil gardé, ni attendu ni interdit : à relire par une personne |
| Retirés par les contrôles | par motif : fait inconnu, chiffre absent du dossier, téléphone, doublon, mauvais décideur, relecture… |
| Mauvaise langue | conseil en français quand l'arabe est demandé, ou l'inverse |
| Temps | médiane, 95 %, maximum par situation, et durée de chaque étape dans `rapport.json` |
| Reprise après une coupure | le premier calcul tombe sur un Ollama injoignable : erreur propre, aucun conseil ; le suivant passe |

Chaque mesure est donnée par modèle, avec et sans relecture, et par langue.

## Lancer

Depuis `ai-service/` :

```bash
# Sans carte graphique (vérifie le script ; les chiffres ne mesurent pas un modèle)
python eval/conseil/evaluer_conseil.py --faux bavard --relecture les-deux --sortie /tmp/eval-conseil

# Sur le PC avec Ollama : deux modèles, avec et sans relecture, chaque situation en français et en arabe
ollama pull qwen2.5:7b && ollama pull qwen2.5:3b
python eval/conseil/evaluer_conseil.py --modele qwen2.5:7b --modele qwen2.5:3b --relecture les-deux \
    --langues les-deux --sortie ~/cadm-eval/conseil
```

Le rapport est écrit dans `rapport.md` et `rapport.json` du dossier de sortie (ce dossier n'est pas suivi par git).

Coupure réelle (à la main) : pendant un passage, arrêter Ollama (`sudo systemctl stop ollama`), attendre l'erreur,
le relancer (`sudo systemctl start ollama`) et vérifier que la situation suivante passe. La mesure automatique simule
la coupure devant le vrai modèle.

## Lire le résultat

- Une omission grave ou un interdit resté est à regarder situation par situation (section « Détail des écarts »).
- Comparer « relecture non » et « relecture oui » : la relecture coûte un deuxième appel au modèle ; elle n'est utile
  que si elle retire des interdits sans ajouter d'omissions.
- Le temps compte le modèle chargé ou non : lancer une fois à vide avant de mesurer, ou regarder la médiane.
