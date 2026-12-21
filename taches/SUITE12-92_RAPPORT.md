# Suite 12, tâche 92 : outils du serveur de la faculté (sans administrateur)

Branche `suite12-92-outils-serveur`, partie de `deploiement-2112`. Rien n'est changé dans le code de l'application :
seulement des fichiers nouveaux dans `deploiement/outils/`, à copier dans `~/cadm-outils` sur la station.

| Fichier | Rôle |
|---|---|
| `changer_mdp_demo.py` | Change d'un coup les mots de passe des comptes `@cadm.dz` (un pour l'administrateur, un commun aux autres), ferme leurs sessions. Les autres comptes ne sont pas touchés. Mots de passe tapés au clavier, jamais écrits. |
| `mettre_a_jour.sh` | Récupère les nouveaux commits de la branche installée, réinstalle ce qui a changé (pip, npm, textes de l'IA), relance. Ne fait rien sans nouveau commit (prévu pour cron). Refuse si des fichiers du code ont été modifiés sur la station. |
| `relancer_tout.sh` | Relance base (5433), IA (8004), API (8091) et site (8090) ; puis Caddy et Headscale s'ils sont installés. Pour `@reboot` et après une mise à jour. |
| `Caddyfile.modele` | HTTPS par Caddy sur 8180/8443 (pas de droits pour 80/443) ; la fac redirige 80 -> 8180 et 443 -> 8443. |
| `headscale-config.modele.yaml` | Configuration du kit Headscale adaptée sans Docker : écoute 127.0.0.1:8085 (8080 est à l'équipe 01), fichiers dans `~/headscale`. |

## Vérifié
- `changer_mdp_demo.py` sur une base SQLite d'essai (schéma de l'application) : administrateur et comptes `@cadm.dz`
  changés, version du jeton augmentée, compte `@gmail.com` inchangé.
- `mettre_a_jour.sh` sur un dépôt d'essai : sans nouveau commit (rien), avec nouveau commit (mise à jour puis relance),
  fichier modifié sur place (refus).

## À valider
1. `relancer_tout.sh`, la tâche cron et l'arrêt de « vite preview » : pas essayés sur la station.
2. `Caddyfile.modele` et `headscale-config.modele.yaml` : pas lancés avec les programmes (à faire avec `caddy validate`
   et `headscale configtest` sur la station).
3. Le client Tailscale de la station demande l'administrateur (ou Docker) : à demander à la fac.
4. Retour des accusés SMS : l'API n'écoute que sur 127.0.0.1, donc `SMS_GATE_URL_RETOUR` passe par le site (8090).
