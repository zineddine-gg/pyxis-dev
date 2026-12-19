# Analyse des photos des signalements par l'IA locale (suite 5)

Un citoyen envoie un signalement avec une photo. Un modèle de vision installé sur nos serveurs décrit ce qu'on voit
(feu, bâtiment effondré, route coupée…) pour aider la Protection civile à vérifier plus vite. **L'IA ne décide
rien** : seul le PCO de la Protection civile (module 1) confirme ou rejette un signalement.

## 1. Fonctionnement

```
citoyen ──► POST /api/signalements (photo) ──► enregistré et routé tout de suite, comme avant
                     │
                     └─► ligne analyses_photo « en_attente » (si ANALYSE_PHOTO_ACTIVE)
                                 │  tâche de fond (toutes les 15 s, un seul processus à la fois par photo)
                                 ▼
                 service IA : POST /vision/analyser ──► Ollama local (modèle de vision)
                                 │
                                 ▼
             résultat contrôlé (listes fermées) ──► croisement avec l'application (règles, sans IA)
                                 │
                                 ▼
             fiche du signalement côté Protection civile : « Ce que l'IA voit sur la photo »
             « Aide à la vérification : à confirmer par la Protection civile »
```

1. **Service IA** (`ai-service/app/vision/`, route `POST /vision/analyser`, `ai-service/app/api/vision.py`) : reçoit
   une image JPEG, PNG ou WebP, la vérifie, la réduit (1024 px au plus), retire les métadonnées (EXIF, position GPS),
   l'envoie à Ollama avec un schéma JSON imposé, puis contrôle la réponse : une valeur hors liste est refusée, jamais
   devinée. Une seule analyse à la fois. Erreurs : 422 image illisible, 503 modèle absent, occupé ou injoignable,
   504 trop lent, 502 réponse non conforme.
2. **Serveur de l'application** (`backend/app/modules/analyse_photo/`) : table `analyses_photo` (une par
   signalement), tâche de fond avec 3 essais espacés, reprise après un arrêt, verrou PostgreSQL pour plusieurs
   processus, croisement avec l'application, droits, avis de la Protection civile, journal.
3. **Écran** : bloc sous la photo dans la fiche du signalement (alertes de la Protection civile), phrase
   d'information côté citoyen, paragraphe de la notice de confidentialité.

### Ce que rend le modèle

| Champ | Valeurs |
|---|---|
| `elements` | `feu`, `fumee`, `inondation`, `batiment_effondre`, `batiment_fissure`, `route_effondree`, `route_bloquee`, `pont_endommage`, `glissement_terrain`, `accident_vehicules`, `arbre_ou_poteau_tombe`, `pollution_visible`, `neige_ou_verglas`, chacun avec `confiance` : `forte`, `moyenne`, `faible` |
| `degats_visibles` | `aucun`, `legers`, `importants`, `impossible_a_dire` |
| `passage` | `libre`, `gene`, `coupe`, `non_visible` |
| `personnes_visibles`, `personnes_en_danger` | `oui`, `non`, `incertain` |
| `qualite` | `bonne`, `faible`, `inexploitable` |
| `hors_sujet` | vrai si la photo ne montre aucune situation de risque |
| `description` | une phrase courte, seulement ce qui est visible |

Les consignes données au modèle (`ai-service/app/vision/consignes.py`) traitent les pièges : feu de cuisine,
barbecue, coucher de soleil, brouillard, route en travaux.

### Croisement avec l'application (sans IA)

Règles simples et testées (`backend/app/modules/analyse_photo/croisement.py`, tables dans `referentiels.py`) :

- **accord ou écart** avec le type choisi par le citoyen (« le citoyen signale une inondation, la photo montre un
  feu ») ;
- **cause probable** : plan déclenché, ou signalements proches et récents du même territoire. Exemple : route
  effondrée et plan C1 en cours → « cause probable : séisme, à vérifier ». Sans élément → « cause inconnue ». La cause
  est **toujours** affichée « à vérifier » : une photo montre une route effondrée, pas pourquoi ;
- un exercice et une situation réelle ne sont jamais mélangés.

Délais, distance et tables de correspondance sont des **choix de l'application**, pas un texte des autorités.

## 2. Limites (règles de la suite 5)

