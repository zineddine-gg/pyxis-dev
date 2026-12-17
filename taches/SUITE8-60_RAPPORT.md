# Suite 8, tâche 60 : intégration (installation sur le serveur de la faculté)

Branche `suite8-60-integration`, partie de `main` (`f8a77f2`) par les branches des tâches, chacune posée sur la
précédente : `suite8-56-donnees` → `suite8-57-plan-s2-2026` → `suite8-58-kit-serveur` → `suite8-59-modeles` →
`suite8-60-integration`. `main` n'est pas touché.

## Ce qui est prêt

| Tâche | Livré | Rapport |
|---|---|---|
| 56 | `backend/scripts/donnees_serveur.py` : base propre, 216 comptes fictifs, 208 désignations faites par la bonne autorité, 72 lignes de moyens, aucune activité ; `--verifier` ; `comptes_serveur.csv` sans mot de passe, hors du dépôt | `SUITE8-56_RAPPORT.md` |
| 57 | `backend/scripts/plan_serveur.py` : plans ORSEC S2 2026 d'El Kseur et de la wilaya de Béjaïa portés jusqu'à « en vigueur » par les vrais services ; cachets et signatures fictifs barrés « SPÉCIMEN » ; page des actes signés dans le PDF ; secrétariat du plan de wilaya | `SUITE8-57_RAPPORT.md` |
| 58 | Guide `docs-projet/INSTALLATION_SERVEUR_FAC.md`, `backend/.env.serveur.example` sans secret, `deploiement/` (systemd, nginx, sauvegarde de nuit), `backend/scripts/verifier_serveur.py` | `SUITE8-58_RAPPORT.md` |
| 59 | Tableau « PC 6 Go / serveur 24 Go », `DICTEE_TYPE_CALCUL_GPU` et `TRADUCTION_MATERIEL`, Whisper large-v3 et NLLB 1.3B/3.3B dans les scripts, `backend/scripts/mesurer_modeles.py`, correctif du service IA à reporter (`taches/patch_modeles_serveur.md`, non appliqué) | `SUITE8-59_RAPPORT.md` |

## CI

- `.github/workflows/ci.yml` : branches `suite8-*` ajoutées (la CI ne les surveillait pas).
- Nouveau job **`serveur-fac`** : copie `.env.serveur.example` (base SQLite neuve, clé et mots de passe tirés au hasard
  dans le job), lance `donnees_serveur.py`, `plan_serveur.py`, un deuxième passage des deux, `--verifier`, puis
  `verifier_serveur.py` (« Conforme »), et contrôle que le fichier des comptes ne contient pas le mot de passe.
- Les tests des tâches 56 à 59 tournent aussi dans le job `backend`.

La CI de GitHub ne démarre toujours pas (paiement du compte bloqué depuis la branche 45). Rejoué ici à la place :

| Contrôle | Résultat |
|---|---|
| Job `serveur-fac` (mêmes commandes, base neuve) | sans erreur, « Conforme » (1 min 50) |
| Tests du serveur (`pytest -n 3`) | 1450 réussis, 7 ignorés, 0 échec (17 min 34) |
| Écran : `tsc`, `npm run lint`, `npm run build` | sans erreur (2 anciens avertissements d'`AssistantPage.tsx`) |
| `ai-service` : `pytest tests` | 167 réussis |

## Sur le serveur, dans l'ordre

Détail de chaque commande dans `docs-projet/INSTALLATION_SERVEUR_FAC.md`.

1. Installer Python 3.12, Node 22 ou plus, git, nginx, PostgreSQL 16 ; pilote NVIDIA, CUDA 12 et cuDNN 9 pour la carte.
2. Créer l'utilisateur `cadm` et les dossiers `/opt/cadm`, `/var/lib/cadm/uploads`, `/var/log/cadm/acces`,
   `/var/backups/cadm`.
3. Cloner le dépôt privé dans `/opt/cadm` (clé de déploiement en lecture seule, ou jeton), puis
   `git checkout suite8-60-integration` (ou `main` une fois fusionnée).
4. `backend/.venv` et `pip install -r requirements.txt` (plus `requirements-dictee*.txt` pour la dictée).
5. `cp .env.serveur.example .env`, `chmod 600 .env`, remplir la clé (commande donnée), la base, `CORS_ORIGINS`,
   `SEED_ADMIN_PASSWORD`, `DONNEES_MOT_DE_PASSE`.
6. `createuser` et `createdb cadm`.
7. `donnees_serveur.py`, puis `plan_serveur.py`, puis `donnees_serveur.py --verifier`, puis `verifier_serveur.py`.
8. Écran : `npm ci`, `npm run build` (sans `VITE_DEMO_PASSWORD` ni `VITE_ADMIN_PASSWORD`), nginx avec
   `deploiement/nginx-cadm.conf`, certificat HTTPS de la faculté.
9. API : `deploiement/cadm-api.service` dans systemd.
10. Sauvegarde : ligne cron de `deploiement/sauvegarde-cadm.sh`, et copie de `/var/backups/cadm` hors du serveur.
11. IA (facultatif) : Ollama, service IA de l'équipe sur `127.0.0.1:8004`, modèles choisis dans le tableau du § 7,
    mesure avec `mesurer_modeles.py`, puis les `*_ACTIVE=true` qui marchent et `verifier_serveur.py`.
12. Chaque titulaire change son mot de passe de départ dans « Mon profil » ; retirer `DONNEES_MOT_DE_PASSE` de `.env`.

## Points à faire valider (rassemblés des tâches 56 à 59)

1. **Comptes absents par choix** (tâche 56) : ni ministre, ni walis voisins, ni équipe de la commune de Béjaïa, ni
   cellule de veille. Les écrans qui les attendent n'ont personne pour lire ou répondre.
2. **Secrétariat du plan de wilaya** (tâche 57) : signé par le directeur de la Protection civile de la wilaya après le
   wali. Le dossier réel ne montre que la case communale.
3. **Missions de relèvement et moyens ajoutés** (tâche 57) : choix du jeu de données, génériques et fictifs.
4. **Cachets du plan S2 2026** (tâches 57 et 58) : le plan garde les images « SPÉCIMEN » ; les vrais cachets servent
   aux actes suivants. Remplacer ceux d'un plan déjà en vigueur n'est pas prévu.
5. **Installation après le 31/12/2026** (tâche 57) : le semestre en cours devient S1 2027 et le script ferait ce plan-là.
6. **Mots de passe de départ** (tâche 58) : les mêmes pour tous ; le changement n'est pas imposé par l'application.
7. **Emplacements et HTTPS** (tâche 58) : choix de l'application, à adapter au service informatique de la faculté.
8. **Licences des modèles** (tâche 59) : NLLB non commercial (CC-BY-NC 4.0), `qwen2.5:3b` sous licence Qwen.
9. **Mémoire et qualité des modèles** (tâche 59) : rien de mesuré sur la carte de 24 Go ; à mesurer avant de garder.
10. **Service IA de l'équipe** (tâches 58 et 59) : son installation est dans le dépôt de l'équipe ; correctif
    `VISION_NUM_CTX` à reporter si la mesure le justifie.
