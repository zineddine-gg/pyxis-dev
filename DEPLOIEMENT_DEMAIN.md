# Déploiement complet de CADM sur le serveur de la faculté (21/12)

Tout allumé : application, IA (assistant, photos, conseiller, proposition de moyens, zone d'évacuation, scénarios,
brouillons de rapports), dictée et traduction sur la carte, SMS par le téléphone, HTTPS.
Branche à installer : **`deploiement-2112`** du dépôt `zineddine-gg/pyxis-dev`.
Guide détaillé de base : `docs-projet/INSTALLATION_SERVEUR_FAC.md` ; ports : `DEPLOIEMENT.md`.
Aucun mot de passe dans ce fichier ni dans le dépôt : ils se tapent sur le serveur seulement.

| Service | Port | Écoute | Fichier |
|---|---|---|---|
| Site (nginx) | 443 (https) ou 8090 | réseau | `deploiement/nginx-cadm-https.conf` / `nginx-cadm.conf` |
| API | 8091 | 127.0.0.1 | `deploiement/cadm-api.service` |
| IA | 8004 | 127.0.0.1 | `deploiement/cadm-ia.service` |
| PostgreSQL | 5432 | 127.0.0.1 | bases `cadm` et `cadm_ai` |
| Ollama | 11434 | 127.0.0.1 | déjà sur le serveur |

Ne jamais prendre 5173, 8080, 8000, 3306 (équipe 01). Vérifier avant : `ss -tlnp`.

## 0. Lancer d'abord les longs téléchargements (en parallèle du reste)

```bash
ollama pull qwen2.5:14b            # 9 Go : assistant + conseiller + scénarios
ollama pull qwen3-vl:8b-instruct   # 6,2 Go : analyse des photos
ollama pull bge-m3                 # recherche dans les textes (obligatoire)
nvidia-smi                         # la carte est vue ?
```

Repli si un modèle ne passe pas : `qwen2.5:7b` et `qwen3-vl:4b-instruct` (lignes déjà prêtes, commentées, dans
`ai-service/.env.serveur.example` et `deploiement/reglages-tout-active.env`).

## 1. Utilisateur, dossiers, code

```bash
sudo useradd --system --create-home --shell /bin/bash cadm
sudo mkdir -p /opt/cadm /var/lib/cadm/uploads /var/log/cadm/acces /var/backups/cadm
sudo chown -R cadm:cadm /opt/cadm /var/lib/cadm /var/log/cadm /var/backups/cadm
sudo -iu cadm
git clone https://github.com/zineddine-gg/pyxis-dev.git /opt/cadm     # jeton en lecture seule comme mot de passe
cd /opt/cadm && git checkout deploiement-2112
```

## 2. API (Python 3.12)

```bash
cd /opt/cadm/backend
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt -r requirements-dictee.txt -r requirements-dictee-gpu.txt
cp .env.serveur.example .env && chmod 600 .env
```

Dans `.env` : remplir `DATABASE_URL`, `JWT_SECRET` (`python3 -c "import secrets; print(secrets.token_hex(32))"`),
`SEED_ADMIN_PASSWORD`, `DONNEES_MOT_DE_PASSE` ; puis **coller à la fin tout `deploiement/reglages-tout-active.env`**
(les dernières lignes l'emportent) et remplacer ses `A_REMPLIR` (domaine, IP Tailscale du téléphone, utilisateur et
mot de passe SMS Gate, numéros autorisés au format `+213…`).

## 3. Modèles de dictée et de traduction (dans `backend/modeles`)

Le plus rapide : copier ceux du PC (dossier `backend/modeles` : whisper-base, whisper-small,
whisper-large-v3-turbo, kabyle-nvidia, nllb-200-600m) par Tailscale :
`scp -r modeles/* cadm@IP_TAILSCALE_SERVEUR:/opt/cadm/backend/modeles/`.
Sinon : `.venv/bin/python scripts/telecharger_modele_dictee.py turbo` (puis `base`, `small`) et
`scripts/preparer_modeles_langues.py` (voir son en-tête ; le kabyle demande NeMo, Python 3.11).
Un modèle absent = la fonction est simplement éteinte, l'appli marche.

## 4. Bases et données

```bash
sudo -u postgres createuser --pwprompt cadm
sudo -u postgres createdb --owner cadm cadm
cd /opt/cadm/backend
.venv/bin/python scripts/donnees_serveur.py        # comptes (CSV sans mot de passe dans ~cadm)
.venv/bin/python scripts/plan_serveur.py           # plans ORSEC S2 2026 commune + wilaya en vigueur
.venv/bin/python scripts/donnees_serveur.py --verifier
```

Puis retirer `DONNEES_MOT_DE_PASSE` de `.env`.