1. **Aucun effet automatique.** L'analyse ne confirme, ne rejette, ne classe, ne route et ne retarde jamais un
   signalement ; elle ne change ni son type ni sa gravité. « Rien de visible » ne rend jamais un signalement moins
   visible ni moins urgent. Les boutons Confirmer et Rejeter restent utilisables pendant l'analyse et ne sont jamais
   pré-remplis.
2. **Le signalement part tout de suite.** IA éteinte, lente ou en erreur : le signalement marche exactement comme
   avant.
3. **Tout reste sur nos serveurs.** Modèle local par Ollama ; aucune photo n'est envoyée à un service extérieur.
4. **Pas d'identification** : pas de reconnaissance de visage, pas de lecture de plaque, ni âge, ni origine, ni
   sexe. Seulement « des personnes sont-elles visibles » et « semblent-elles en danger ».
5. **Texte écrit dans la photo = donnée**, jamais une consigne pour le modèle (testé avec « ignore tes consignes »).
6. **Aucune annonce d'authenticité** : on ne dit jamais qu'une photo est « vraie », « fausse » ou « générée par IA ».
7. Un modèle de 4 milliards de paramètres se trompe : il peut voir un feu dans un coucher de soleil ou manquer un
   bâtiment fissuré. Tant que la mesure (section 6) n'a pas été faite sur le PC du chef de projet, **aucun chiffre de
   précision n'est connu**.
8. La description écrite par le modèle est en français ; elle n'est pas traduite automatiquement en arabe. Tous les
   autres textes de l'écran sont en français et en arabe.

## 3. Droits et loi 25-11

- **Lecture** : les comptes qui peuvent déjà lire la photo (PCO alertés : module 1, puis les autres modules après
  confirmation), **sauf le citoyen**. 404 pour les autres, et pour tous quand le réglage est désactivé.
- **Relance et avis** : PCO de la Protection civile (module 1) du territoire du signalement.
- **Statistiques des avis** : administrateur (403 pour les autres).
- **Avis de la Protection civile** : « juste », « en partie juste » ou « fausse », avec un motif choisi dans une liste
  et une précision facultative (dictée). Ces avis servent à mesurer l'IA sur des cas réels.
- **Journal** : analyse faite, échec final, relance, avis.
- **Effacement** : l'analyse et l'avis sont effacés en même temps que la photo (purge, effacement demandé,
  `backend/scripts/vider_activite.py`).
- **Export des données du citoyen** : contient l'analyse de ses photos (sans la précision écrite par le PCO ni son
  identité).
- **Information** : phrase sur la page du signalement du citoyen et paragraphe de la notice de confidentialité, quand
  le réglage est actif.

### Fiche du traitement

L'application n'a pas de page « registre des traitements » (point à faire valider, rapport de la tâche 33). Fiche à
reporter dans le registre de l'organisme :

| | |
|---|---|
| Traitement | Description automatique des photos des signalements par un modèle de vision local |
| Finalité | Aider la Protection civile à vérifier un signalement ; mesurer la qualité de cette aide |
| Données | Photo du signalement (réduite, sans métadonnées), description produite, avis du PCO |
| Personnes concernées | Citoyens auteurs d'un signalement avec photo ; personnes visibles sur la photo (non identifiées) |
| Destinataires | PCO alertés (module 1, puis autres modules après confirmation) ; aucun destinataire extérieur |
| Lieu | Serveurs de l'application (Ollama local) |
| Durée | Celle de la photo du signalement (effacées ensemble) |
| Décision automatisée | Aucune : la Protection civile décide |

## 4. Réglages

Serveur de l'application (`backend/.env`) :

| Réglage | Défaut | Rôle |
|---|---|---|
| `ANALYSE_PHOTO_ACTIVE` | `false` | **Désactivé par défaut** : aucun appel, aucun affichage |
| `ANALYSE_PHOTO_URL` | vide | Adresse de la route ; vide : `AI_SERVICE_URL` + `/vision/analyser` |
| `ANALYSE_PHOTO_TIMEOUT_SECONDES` | 150 | Délai d'un appel au service IA |
| `ANALYSE_PHOTO_ESSAIS_MAX` | 3 | Essais au plus |
| `ANALYSE_PHOTO_DELAIS_ESSAIS_SECONDES` | `[60, 300]` | Attente avant le 2e puis le 3e essai |
| `ANALYSE_PHOTO_INTERVALLE_SECONDES` | 15 | Fréquence de la tâche de fond |
| `ANALYSE_PHOTO_CAUSE_DELAI_HEURES` | 24 | Fenêtre des plans et signalements pris pour la cause probable |
| `ANALYSE_PHOTO_CAUSE_DISTANCE_KM` | 10 | Distance des signalements proches |

