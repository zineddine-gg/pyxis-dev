# Tâche 61 : pages légales (mentions légales, confidentialité, conditions d'utilisation, cookies)

Branche `suite8-61-pages-legales`, partie de `suite8-60-integration` (`b3f6e96`). `main` n'est pas touché.

Demande : « Rédige les 4 pages », avant la mise en service sur le serveur de la faculté.

## Ce qui est prêt

- **Quatre pages publiques, en français et en arabe**, lisibles sans compte :
  `/mentions-legales`, `/confidentialite`, `/conditions-utilisation`, `/cookies`
  (`frontend/src/presentation/legal/PagesLegales.tsx`, textes dans `application/i18n/pagesLegales.ts`).
- **Liens en bas de chaque écran** (`LiensLegaux.tsx`) : accueil, connexion et inscription (citoyen, responsable,
  administrateur), espace citoyen, espace pro, espace administrateur, « Accès refusé », « Compte en attente ».
- **Mentions légales** : éditeur, directeur de la publication, hébergeur, contact, numéro de déclaration, projet
  réalisé par l'équipe N°2 (Université de Béjaïa, texte du README), carte © OpenStreetMap · Protomaps, textes de
  référence.
- **Politique de confidentialité** : reprend la notice de la tâche 27 (responsable, finalités, données, base légale,
  destinataires, durées réglées dans « Paramètres », droits), et ajoute l'espace pro et le journal des actions,
  l'absence de décision automatique (art. 11), la sécurité (art. 38), le transfert vers l'étranger (art. 44),
  les mineurs (art. 8), la réclamation auprès de l'autorité nationale (art. 25 et 35), le numéro de déclaration et le
  lien vers « Mes données ».
- **Conditions d'utilisation** : objet, « en cas de danger immédiat, appelez la Protection civile au 14 » (numéro déjà
  écrit sur l'accueil), signalement, abus et désactivation du compte (motifs déjà prévus par la modération),
  compte et « Mon profil », alertes, IA consultative, disponibilité non garantie, textes de référence.
- **Cookies** : CADM ne dépose aucun cookie. La page décrit ce que l'application garde dans le navigateur (jeton de
  connexion, langue et thème, commune, accord de position, sons d'alerte, données de l'agent hors ligne effacées à la
  déconnexion, file des positions GPS vidée après envoi) et comment l'effacer.
- **Champs à remplir dans « Paramètres »** (administrateur) : éditeur, directeur de la publication, hébergeur,
  numéro de déclaration à l'autorité nationale. Quatre colonnes ajoutées à `parametres` par `_ADDED_COLUMNS` (pas
  d'Alembic), chaque changement journalisé « modifié » sans la valeur, réservé à l'administrateur (403 sinon).
- **`verifier_serveur.py`** affiche « ATTENTION Pages légales » avec la liste des champs vides (ce n'est pas un
  échec : le serveur reste « Conforme. »).
- Documentation : `INSTALLATION_SERVEUR_FAC.md` (étape à faire avant l'ouverture), `AUDIT_CONFORMITE.md` (art. 12 à
  14, art. 32, point 8).

## À remplir par vous avant de vrais utilisateurs

Rien de ce qui suit n'est dans le dépôt, donc rien n'est inventé : chaque champ vide s'affiche « à renseigner par
l'administrateur ».

| Champ (« Paramètres ») | Où il s'affiche |
|---|---|
| Responsable du traitement | Confidentialité, mentions légales |
| Contact pour les données | Confidentialité, mentions légales |
| Éditeur de l'application | Mentions légales |
| Directeur de la publication | Mentions légales |
| Hébergeur | Mentions légales |
| Numéro de déclaration à l'autorité nationale | Mentions légales, confidentialité |

## Tests

- Nouveau `backend/tests/test_pages_legales.py` (10 tests) : valeurs nulles par défaut, saisie par l'administrateur,
  journal sans la valeur, longueurs refusées (422), citoyen refusé (403), colonnes dans `_ADDED_COLUMNS`,
  `verifier_serveur` (ATTENTION puis OK), routes publiques et liens présents sur chaque cadre d'écran, aucune adresse,
  aucun site ni numéro écrit en dur dans les pages, parité fr/ar, chaque article cité existe dans
  `references/textes/loi_18-07.txt` et l'arabe cite les mêmes, aucun cookie dans l'écran, le serveur ou nginx,
  chaque clé `cadm-*` du navigateur est décrite sur la page « Cookies », la phrase sur les polices Google suit le code.
- `test_admin_wilaya.py` : les quatre nouveaux champs ajoutés au résultat attendu.
- Écran : `tsc`, `npm run lint` (2 anciens avertissements d'`AssistantPage.tsx`), `npm run build` sans erreur.
- Tests du serveur complets : voir la fin de ce rapport.

## Points à faire valider

1. **Polices Google (loi 18-07, art. 44).** `AssistantPage.css` (interface de l'assistant de l'équipe) importe DM Sans
   et Manrope depuis `fonts.googleapis.com`. Ce CSS est dans le fichier principal : chaque page de CADM envoie donc
   l'adresse IP du visiteur à Google, à l'étranger. Je n'ai pas modifié ce fichier (règle de la tâche 59 sur le code de
   l'assistant). Les pages le disent honnêtement (constante `POLICES_GOOGLE`, vérifiée par un test). Proposition :
   retirer l'`@import` (DM Sans est déjà servie localement) et servir Manrope avec `@fontsource/manrope`, puis passer
   `POLICES_GOOGLE` à `false`.
2. **Loi 25-11 du 24 juillet 2025**, qui modifierait la loi 18-07 (délégué à la protection des données, notification
   d'une violation à l'autorité, analyse d'impact). Son texte n'est pas dans `references/textes/` et je ne l'ai pas
   vérifié au Journal officiel : les pages ne la citent pas.
3. **Déclaration à l'autorité nationale** (art. 12 à 14) : à déposer par le responsable du traitement avant de vrais
   utilisateurs. Pour un projet de démonstration avec des comptes fictifs, à confirmer avec l'encadrant.
4. **Qui est l'éditeur et le responsable** : la faculté (serveur) ou la wilaya (utilisateur réel du plan ORSEC) ?
5. **Sanctions des fausses alertes** : aucun texte pénal dans `references/`. Les conditions disent seulement que le
   compte peut être désactivé, ce qui est un choix de l'application.
6. Formulations qui sont des choix de l'application, pas des textes : « en cas de différence, le Journal officiel
   fait foi », « sur place, suivez d'abord les instructions des services de secours », « le service peut être
   interrompu », « aucun délai de traitement n'est garanti », date de mise à jour (17/12/2026).
7. **Page « Cookies » sans cookie** : gardée parce que la demande en voulait quatre ; elle décrit le stockage du
   navigateur.

## Résultat des contrôles

| Contrôle | Résultat |
|---|---|
| Tests du serveur (`pytest -n 3`) | 1460 réussis, 7 ignorés, 0 échec (23 min) |
| `test_pages_legales.py` | 10 réussis |
| Écran : `tsc`, `npm run lint`, `npm run build` | sans erreur (2 anciens avertissements d'`AssistantPage.tsx`) |
| Aperçu dans un navigateur | non fait ici (aucun navigateur installé dans l'environnement de travail) |

La CI de GitHub ne démarre toujours pas (paiement du compte bloqué) ; contrôles rejoués ici.
