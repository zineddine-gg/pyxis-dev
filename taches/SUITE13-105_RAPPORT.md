# Tâche 105 : intégration de la suite 13 (tâches 98 à 104)

Branche `suite13-105-integration`, partie de `main` (`0d01fb1`). `main` n'est pas touché, rien n'y est fusionné.

## Résultat

Les sept tâches sont réunies et marchent ensemble : sur 832 tests choisis, 830 réussis,
0 échec restant et 2 sautés d'office.

| Tâche | Branche | Ce que ça apporte | Tests de la branche |
|---|---|---|---|
| 98 | `suite13-98-pdf-arabe` | l'arabe saisi est lisible dans les PDF du serveur | 158 réussis |
| 99 | `suite13-99-canevas-wilaya` | textes du canevas propres à la wilaya et à la commune | 100 réussis |
| 100 | `suite13-100-plan-pret` | carte, historique et synthèse exigés avant de soumettre ; délibération obligatoire | 279 réussis |
| 101 | `suite13-101-photos-sans-position` | photos rangées sans position GPS ni données du téléphone | 240 réussis |
| 102 | `suite13-102-exercices` | rapport de chaque exercice, motif d'interruption, rappel annuel | 191 réussis |
| 103 | `suite13-103-rapport-destinataire` | rapport de levée : destinataire prévenu, ou « à transmettre » avec sa date | 176 réussis |
| 104 | `suite13-104-releve-mesures` | les quatre mesures de relèvement affichées, module désigné par l'autorité | 117 réussis |

## Vérifications sur la branche réunie

- `compileall` : rien à signaler.
- `tsc` : propre. `lint` : les 3 avertissements qui étaient déjà là. `build` : réussi.
- Tests ciblés, en trois lancements de moins de 300 (276, 276 et 280) : au premier passage, 826 réussis, 4 échecs et 2
  sautés. Les 4 échecs venaient de la suite 13. Ils sont corrigés dans leur branche, et leurs fichiers relancés passent :
  - un contrôle des messages en arabe prenait un texte du PDF pour un message du serveur (98) ;
  - les scripts de `tests-ecran/` ne remplissaient ni la synthèse ni l'historique du plan (100, deux tests) ;
  - le faux modèle de vision lisait un texte caché dans l'image, que le serveur retire maintenant (101).
- Feuilles A4 de la synthèse des risques dessinées en français et en arabe : aucune ne déborde.
- Pas fait : essai dans un vrai navigateur, et toute la suite de tests (ta règle : seulement les tests touchés).

## À faire avant de redémarrer (PC et station)

`backend/requirements.txt` change : `fpdf2>=2.8.8` et `uharfbuzz>=0.50` (nouveau, lettres arabes liées dans les PDF). Il faut
réinstaller les dépendances du serveur, sinon ses PDF échouent (il peut même ne pas démarrer).
Les nouvelles colonnes et tables se créent au démarrage.

## Pour la fusion avec le travail de Claude Code

**Aucun des fichiers réservés n'est modifié** : `seed.py`, `evacuations/`, `outils_metier/`, `postes_commandement/`,
`notifications/service.py`, `plans/`, `risques/interdiction.py`, `donnees_personnelles/purge.py`, `redaction/router.py`.

**Fichiers partagés modifiés, où un conflit est possible :**

- Serveur : `app/main.py` (deux routeurs), `app/tasks.py`, `app/core/database.py` (colonnes ajoutées),
  `app/core/messages_ar.py` (à la fin), `app/core/access/permissions.py`, `requirements.txt`.
- Rédaction du plan : `redaction/controles.py`, `export.py`, `models.py`, `scans.py`, `service.py`.
- Rapports, relèvement, exercices : `rapports/` et `releve/` (`models.py`, `router.py`, `service.py`), `rapports/pdf.py`,
  `exercices/` (`bilan.py`, `models.py`, `router.py`, `schemas.py`, `service.py`). Aussi `signalements/storage.py`.
- Écran, textes : `application/i18n/index.ts` (à la fin), `traductions.ts`, `suite7.ts`.
- Écran, données : `application/` (`sprint3.ts`, `exercices.ts`, `notifications.ts`, `cachets.ts`),
  `data/` (`sprint3Api.ts`, `exercicesApi.ts`), `domain/` (`canevas.json`, `canevas.ts`, `canevasPagination.ts`,
  `exercices.ts`, `redaction.ts`, `saisie.ts`).
- Écran, pages : `CanevasFeuilles.tsx`, `ConsultationPlanPage.tsx`, `consultation.css`, `RedactionPage.tsx`,
  `RapportsPage.tsx`, `ExercicesPage.tsx`, `releve.tsx`.
- Tests et documentation : `tests/conftest.py`, `commission.py`, `plan_orsec_l5.py`, `rendre_feuilles.mjs`,
  `test_suite3_securite.py`, `test_sprint3.py`, `test_plan_citoyen_l5.py`, `scripts/plan_serveur.py`,
  `docs-technique/LOTS_L1_L6.md`, `tests-ecran/` (`theme5_plan_orsec.py`, `faux_modele_vision.py`, `images_essai.py`,
  `consignes_9.txt`).

Dans `messages_ar.py` et `index.ts`, un conflit se règle en gardant les lignes des deux côtés.

**Trois choses à dire à Claude Code :**

1. Dans `plans/main_courante.py` (liste `TITRES`), ajouter :
   `"RELEVE_MODULE_DESIGNE": ("module", "Module chargé d'une mesure de relèvement")`.
2. Ses tests qui soumettent ou approuvent un plan doivent d'abord le préparer (zone, historique, synthèse, scan de la
   délibération) : l'aide est la fonction `rendre_pret` de `tests/plan_orsec_l5.py`.
3. Dans ses PDF, écrire les textes saisis avec `texte_pdf`. `latin1` marche encore, c'est maintenant le même.

## Points à décider

Les plus importants. Les autres sont dans le rapport de chaque tâche.

1. **Photos déjà reçues (101)** : elles gardent leur position cachée. Un petit script, lancé une fois, peut les nettoyer.
2. **Plans soumis avant la mise à jour (100)** : s'il manque la carte, l'historique, la synthèse ou la délibération,
   l'autorité doit les renvoyer au SG. Un plan déjà approuvé n'est pas bloqué.
3. **Cas de déclenchement communal (99)** : le canevas en donne cinq, l'article 35 du décret trois. J'ai gardé les cinq.
4. **Titre arabe de la loi 24-04 (99)** : pris à la Radio algérienne, à comparer au Journal officiel en arabe.
5. **Exercice annuel (102)** : l'exercice de la wilaya ne compte pas pour ses communes ; un exercice annulé ou interrompu ne
   compte pas.
6. **Synthèse jointe en PDF (100)** : elle ne s'imprime pas dans le plan, il faut l'imprimer à part. Une image s'imprime.
7. **Représentant (103)** : pendant sa délégation, il lit tous les rapports de l'autorité, même les anciens.