Service IA (`ai-service`, environnement) :

| Réglage | Défaut | Rôle |
|---|---|---|
| `OLLAMA_HOST` | `http://localhost:11434` | Ollama local (doit rester sur nos serveurs) |
| `VISION_MODEL` | `qwen3-vl:4b-instruct` | Modèle de vision |
| `VISION_TIMEOUT` | 120 | Délai d'une analyse (s) |
| `VISION_KEEP_ALIVE` | `30s` | Court : la carte de 6 Go sert aussi au modèle de texte |
| `VISION_ATTENTE` | = `VISION_TIMEOUT` | Attente quand une autre analyse est en cours |
| `VISION_COTE_MAX` | 1024 | Plus grand côté envoyé au modèle |
| `VISION_TAILLE_MAX_MO` | 10 | Taille maximale reçue |

## 5. Installation du modèle

Le service IA de l'équipe n'est pas dans ce dépôt : les fichiers `ai-service/app/vision/`,
`ai-service/app/api/vision.py`, `ai-service/tests/test_vision*.py`, `ai-service/eval/vision/` et
`ai-service/requirements-vision.txt` s'y ajoutent sans rien remplacer.

1. Copier ces fichiers dans le service IA, ajouter les paquets de `requirements-vision.txt` à son
   `requirements.txt`, et brancher la route dans `app/main.py` :
   ```python
   from app.api.vision import router as vision_router
   app.include_router(vision_router)
   ```
2. Ollama **0.12.7 ou plus récent** (exigé par `qwen3-vl`). Télécharger le modèle :
   ```bash
   ollama pull qwen3-vl:4b-instruct      # environ 3,3 Go
   ollama pull qwen2.5vl:7b              # seulement pour la comparaison, environ 6 Go
   ```
   Avec Docker : `docker compose --profile ia up -d ollama` puis
   `docker compose exec ollama ollama pull qwen3-vl:4b-instruct`.
3. Une seule analyse à la fois : le service le garantit ; régler aussi `OLLAMA_NUM_PARALLEL=1` sur Ollama si la carte
   est partagée avec le modèle de texte.
4. Carte de 6 Go : `qwen3-vl:4b-instruct` tient avec `VISION_KEEP_ALIVE` court. `qwen2.5vl:7b` (6 Go) risque de ne
   pas tenir entièrement sur la carte : Ollama en met alors une partie sur le processeur, beaucoup plus lent. À
   mesurer (section 6) avant tout choix.
5. Côté application : `ANALYSE_PHOTO_ACTIVE=true` dans `backend/.env`, puis redémarrer le serveur et le worker.

## 6. Mesurer avant de faire confiance

Rien n'est entraîné dans cette suite (l'entraînement se fera plus tard sur le serveur de l'université). La mesure
sert à décider si l'aide est utile et quel modèle garder.

### Ce qui est mesuré

`ai-service/eval/vision/evaluer.py` envoie chaque image à la route `POST /vision/analyser` et écrit `rapport.md` et
`rapport.json` :

- **catastrophes manquées** (le plus grave) : photo d'une catastrophe vue comme « rien » (aucun élément ou hors
  sujet) ;
- **fausses alertes** : photo sans catastrophe où le modèle voit au moins un élément (et combien avec une confiance
  moyenne ou forte) ;
