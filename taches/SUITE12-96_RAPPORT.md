# Suite 12, tâche 96 : guide d'utilisation dans l'application, pour chaque rôle

Demande de Zineddine (21/12) : un grand guide utilisateur, dans l'appli, accessible depuis l'écran d'accueil, qui
couvre chaque rôle (pas seulement la Protection civile), avec des captures, pour une démo devant la Protection civile
et les autorités, et pour le dossier du Prix du Président.

Branche `suite12-96-guide`, partie de `suite12-95-hors-ligne-tous` (la plus récente : tâches 92 à 95). `main` et
`deploiement-2112` ne sont pas touchés. Rien n'est poussé sur GitHub.

## Ce qui est fait

- **Page publique `/guide`** (sans compte, comme les pages légales), en français et en arabe, de gauche à droite et
  de droite à gauche : `presentation/guide/GuidePage.tsx`, `guide.css`.
  - Présentation de CADM, 4 principes (un humain décide, tout reste sur place, marche sans réseau, deux langues).
  - La chaîne d'alerte en 6 niveaux (citoyen → PCO → PCF → P/APC → wali → ministre).
  - Comment se connecter (citoyen, PC de crise, administration).
  - **10 rôles**, chacun avec : à quoi il sert, où se connecter, compte de démonstration (affiché seulement en mode
    démo, `VITE_MODE_DEMO=true`), puis ses étapes écran par écran (chemin dans le menu, explication, « À savoir »,
    capture) : citoyen (7 étapes), agent (5), PCO (7), PCF (7), président de l'APC (8), wali (4), ministre (2),
    secrétaire général (6), cellule de veille (2), administrateur (4).
  - Ce que fait l'IA et ce qu'elle ne fait jamais ; ce qui vaut pour tous les comptes (langue, dictée, notifications,
    hors ligne, installation, exercices) ; un **parcours de démonstration** de bout en bout (feu de forêt à El Kseur,
    12 étapes, 30 à 40 min) ; un glossaire (ORSEC, module, PCO, PCF, C1 à C10, relèvement…).
  - `/guide?role=pco` ouvre directement la partie d'un rôle.
  - Bouton **« Imprimer ou PDF »** : mise en page A4, un rôle par page, sans barre ni sommaire (export PDF par le
    navigateur, en français ou en arabe).
- **Contenu** dans `presentation/guide/guideContenu.ts` : chaque texte a sa version arabe (vérifié par test). Tout
  vient des écrans existants (menus de `pro/menu.ts`, consignes `tests-ecran/consignes_*.txt`, rapports des suites).
- **Liens** :
  - accueil public : « Guide » dans la barre du haut (`landing/sections/Header.jsx`) ;
  - bas de chaque écran : « Guide d'utilisation » en premier dans les liens légaux (`legal/LiensLegaux.tsx`) ;
  - accueil citoyen : encart « Comment utiliser CADM ? » après les accès rapides ;
  - accueil de l'espace professionnel : même encart, ouvert sur la partie du rôle du compte, après les accès rapides
    (pour ne rien pousser vers le bas pendant une crise) ; administrateur : sous le bandeau d'accueil.
  - textes des liens : `application/i18n/suite12Guide.ts` (clés `s12.guide.*`, fr et ar).
- **Captures** : `frontend/public/captures-guide/` (pas `public/guide/`, qui cacherait la page `/guide`). Une capture
  absente est remplacée par un cadre « Capture à venir » avec sa légende : le guide reste lisible.
  - 2 captures en place, reprises du test du 20/12 sur la station (sans photo de presse) : analyse de la photo,
    renforts proposés.
  - 29 à prendre : **consignes prêtes à coller dans Claude Code** dans `taches/SUITE12-96_CAPTURES.md` (compte,
    préparation, écran, nom de fichier). Ici, aucun navigateur n'est disponible pour les prendre.

## Vérifications

- `tsc -b --noEmit` : aucune erreur. `oxlint` : seulement les 2 avertissements déjà présents d'`AssistantPage`.
  `vite build` : réussi (la page est dans l'espace « accueil », chargé à la demande).
- Nouveau `backend/tests/test_suite12_guide.py` (7 tests) : route publique, liens, une partie par rôle de
  l'application (sauf « sans rôle »), version arabe de chaque texte, clés fr et ar, règles CADM (pas de loi 18-07,
  loi 25-11, modules prévenus d'office, l'IA n'applique rien seule), captures nommées et listées dans les consignes.
- Tests touchés (11 fichiers qui lisent les écrans) : **155 réussis, 2 en échec, déjà en échec sur
  `suite12-95-hors-ligne-tous` avant cette tâche** (vérifié en retirant mes changements) :
  - `test_pages_legales.py::test_chaque_texte_existe_en_francais_et_en_arabe_et_chaque_cle_utilisee_existe` : attend
    `...LEG_FR }` en dernier dans `index.ts`, alors que `...DPS_FR` y est ajouté après depuis une suite précédente ;
  - `test_suite6_recherche.py::test_ia_eteinte_la_recherche_marche` : rouge aussi sans mes changements (pas lié aux
    écrans).

## Points à valider

1. **Guide public, sans compte** : il montre comment marche chaque rôle, mais aucun nom, numéro ni mot de passe. Les
   adresses des comptes de démonstration n'apparaissent qu'en mode démo. D'accord pour qu'il soit public ?
2. **Place des liens** : « Guide » dans la barre de l'accueil public, lien en bas de chaque écran, encart sur les
   accueils citoyen et professionnel (après les accès rapides). À garder ou à déplacer ?
3. **Textes arabes** : écrits pour ce guide, en reprenant les libellés arabes de l'appli (« مركز الأزمة »،
   « إنذار حقيقي »، PCO et PCF gardés en sigles comme dans l'appli). À faire relire par un arabophone.
4. **Captures** : 29 à prendre avec Claude Code (`taches/SUITE12-96_CAPTURES.md`), puis un commit sur cette branche.
5. **Version de la station** : le guide décrit la branche la plus récente. L'assistant du citoyen qui donne les
   secours (tâche 93) et le hors ligne pour tous (tâche 95) ne sont sur la station que si ces branches y sont
   installées.
6. **Le représentant de l'autorité** (délégation du wali ou du P/APC) n'a pas de partie à lui : il voit les écrans de
   l'autorité qu'il représente. Faut-il une partie séparée ?
7. Pousser `suite12-96-guide` sur GitHub ?
