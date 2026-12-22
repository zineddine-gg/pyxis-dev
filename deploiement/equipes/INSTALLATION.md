# Une adresse HTTPS par équipe : installation sur la station

| Adresse | Où ça va |
|---|---|
| `https://41.111.207.117/` | CADM, équipe 2 (port 8090), rien ne change |
| `https://41.111.207.117:8444/` | équipe 1 (port 5173) |
| `https://41.111.207.117:8445/` | équipe 3 (port 8020) |
| `https://41.111.207.117/equipe1` | renvoie vers `https://41.111.207.117:8444/` |
| `https://41.111.207.117/equipe3` | renvoie vers `https://41.111.207.117:8445/` |
| `https://41.111.207.117/equipes/` | page qui mène vers les trois |

**Pourquoi un port par équipe :** le navigateur range les connexions par adresse (adresse + port). Avec un port chacune,
aucune appli ne peut lire la connexion d'une autre. Avec des chemins sur la même adresse, elles partageraient tout.

Les équipes 1 et 3 n'ont **rien à changer** dans leur code : leur appli reste servie à la racine, sur leur port.

## 0. Ce que la fac doit faire avant
Rediriger le port public **8444** vers `10.19.0.14:8444` et le port public **8445** vers `10.19.0.14:8445`
(comme pour le 443). Sans cela, `/equipe1` renvoie vers une adresse qui ne répond pas.

Tout le reste se tape sur la station, une commande à la fois.

## 1. Mettre CADM à jour d'abord
La page des équipes et la correction du mode hors ligne arrivent avec la mise à jour de CADM.
```
bash ~/cadm-outils/mettre_a_jour.sh --forcer
```
```
ls ~/cadm/deploiement/equipes/page/index.html
```
Contrôler que la bibliothèque des PDF en arabe est installée (un numéro de version s'affiche, pas une erreur) :
```
cd ~/cadm && backend/.venv/bin/python -c "import uharfbuzz, fpdf; print(fpdf.__version__)"
```
En cas d'erreur : `backend/.venv/bin/pip install -r backend/requirements.txt`, puis `bash ~/cadm-outils/relancer_tout.sh`.

Reprendre les scripts corrigés (la station exécute la copie de `~/cadm-outils`) :
```
cp ~/cadm/deploiement/outils/*.sh ~/cadm-outils/
```
Une seule fois, après une copie du dossier des photos : enlever la position GPS des photos déjà déposées. La première
commande compte seulement ; vérifier que la ligne « Dossier : » montre bien le dossier des photos.
```
cd ~/cadm/backend && .venv/bin/python scripts/nettoyer_photos.py
```
```
cd ~/cadm/backend && .venv/bin/python scripts/nettoyer_photos.py --appliquer
```

## 2. Vérifier les ports
Les applis des équipes répondent (une ligne par port) :
```
ss -tln | grep -E ':(5173|8020) '
```
Les ports 8444 et 8445 sont libres (rien ne doit s'afficher) :
```
ss -tln | grep -E ':(8444|8445) '
```

## 3. Installer le Caddyfile
Garder l'actuel :
```
cp ~/Caddyfile ~/Caddyfile.avant
```
Contrôler le nouveau **avant** de le mettre en place. Il faut « Valid configuration ». Sinon, s'arrêter là.
```
~/bin/caddy validate --config ~/cadm/deploiement/equipes/Caddyfile
```
```
cp ~/cadm/deploiement/equipes/Caddyfile ~/Caddyfile
```
Recharger sans coupure. Si le fichier est refusé, Caddy garde l'ancienne configuration.
```
sudo /home/iot/bin/caddy reload --config /home/iot/Caddyfile
```

## 4. Vérifier
CADM répond toujours : `HTTP/2 200`.
```
curl -sI https://41.111.207.117/ | head -n 1
```
Les équipes 1 et 3 (après l'ouverture des ports par la fac) :
```
curl -sI https://41.111.207.117:8444/ | head -n 1
```
```
curl -sI https://41.111.207.117:8445/ | head -n 1
```
Le chemin renvoie vers le port : `location: https://41.111.207.117:8444/`.
```
curl -sI https://41.111.207.117/equipe1 | grep -i location
```
Puis dans le navigateur : ouvrir `/equipes/`, cliquer sur chaque équipe, se connecter dans chaque appli.

## 5. Revenir en arrière
```
cp ~/Caddyfile.avant ~/Caddyfile
```
```
sudo /home/iot/bin/caddy reload --config /home/iot/Caddyfile
```
CADM n'a pas besoin d'être remis en arrière.

## 5. Après un redémarrage de la station
`relancer_tout.sh` ne relance pas ce Caddy (il ne connaît que `~/caddy/Caddyfile`). Vérifier qu'un service s'en charge :
```
systemctl is-enabled caddy ; systemctl cat caddy | grep ExecStart
```
Il faut « enabled » et une ligne qui cite `/home/iot/Caddyfile`. Sinon, tout le HTTPS reste fermé après un redémarrage :
relancer Caddy à la main, comme il a été lancé la première fois.