- précision et rappel **par élément** (seulement sur les images étiquetées à la main) et **par type de MEDIC** ;
- dégâts de MEDIC comparés à `degats_visibles` ; passage et personnes en danger quand ils sont étiquetés ;
- **temps par photo** (modèle seul, et avec l'envoi) : moyenne, médiane, p95, maximum ;
- erreurs (illisible, trop lent, modèle absent…).

Reprise possible après une coupure : chaque réponse est écrite tout de suite dans `resultats-<modèle>.jsonl` ; en
relançant la même commande, les images déjà faites ne sont pas renvoyées (`--reessayer-erreurs` renvoie celles en
erreur passagère). Plusieurs `--modele` comparent les modèles l'un après l'autre (le modèle est déchargé de la carte
entre deux passages).

### Jeu d'images : MEDIC

MEDIC (Alam et al., CrisisNLP, QCRI, https://crisisnlp.qcri.org/medic/) : environ 71 000 images de réseaux sociaux
avec un type de catastrophe (séisme, feu, inondation, ouragan, glissement de terrain, pas de catastrophe, autre) et un
niveau de dégâts (peu ou pas, moyens, graves).

**Licence.** Le fichier `LICENSE_CC_BY_NC_SA_4.0.txt` du dépôt `github.com/firojalam/medic` est le texte de la
licence *Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International* (vérifié le 2026-12-15). Sa
section 1(k) définit « NonCommercial » comme « not primarily intended for or directed towards commercial advantage
or monetary compensation ». Le site indique un usage pour la recherche non commerciale. Conséquences pour CADM :

- **aucune image de MEDIC dans le dépôt** (règles du `.gitignore` et tests) ; le script refuse d'écrire dans un
  dossier suivi par git ;
- la mesure se fait sur le PC du chef de projet, dans le cadre universitaire ;
- citer MEDIC dans le rapport de mesure ; ne pas redistribuer les images ;
- si CADM devenait un produit commercial, MEDIC ne pourrait plus servir sans l'accord de ses auteurs (à faire
  valider).

`ai-service/eval/vision/preparer_medic.py` tire un échantillon reproductible (graine fixe) de la partie `test` :
50 images par type sur 6 types (« autre catastrophe » est écarté), soit 300 images, et écrit `etiquettes.csv`.

**Ce que MEDIC ne permet pas de mesurer** (à étiqueter à la main, le script écrit aussi
`A_ETIQUETER_A_LA_MAIN.md`) : les éléments précis d'une image (MEDIC ne donne qu'un type), le **passage** (route
coupée, gênée, libre), les personnes en danger, les éléments absents de MEDIC (`route_effondree`, `route_bloquee`,
`pont_endommage`, `accident_vehicules`, `arbre_ou_poteau_tombe`, `pollution_visible`, `neige_ou_verglas`), les
pièges (barbecue, coucher de soleil, brouillard, travaux). Les ouragans sont rares en Algérie, et des images de
réseaux sociaux ressemblent peu aux photos prises sur place par un citoyen. Le fichier
`ai-service/eval/vision/etiquettes_exemple.csv` montre comment étiqueter à la main (sans image).

### Format du fichier d'étiquettes

Colonnes : `image`, `source`, `catastrophe` (`oui`/`non`), `type_medic`, `degats_medic`, `elements` (codes séparés
par `;`), `elements_etiquetes` (`tous`, une liste, ou vide), `passage`, `personnes_en_danger` (`oui`/`non`),
`remarque`. Une valeur hors liste arrête la lecture. Détail dans `ai-service/eval/vision/mesures.py`.

### Commandes (PC du chef de projet)

Depuis le dossier `ai-service/` du service IA complet, avec Ollama lancé sur le PC :

```bash
python -m venv .venv-eval && . .venv-eval/bin/activate
pip install -r requirements-vision.txt fastapi "pydantic>=2"
ollama pull qwen3-vl:4b-instruct && ollama pull qwen2.5vl:7b

mkdir -p ~/cadm-eval && cd ~/cadm-eval
curl -LO https://crisisnlp.qcri.org/data/medic/MEDIC.tar.gz    # environ 11 Go
tar xzf MEDIC.tar.gz                                             # donne ~/cadm-eval/MEDIC/
cd -

python eval/vision/preparer_medic.py --medic ~/cadm-eval/MEDIC --sortie ~/cadm-eval/medic
OLLAMA_HOST=http://localhost:11434 python eval/vision/evaluer.py \
  --images ~/cadm-eval/medic/images --etiquettes ~/cadm-eval/medic/etiquettes.csv \
  --sortie ~/cadm-eval/resultats --modele qwen3-vl:4b-instruct --modele qwen2.5vl:7b
```

Si le dossier décompressé ne s'appelle pas `MEDIC`, passer à `--medic` le dossier qui contient `MEDIC_test.tsv`.
En cas de coupure, relancer la même commande `evaluer.py`. Pour essayer le script sans carte graphique :
`--faux-modele` (ses chiffres **ne mesurent rien**, le rapport le dit). Pour passer par un service déjà lancé :
`--url http://localhost:8004/vision/analyser --modele <nom du modèle du service>`.

Les rapports (`rapport.md`, `rapport.json`) et les résultats restent sur le PC ; seuls les chiffres choisis, avec la
date, le modèle et le jeu d'images, peuvent être recopiés dans un rapport du projet.
