# Accusés des SMS renvoyés par le téléphone (ZSMS) (branche `suite-sms-accuses`)

Demande de l'utilisateur (17/12/2026) : ne plus dépendre de SMS Gate et utiliser sa propre version, **ZSMS**
(https://github.com/zineddine-gg/zsms, basée sur SMS Gate v1.80.1, Apache 2.0), entièrement locale, avec :
1. aucun appel aux serveurs de SMS Gate ;
2. une file d'attente : les SMS attendent si le téléphone n'a pas de réseau, et partent à un rythme limité ;
3. **l'état de chaque SMS renvoyé à CADM** (parti, reçu, échoué) ;
5. une clé obligatoire plus solide sur l'API locale du téléphone.
(Le point 4, la réception des SMS entrants, n'est pas demandé.)

Les points 1, 2 et 5 sont dans l'application ZSMS (voir son `MODIFICATIONS.md`). Cette branche ne fait que le point 3
côté CADM. Base : `suite-sms-local` (a54627e). Rien n'a été touché à l'IA ni à l'analyse des photos.

## Fait

- **Réglages** (`config.py`, désactivés par défaut) : `SMS_GATE_CLE_SIGNATURE` (clé de signature affichée par
  l'application), `SMS_GATE_URL_RETOUR` (adresse de CADM vue depuis le téléphone), `SMS_GATE_ECART_ACCUSE_SECONDES`
  (300 s par défaut, 30 à 3600). Sans les deux premiers, rien ne change.
- **Inscription** (`passerelle.inscrire_accuses`, appelée par la tâche de fond) : CADM inscrit lui-même son adresse
  auprès du téléphone pour `sms:sent`, `sms:delivered` et `sms:failed` (`POST /webhooks`), une fois par processus,
  et de nouveau au tour suivant tant que le téléphone refuse.
- **Réception** : `POST /api/sms/etat` (`sms/router.py`). Pas de compte CADM : le corps est vérifié par la signature
  du téléphone (`X-Signature` = HMAC-SHA256 de la clé sur le corps suivi de `X-Timestamp`, comparaison à temps
  constant) et l'horodatage doit être à moins de `SMS_GATE_ECART_ACCUSE_SECONDES` de l'heure du serveur. Accusés
  non réglés, corps de plus de 16 Ko, signature absente, fausse ou trop ancienne : 401. Corps illisible : 400.
- **Enregistrement** : nouvelles colonnes `remise`, `remise_le`, `remise_motif` sur `sms_envois` (ajoutées par
  `_ADDED_COLUMNS`, sans migration). L'état n'avance que dans l'ordre (parti, puis reçu ou échoué) : un accusé en
  retard ne fait pas reculer l'état. Journal : `SMS_PARTI`, `SMS_RECU`, `SMS_ECHOUE`, avec l'identifiant du compte et
  l'événement, jamais le numéro ni le texte (loi 18-07, art. 9). Seule la raison d'un échec est gardée, coupée à 200
  caractères.
- **Documentation** : `INSTALLATION.md` § 13 et les deux `.env.example`.

## Tests

`test_suite6_sms.py` : accusés désactivés par défaut, inscription une seule fois, inscription refusée puis
réessayée, parti puis reçu au journal sans numéro, échec avec sa raison, accusé mal signé ou trop ancien refusé,
accusé sans signature refusé, accusé inconnu ou illisible. `test_suite3_securite.py` et `test_comptes_sans_role.py` :
la nouvelle route est vérifiée dans les balayages de sécurité (401 sans signature, même avec un jeton CADM).

La CI GitHub ne démarre plus depuis le 17/12 à 01 h 19 UTC (problème de paiement du compte) : la suite complète a été
lancée sur la machine de travail : 984 tests verts, 25 ignorés, 2 rouges déjà rouges avant cette branche (dictée : la
bibliothèque faster-whisper n'est pas installée sur cette machine).

## Reste à tester avec le téléphone

1. Installer l'APK ZSMS, activer le serveur local, noter l'adresse, l'identifiant et le mot de passe (24 caractères).
2. Dans ZSMS, écran Webhooks : noter la clé de signature.
3. Dans `.env` : `SMS_GATE_*` comme au § 13, plus `SMS_GATE_CLE_SIGNATURE` et `SMS_GATE_URL_RETOUR`.
4. Un vrai SMS de test, seulement avec l'accord de Zineddine : vérifier `SMS_ENVOYE`, puis `SMS_PARTI` et `SMS_RECU`
   dans le journal.
