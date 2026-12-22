# Une adresse HTTPS pour les trois équipes : installation sur la station

| Adresse | Où ça va |
|---|---|
| `https://41.111.207.117/` | CADM, équipe 2 (port 8090), rien ne change |
| `https://41.111.207.117/equipe1/` | équipe 1 (port 5173) |
| `https://41.111.207.117/equipe3/` | équipe 3 (port 8020) |
| `https://41.111.207.117/equipes/` | page qui mène vers les trois |

Tout se tape sur la station (`ssh iot@41.111.207.117`), une commande à la fois.

## 1. Mettre CADM à jour d'abord
La branche `suite14-106-chemins-equipes` doit être fusionnée dans `main`. Elle contient la page des équipes et la
correction du mode hors ligne : sans elle, la page d'une autre équipe peut remplacer CADM sur un téléphone hors ligne.
```
bash ~/cadm-outils/mettre_a_jour.sh --forcer
```
Vérifier que la page est arrivée :
```
ls ~/cadm/deploiement/equipes/page/index.html
```

## 2. Vérifier l'appli des autres équipes
Leur port répond-il ? Il faut une ligne par port.
```
ss -tln | grep -E ':(5173|8020) '
```
Quels fichiers leur page demande-t-elle ? (5173 pour l'équipe 1, 8020 pour l'équipe 3)
```
curl -s http://localhost:5173/ | grep -oE '(src|href)="[^"]*"'
```
| Ce qui s'affiche | Ce que ça veut dire |
|---|---|
| `./assets/…` ou `assets/…` | Bon pour `handle_path`, rien à changer |
| `/equipe1/assets/…` | Leur appli connaît son préfixe : essayer `handle` (voir plus bas) |
| `/assets/…`, `/src/…`, `/@vite/…` | **Ne marchera pas** : ces adresses arrivent chez CADM. L'équipe doit régler sa base, puis reconstruire |

Avec Vite, l'équipe 1 met `base: '/equipe1/'` dans `vite.config`, et l'équipe 3 `base: '/equipe3/'`. Si elle utilise un
routeur (React Router…), elle lui donne la même base. Ses appels au serveur doivent aussi passer par son chemin :
un appel à `/api/…` arriverait dans l'API de CADM.

**Variante `handle`.** `handle_path` enlève `/equipe1` avant d'envoyer la demande, `handle` le garde. Si l'appli est
servie par Vite avec `base: '/equipe1/'`, il faut `handle`, sinon la page tourne en boucle ou reste blanche :
```
	redir /equipe1 /equipe1/
	handle /equipe1/* {
		reverse_proxy localhost:5173
	}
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
Le mettre en place :
```
cp ~/cadm/deploiement/equipes/Caddyfile ~/Caddyfile
```
Pour la variante `handle`, modifier `~/Caddyfile` avec `nano`, puis refaire `~/bin/caddy validate --config ~/Caddyfile`.

Recharger sans coupure. Si le fichier est refusé, Caddy garde l'ancienne configuration.
```
sudo /home/iot/bin/caddy reload --config /home/iot/Caddyfile
```

## 4. Vérifier
CADM répond toujours : `HTTP/2 200`.
```
curl -sI https://41.111.207.117/ | head -n 1
```
La page des équipes : `<title>Les plateformes des équipes</title>`.
```
curl -s https://41.111.207.117/equipes/ | grep title
```
Le chemin sans barre à la fin : `location: /equipe1/`.
```
curl -sI https://41.111.207.117/equipe1 | grep -i location
```
Puis dans le navigateur : ouvrir `/equipes/`, cliquer sur chaque équipe, se connecter dans chaque appli.

Mode hors ligne, sur un téléphone : ouvrir CADM, ouvrir `/equipe1/`, passer en mode avion, rouvrir CADM. C'est CADM qui
doit s'afficher.

## 5. Revenir en arrière
```
cp ~/Caddyfile.avant ~/Caddyfile
```
```
sudo /home/iot/bin/caddy reload --config /home/iot/Caddyfile
```
CADM n'a pas besoin d'être remis en arrière : sa correction ne gêne pas l'ancienne configuration.
