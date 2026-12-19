# Suite 11, tâche 83 : commune et téléphone obligatoires à l'inscription, côté serveur (point 4)

Branche `suite11-83-inscription`, partie de `suite11-82-zone-rayons`. `main` n'est pas touché.

## Ce qui est fait
- `AuthService.register` : sans téléphone, sans commune, ou avec une commune inconnue, l'inscription est refusée en
  **422**, avec un message en français et en arabe (`detail` et `detail_ar`). Nom, e-mail et mot de passe restaient
  déjà obligatoires (validation du schéma, 422). Les deux cases de la loi 25-11 sont contrôlées avant.
- Les comptes déjà créés ne sont pas touchés : pas de migration, la colonne reste facultative, la connexion et le
  profil d'un ancien compte sans commune marchent comme avant.
- `backend/charge/scenario.py` (essai de charge) : téléphone d'essai ajouté à l'inscription.
- `tests-ecran/` : aucune préparation ne crée de citoyen par l'inscription (rien à changer).

## Tests
- `tests/conftest.py` : `register()` met par défaut la commune « Toudja » (que les tests n'utilisent pas ailleurs) et
  un mobile au bon format ; nouvelle aide `ancien_citoyen_sans_commune()` pour les tests qui veulent un ancien compte.
- Adaptés : `test_auth` (2 tests ajoutés : refus sans commune ou sans téléphone, ancien compte intact),
  `test_users`, `test_suite4_donnees_personnelles`, `test_comptes_sans_role`, `test_suite6_sms`.
- Lancements (ciblés sur les fichiers qui inscrivent des citoyens) :
  - `test_auth`, `test_users`, `test_suite4_donnees_personnelles`, `test_comptes_sans_role`, `test_access` :
    **50 réussis** (après correction du test ajouté).
  - 10 fichiers (`test_traduction`, `test_suite7_cachet_signature`, `test_suite7_type_photo`, `test_suite10_citoyen`,
    `test_kpi_crise`, `test_signalements`, `test_suite5_analyse_photo`, `test_suite3_securite`, `test_designations`,
    `test_notifications_flux`) : **171 réussis, 2 ignorés**.
  - 10 fichiers (`test_pages_legales`, `test_suite8_plan_serveur`, `test_suite4_decisions`, `test_suite4_flux_commun`,
    `test_suite6_sms`, `test_suite7_dossier_approbation`, `test_actions_ia`, `test_oc10_relecture`,
    `test_suite4_securite`, `test_orsec_api`) : **142 réussis, 2 échecs**, corrigés ensuite :
    `test_suite6_sms` (compte sans numéro : numéro retiré après l'inscription) ; `test_pages_legales` (ordre des
    dictionnaires, corrigé sur la branche 82). Relancés : **62 + 10 réussis**.
  - `test_suite2_arabe` : les 3 messages ajoutés sont dans `messages_ar.py` : **12 réussis**.

## Fichiers d'IA modifiés
- Aucun.

## Points à valider
- `PATCH /api/auth/me/commune` accepte toujours une commune vide (un citoyen peut retirer sa commune après coup). Je
  n'y ai pas touché : faut-il l'interdire aussi ?
