# Une adresse HTTPS par équipe : la station

**État au 23/12/2026 :** installé sur la station. La fac a ouvert les ports jusqu'à 8447 ; 8448 reste à confirmer.

| Adresse | Où ça va |
|---|---|
| `https://41.111.207.117/` | équipe 2, CADM (port 8090) |
| `https://41.111.207.117:8444/` | équipe 1, Rassadix (port 5173) |
| `https://41.111.207.117:8445/` | équipe 3, Resilia (port 8020) : en panne chez eux le 23/12 |
| `https://41.111.207.117:8446/` | AMAN (port 8001) |
| `https://41.111.207.117:8447/` | ORSEC Platform (port 8081) |
| `https://41.111.207.117:8448/` | équipe 7, Crizia (port 5174) |
| `https://41.111.207.117/equipe1` et `/equipe3` | renvoient vers 8444 et 8445 |
| `https://41.111.207.117/equipes/` | page qui mène vers les six |

**Pourquoi un port par équipe :** le navigateur range les connexions par adresse (adresse + port). Avec un port chacune,
aucune appli ne peut lire la connexion gardée par une autre. Les équipes n'ont rien à changer dans leur code.

Le `Caddyfile` de ce dossier est la copie de `/home/iot/Caddyfile`. **Tout ajout fait sur la station se reporte ici**,
sinon la prochaine copie l'effacerait. Les commandes se tapent sur la station, une à la fois.

## 1. Comparer avant de copier
```
diff -b ~/Caddyfile ~/cadm/deploiement/equipes/Caddyfile
```
Les commentaires différents ne comptent pas. Si la station a une adresse (un bloc `41.111.207.117:PORT { … }`) que ce
dossier n'a pas, s'arrêter et la garder d'abord :
- **adresse publique d'une équipe :** l'ajouter dans le `Caddyfile` de ce dossier ;
- **adresse à ne pas annoncer** (ce dépôt est public) : copier son bloc dans `~/caddy-prive/local.caddy`, que le
  Caddyfile lit tout seul. À faire une seule fois :
```
mkdir -p ~/caddy-prive && nano ~/caddy-prive/local.caddy
```

## 2. Mettre la page en place
```
mkdir -p ~/page-equipes && cp ~/cadm/deploiement/equipes/page/index.html ~/page-equipes/index.html
```
La page change tout de suite, sans recharger Caddy.

## 3. Mettre le Caddyfile en place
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
Ne pas utiliser `caddy start` ni `caddy run` : cela lance un deuxième Caddy à côté du premier.

## 4. Vérifier
```
for p in 443 8444 8445 8446 8447 8448; do echo "$p : $(curl -sko /dev/null -m 8 --connect-to ::127.0.0.1: -w '%{http_code}' https://41.111.207.117:$p/)"; done
```
`200` : le site répond. `502` : Caddy marche, mais l'appli derrière est arrêtée. Un seul Caddy doit tourner :
```
pgrep -a caddy
```
Puis dans le navigateur : ouvrir `/equipes/` et cliquer sur chaque projet.

## 5. Revenir en arrière
```
cp ~/Caddyfile.avant ~/Caddyfile
```
```
sudo /home/iot/bin/caddy reload --config /home/iot/Caddyfile
```

## 6. Ajouter un projet
1. Demander à la fac d'ouvrir un port public de plus vers la station (8449, puis 8450…).
2. Copier un bloc `41.111.207.117:PORT` du `Caddyfile` de ce dossier et changer les deux ports.
3. Ajouter sa ligne dans `page/index.html`, puis refaire les étapes 1 à 4.

## 7. Après un redémarrage de la station
Une ligne `@reboot` du crontab de root relance Caddy avec `/home/iot/Caddyfile`. Ce n'est pas un service système.
```
sudo crontab -l
```
Pas encore essayé avec un vrai redémarrage : ce jour-là, ouvrir https://41.111.207.117 deux minutes après.