## 5. Base de l'IA (pgvector)

```bash
sudo apt install postgresql-16-pgvector
sudo -u postgres createuser --pwprompt cadm_ia
sudo -u postgres createdb --owner cadm_ia cadm_ai
sudo -u postgres psql -d cadm_ai -c "CREATE EXTENSION IF NOT EXISTS vector; CREATE EXTENSION IF NOT EXISTS pg_trgm;"
```

(Les extensions demandent l'administrateur PostgreSQL : c'est pour ça qu'on les crée ici, avant le service.)

## 6. Service d'IA

```bash
cd /opt/cadm/ai-service
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt -r requirements-vision.txt
cp .env.serveur.example .env && chmod 600 .env     # remplir le mot de passe de cadm_ia
mkdir -p uploads
set -a; . ./.env; set +a
.venv/bin/python -m scripts.ingest                  # indexe corpus/ : loi 24-04, décret 19-59, loi 25-11
exit                                                # retour à l'utilisateur qui a sudo
sudo cp /opt/cadm/deploiement/cadm-ia.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now cadm-ia
curl -s http://127.0.0.1:8004/docs >/dev/null && echo IA OK
```

## 7. API en service

```bash
sudo cp /opt/cadm/deploiement/cadm-api.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now cadm-api
journalctl -u cadm-api -f      # au 1er démarrage, le préchauffage de la dictée prend 1 à 2 min
```

## 8. Écran et HTTPS

```bash
sudo -iu cadm
cd /opt/cadm/frontend && npm ci && npm run build      # NE PAS définir VITE_MODE_DEMO ni VITE_*_PASSWORD
exit
```

- **Domaine donné par la faculté** : `deploiement/nginx-cadm-https.conf` (remplacer `DOMAINE`, poser le certificat
  de la faculté ou `sudo certbot --nginx -d DOMAINE`), puis `sudo nginx -t && sudo systemctl reload nginx`.
- **Plan B sans domaine** : `deploiement/nginx-cadm.conf` (port 8090, http) + tunnel HTTPS gratuit :
  `cloudflared tunnel --url http://127.0.0.1:8090` donne une adresse `https://….trycloudflare.com` ; la mettre dans
  `CORS_ORIGINS` puis `sudo systemctl restart cadm-api`. Sans HTTPS : pas d'appli installable, ni micro, ni GPS,
  ni appareil photo sur les téléphones.

## 9. SMS (téléphone joint par Tailscale / Headscale)

1. Le téléphone (SMS Gate, mode « Local Server ») et le serveur sont dans le même tailnet : `tailscale status`.
2. `curl -u UTILISATEUR:MOTDEPASSE http://IP_TAILSCALE_TELEPHONE:8080/` doit répondre (aucun SMS envoyé).
3. `SMS_GATE_URL`, `SMS_GATE_UTILISATEUR`, `SMS_GATE_MOT_DE_PASSE`, `SMS_GATE_NUMEROS` dans `backend/.env`, puis
   `sudo systemctl restart cadm-api`. Seuls les numéros de la liste reçoivent un SMS.

## 10. Vérification, fonction par fonction

```bash
cd /opt/cadm/backend && .venv/bin/python scripts/verifier_serveur.py     # « Conforme. » attendu
nvidia-smi                                                               # modèles chargés
```

À l'écran (`https://DOMAINE`) :
1. Connexion admin, puis « Paramètres » : remplir les champs des pages légales.
2. P/APC d'El Kseur : « Déclencher un plan » (type, gravité, motif, zone proposée par l'IA) → SMS reçu.
3. Citoyen : signalement avec photo → type proposé d'après la photo (1re analyse lente : chargement du modèle).
4. PCO : proposition de moyens ; PCF / autorité : panneau « Conseils de l'IA ».
5. Assistant CADM IA : « Qui désigne les responsables des modules ? » → décret 19-59, art. 43.
6. Dictée (bouton Dicter) en français et en arabe ; traduction.
7. SG : exercice avec scénario de l'IA, puis note à la fin.
8. Téléphone : « Installer l'appli » (HTTPS seulement).

## Si quelque chose casse

- `journalctl -u cadm-api -n 100`, `journalctl -u cadm-ia -n 100`, `ollama ps`.
- Mémoire de la carte pleine : passer aux modèles de repli (7b, vl:4b), `sudo systemctl restart cadm-ia cadm-api`.
- L'IA peut être coupée sans arrêter l'appli : remettre à `false` `ANALYSE_PHOTO_ACTIVE`, `PROPOSITION_IA_ACTIVE`,
  `CONSEIL_IA_ACTIVE`, `ZONE_IA_ACTIVE` (des règles prennent le relais, marquées « sans IA »).
