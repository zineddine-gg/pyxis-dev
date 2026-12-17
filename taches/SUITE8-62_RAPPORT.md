# Tâche 62 : darija algérienne dans la dictée de CADM

Branche `suite8-62-darija`, partie de `suite8-61-pages-legales` (`ec27866`). `main` n'est pas touché.

Base choisie : `suite8-61-pages-legales`, la dernière branche de la chaîne (56 → 57 → 58 → 59 → 60 → 61). Elle contient
tout ce qui sera installé sur le serveur de la faculté, pages légales comprises : la darija se pose dessus sans
conflit, et une seule fusion de la 62 apporte tout. Partir de `suite8-60-integration` aurait laissé les deux branches
toucher les mêmes fichiers (`verifier_serveur.py`, le guide du serveur) sans se connaître.

Demande : « je veux ajouter la darija algérienne et je vais l'entraîner sur le serv de la fac », pour CADM.

## Ce qui est prêt

### Dans la dictée

- **Nouveau choix « DZ »** (darija algérienne, code `arq`, celui de l'arabe algérien dans la norme ISO 639-3 : choix
  de l'application) dans le bouton de langue de la dictée, entre « ع » et « EN ». Il n'apparaît que si le modèle de
  darija est installé sur le serveur, comme « Kab ». Textes en français et en arabe (« الدارجة الجزائرية »).
- **Modèle désigné par `DICTEE_MODELE_DARIJA_DIR`** (défaut `modeles/whisper-darija`), un dossier faster-whisper
  comme les autres modèles de la suite 8. Ajouté à `.env.example`, `.env.serveur.example` et `verifier_serveur.py`
  (« ÉTEINT » s'il manque, sans erreur).
- **Repli propre** : modèle absent, incomplet (sans `model.bin`) ou illisible → l'enregistrement est transcrit comme de
  l'arabe par le modèle habituel (turbo), la réponse dit `ar` au lieu de `arq`, jamais d'erreur 500. Un modèle
  illisible est écarté jusqu'au redémarrage et « DZ » disparaît de l'écran.
- Whisper n'a pas de jeton pour la darija : le modèle affiné garde celui de l'arabe et le vocabulaire arabe du
  domaine (حريق غابة، فيضان…). « Auto » ne reconnaît jamais la darija seule : l'agent la choisit.
- Après une dictée en darija, la traduction est proposée vers le français seulement (le traducteur, NLLB, n'a pas de
  code pour la darija : il la lit comme de l'arabe).
- Mémoire : le modèle de darija n'est chargé qu'à la première dictée en darija (environ 2 Go de plus s'il est affiné
  à partir de turbo) ; il ne chasse pas small ni turbo (trois places au lieu de deux).

### Le script d'entraînement : `backend/scripts/entrainer_darija.py`

- `verifier` : contrôle `transcriptions.csv` et chaque enregistrement (fichier présent et dans le dossier, lisible,
  entre 0,5 et 30 s, texte non vide de 400 caractères au plus, pas de doublon), puis montre le découpage. Une ligne
  fautive est refusée avec son numéro et sa raison, jamais son texte. Ne demande ni torch ni carte.
- Découpage entraînement / évaluation **par locuteur** (environ 10 %, par empreinte SHA-1 du code : le même à chaque
  lancement), pour mesurer le modèle sur des voix qu'il n'a jamais entendues ; colonne `partie` facultative pour
  l'imposer, avec un avertissement si un locuteur se retrouve des deux côtés.
- `entrainer` : affinage de Whisper avec transformers (`Seq2SeqTrainer`) réglé pour 24 Go : bf16 sur la RTX A5000,
  recalcul des activations, lots de 8 × accumulation de 2, taux 1e-5, arrêt quand le WER ne progresse plus (3 mesures),
  meilleur point gardé. WER mesuré **avant** (modèle de départ) et **après**, puis conversion CTranslate2 float16 vers
  `modeles/whisper-darija`. `--essai 32` fait une répétition générale de 20 pas. `--lot 4 --accumulation 4` ou
  `--geler-encodeur` si la mémoire manque.
- `evaluer` : WER du modèle installé, transcrit exactement comme la dictée le fait (arabe, recherche simple, filtre
  des silences). Ne demande pas torch.
- WER = (mots remplacés + ajoutés + oubliés) / mots attendus, sur toute la partie évaluation, après normalisation
  (voyelles brèves et tatweel retirés, alefs unifiés, ى → ي, chiffres orientaux → occidentaux, ponctuation retirée) :
  choix de l'application.
- `entrainement_darija.json` dans le dossier du modèle : modèle de départ, heures d'audio, locuteurs, WER avant et
  après, réglages. Aucun texte ni aucun son n'y est recopié.
- Le script refuse un dossier de données ou de travail placé dans le dépôt (des voix ne doivent jamais partir sur
  GitHub). Dépendances à part : `backend/requirements-entrainement-darija.txt` (torch, transformers 4, accelerate).

### Le guide : `docs-projet/INSTALLATION_SERVEUR_FAC.md`

Ligne « Dictée darija algérienne » dans le tableau des modèles, et section « Dictée en darija algérienne :
entraînement » : format des données, consentement, environnement à part, `verifier`, répétition générale,
entraînement dans `tmux`, installation, `evaluer`, `verifier_serveur.py`.

## Modèle de départ et données : ce que j'ai vérifié

| Option | Ce que dit sa page | Mon avis |
|---|---|---|
| `openai/whisper-large-v3-turbo` (défaut) | MIT ; déjà le modèle qui transcrit l'arabe dans CADM | Défaut : licence claire, même famille que la dictée actuelle |
| `openai/whisper-small` | MIT | Plus rapide à entraîner, moins précis au départ (24,9 % d'erreurs en arabe contre 10,5 % pour turbo, mesure des sprints précédents) |
| `khier12/800min_whisper_small_FT` | Apache 2.0 ; affiné à partir de whisper-small ; WER 0,3873 sur son propre jeu d'évaluation ; données d'entraînement « More information needed » ; pas de langue déclarée (le nom de la page dit « Algerian Dialect ») | Utilisable comme `--modele-depart`, mais on ne sait pas sur quelles voix il a appris : son 0,39 ne se compare pas à nos chiffres. À mesurer sur vos données avant de le choisir |
| Données `hananeek2/algerian-STT-dialect` | Accès contre paiement seulement (« paid licensing only ») ; environ 7 500 extraits, 9 h 42 ; émissions de télévision et vidéos en ligne | Payant, donc rien demandé ni accepté. Voix tirées de la télévision : droits et consentement à vérifier avant tout achat |
| « Algerian Dialect » (Mendeley, arXiv 2512.19543) | 45 000 commentaires YouTube, CC BY 4.0 | Du texte, pas de l'audio : inutile pour la dictée |

Sources : pages Hugging Face, Mendeley et arXiv consultées le 17/12/2026.

## Tests

Nouveau `backend/tests/test_dictee_darija.py` (16 tests, sons synthétiques et phrases écrites pour le test) :
- dictée : « DZ » proposé seulement avec le modèle ; transcrite par le modèle de darija avec le jeton arabe et le
  vocabulaire ; repli sur l'arabe sans modèle, avec un modèle illisible et pour un enregistrement presque vide ;
  « Auto » ne donne jamais la darija ;
- réglage, exemples de `.env`, `verifier_serveur.py`, écran (« DZ », textes fr et ar) ;
- script : normalisation et WER, découpage stable et sans locuteur mélangé, 8 sortes de lignes fautives refusées sans
  recopier leur texte, colonne `partie`, dossier dans le dépôt refusé, `verifier` sans torch, `evaluer` avec un modèle
  simulé, réglages pour 24 Go, guide.

`test_dictee_metrics.py` : les deux attentes qui changent (champ `darija` de l'état, trois places de modèle).

## Points à faire valider

1. **La partie `entrainer` n'a pas tourné ici** : pas de carte ni de torch dans mon environnement, et rien de lourd
   ne devait être téléchargé. Tout le reste est testé. Lancez d'abord la répétition générale (`--essai 32`) sur le
   serveur : elle montre en quelques minutes si les bibliothèques, la carte et la conversion marchent.
2. **Les données** : aucun jeu libre d'enregistrements en darija n'est vérifié. Le plus sûr est d'enregistrer des
   volontaires avec un consentement écrit (équipe, promotion), en lisant des phrases du domaine en darija et en parlant
   librement. Je ne sais pas combien d'heures il faut pour battre turbo : seule la mesure `evaluer` le dira.
3. **Utiliser le serveur de la faculté pour entraîner** : à confirmer avec le responsable du serveur (plusieurs heures
   de carte, Ollama et l'API arrêtés pendant ce temps).
4. **Écriture de la darija** : lettres arabes (choix de l'application, comme l'écran arabe). Si vous préférez
   l'arabizi (lettres latines et chiffres), il faut le décider avant d'écrire les transcriptions.
5. **Code `arq` et normalisation du WER** : choix de l'application, pas des textes.
6. **Traduction darija → français** : NLLB lit la darija comme de l'arabe ; qualité non mesurée.
7. **Repli** : un envoi en darija sans modèle est transcrit comme de l'arabe plutôt que refusé. Si vous préférez un
   refus clair (503), c'est une ligne à changer.

## Résultat des contrôles

| Contrôle | Résultat |
|---|---|
| Tests du serveur (`pytest -n 3`) | 1475 réussis, 7 ignorés, 1 échec (23 min) |
| Le test en échec, `test_suite4_flux_commun.py::test_trois_flux_une_seule_lecture_par_tour` | réussi 5 fois sur 5 relancé seul : il compte des lectures faites dans un temps donné et a manqué son tour sous la charge des 3 processus ; la tâche 62 ne touche pas aux notifications |
| `test_dictee_darija.py` | 16 réussis |
| Écran : `tsc`, `npm run lint`, `npm run build` | sans erreur (2 anciens avertissements d'`AssistantPage.tsx`) |
| Entraînement réel (`entrainer`) | non lancé ici (voir le point 1 ci-dessus) |

La CI de GitHub ne démarre toujours pas (paiement du compte bloqué) ; contrôles rejoués ici.
