# Installer CADM sur un poste neuf avec Docker

Une commande lance tout : la base, l'API, le site, les comptes et les plans ORSEC de départ, et l'IA (assistant,
analyse des photos, conseiller, proposition de moyens, zone d'évacuation, scénarios, dictée).
Rien d'autre à installer que Docker (et, s'il y a une carte NVIDIA, son outil pour Docker).

| Il faut | Pourquoi |
|---|---|
| Linux (Ubuntu 22.04 ou plus) ou Windows 10/11 avec WSL 2 | Docker |
| 16 Go de mémoire (32 Go avec les gros modèles sur processeur) | l'IA |
| 40 Go de disque libre | images (~8 Go) + modèles d'IA (~15 Go avec ceux du serveur de la faculté) |
| Internet au premier lancement | images et modèles ; ensuite CADM marche sans Internet |
| Carte NVIDIA (facultatif) | l'IA va 10 à 20 fois plus vite ; sans carte, elle tourne sur le processeur |

## 1. Installer Docker (une seule fois)

**Ubuntu**

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker "$USER"     # puis se déconnecter et se reconnecter
docker run --rm hello-world         # « Hello from Docker! » attendu
```

**Windows** : installer Docker Desktop (https://docs.docker.com/desktop/setup/install/windows-install/), cocher
« WSL 2 », redémarrer. Ensuite, tout se tape dans le terminal **Ubuntu** de WSL (Microsoft Store : « Ubuntu »).

**Carte NVIDIA (Linux, facultatif)** : pilote NVIDIA installé (`nvidia-smi` répond), puis le « NVIDIA Container
Toolkit » (https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html), puis :

```bash
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
docker run --rm --gpus all ubuntu nvidia-smi     # la carte doit s'afficher
```

Sous Windows, Docker Desktop donne la carte tout seul si le pilote NVIDIA est à jour.

## 2. Récupérer CADM

```bash
git clone https://github.com/zineddine-gg/pyxis-dev.git cadm
cd cadm
git checkout suite12-94-docker
```

## 3. Lancer (une commande)

```bash
./cadm-docker.sh
```

Au premier lancement, le script :
1. crée `.env` à partir de `.env.example`, avec une clé des jetons et un mot de passe de base tirés au hasard ;
2. demande deux mots de passe (10 caractères au moins, sans espace) : celui de l'administrateur (`admin@cadm.dz`) et
   celui, commun, des comptes fictifs (wali, P/APC, directeurs de modules…) ;
3. regarde si Docker voit une carte NVIDIA, et y met l'IA si oui ;
4. construit et démarre tout, attend que le site réponde, puis affiche son adresse.

Compter 5 à 15 minutes pour les images, plus le temps de télécharger les modèles d'IA (en arrière-plan : le site
marche avant). Le lancement peut rester quelques minutes sur « modele-textes » : c'est le modèle de recherche dans
les textes de loi qui arrive.

## 4. Vérifier

```bash
./cadm-docker.sh etat                        # tout « running » ou « Exited (0) » ; liste des modèles d'IA
docker compose logs -f modeles               # suivre le téléchargement des modèles (Ctrl+C pour sortir)
```

À l'écran, `http://localhost:8090` (depuis un autre poste : `http://ADRESSE-DE-LA-MACHINE:8090`) :
1. connexion `admin@cadm.dz` avec son mot de passe ;
2. les autres comptes sont dans `comptes/comptes_serveur.csv` (adresse, rôle, module ; mot de passe commun) ;
3. assistant CADM IA : « Qui désigne les responsables des modules ? » → décret 19-59, art. 43 ;
4. signalement avec photo d'un compte citoyen → type proposé d'après la photo (la 1re analyse est lente).

Les plans ORSEC S2 2026 de la commune d'El Kseur et de la wilaya de Béjaïa sont déjà « en vigueur ».

## 5. Choisir les modèles d'IA selon la machine

Dans `.env`, avant le premier lancement (sinon : changer, puis relancer `./cadm-docker.sh`) :

| Machine | Lignes à mettre dans `.env` | À télécharger |
|---|---|---|
| Carte de 24 Go (serveur de la faculté) | `LLM_MODEL=qwen2.5:14b`, `CONSEIL_MODEL=qwen2.5:14b`, `VISION_MODEL=qwen3-vl:8b-instruct` (par défaut) | ~15 Go |
| Carte de 8 à 12 Go, ou PC puissant | `qwen2.5:7b`, `qwen2.5:7b`, `qwen3-vl:4b-instruct` | ~8 Go |
| PC sans carte | `qwen2.5:3b`, `qwen2.5:3b`, `qwen3-vl:4b-instruct` | ~6 Go |
| Sans IA du tout | `COMPOSE_PROFILES=` (vide) | rien |

Sans IA, CADM marche : les règles prennent le relais, marquées « sans IA ».

## 6. Au quotidien

| Pour | Commande |
|---|---|
| Arrêter (les données restent) | `./cadm-docker.sh arreter` |
| Relancer | `./cadm-docker.sh` |
| Mettre à jour | `git pull`, puis `./cadm-docker.sh` |
| Voir les messages | `./cadm-docker.sh journaux` |
| Sauvegarder | `docker compose --profile outils run --rm sauvegarde sauvegarder` (dans `sauvegardes/`) |
| Tout effacer et repartir de zéro | `docker compose down -v` (**efface la base, les photos et les modèles**) |

## 7. Si quelque chose casse

- **« Le port 8090 est déjà pris »** : mettre `CADM_PORT=8095` (par exemple) dans `.env`, relancer. Sur le serveur
  de la faculté, ne jamais prendre 5173, 8080, 8000, 3306 (équipe 01).
- **« ÉCHEC : modèle … non téléchargé »** : Internet coupé ou trop lent. Relancer `./cadm-docker.sh` reprend là où
  ça s'est arrêté. Le reste de CADM marche en attendant.
- **« Carte NVIDIA présente, mais Docker ne la voit pas »** : installer le NVIDIA Container Toolkit (étape 1).
- **« permission denied » sur Docker** : le compte n'est pas dans le groupe `docker` (étape 1, puis se reconnecter).
  Sur un compte sans droits d'administration (comme « iot » sur la station de la faculté), l'administrateur doit
  installer Docker et ajouter le compte au groupe.
- **Le site affiche une erreur** : `docker compose logs --tail 50 backend site`.
- **Comptes non créés** : `cat comptes/etat_donnees.txt` dit pourquoi ; après correction de `.env` :
  `docker compose run --rm donnees`.

## Ce qui est ouvert sur le réseau

Seul le site (port `CADM_PORT`, 8090) est publié. La base, l'API, Ollama et le service d'IA ne sont joignables
que par les conteneurs entre eux. Les secrets sont dans `.env` (lisible par son seul propriétaire, jamais dans git).
Pour servir CADM en HTTPS, mettre un nginx ou Caddy devant le port 8090 (voir `deploiement/outils/Caddyfile.modele`)
et `HSTS=true` dans `.env`.
