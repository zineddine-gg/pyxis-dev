# Suite 7, tâche 51 : cachet et signature scannés sur le plan ORSEC

Branche : `suite7-51-cachet-signature` (partie de `suite7-49-type-photo`).

## Ce qui est fait

**Profil, section « Mon cachet et ma signature »** (`MonCachetSignature.tsx`, dans `ProfilPage`)
- Montrée seulement si le serveur dit que le compte peut déposer : président de l'APC (commune), wali (wilaya),
  titulaires de leur territoire, et le représentant qu'ils ont désigné pendant sa délégation (`delegations/`).
- Deux cases : cachet, signature. Choisir, remplacer, retirer. Aperçu sur damier (la transparence se voit).
- Textes en français et en arabe (`s7.cs.*`).

**Serveur** (`backend/app/modules/cachets/`)
- `POST /api/cachets/moi/{cachet|signature}` : PNG ou JPEG seulement ; type annoncé ET premiers octets contrôlés ;
  1 Mo au plus (`MAX_CACHET_KO`) ; Pillow ouvre l'image, refuse un format différent de celui annoncé, une image
  abîmée ou de plus de 4 000 × 4 000 pixels ; image **ré-encodée** (nouveau fichier écrit par Pillow, métadonnées
  EXIF et commentaires retirés, octets cachés après l'image perdus) ; PNG transparent gardé en RGBA.
- Fichiers sous `upload_dir/cachets`, nom tiré au hasard ; aucun dossier n'est servi au public (pas de StaticFiles).
- `DELETE /api/cachets/moi/{sorte}` (retirer), `GET /api/cachets/moi/{sorte}/image` (sa propre image seulement).
- Journal : `CACHET_SIGNATURE_DEPOSE` (avec `remplace`), `CACHET_SIGNATURE_RETIRE`.

**Copie figée au moment de l'acte** (`redaction/service.py`, `decider` et `viser`)
- À l'approbation par l'autorité du territoire (P/APC pour la commune, wali pour la wilaya) et au visa du wali, les
  images actuelles de l'auteur sont recopiées (nouveaux fichiers) et attachées au plan (`cachets_actes_plan`), avec
  nom, rôle, territoire et date de l'acte, dans la même transaction que l'acte (le plan est verrouillé par
  `verrou.verrouiller`). Acte refusé : les copies sont supprimées. Journal `PLAN_ORSEC_CACHET_FIGE`.
- Changer ou retirer son image plus tard ne modifie pas le plan approuvé ou visé. Aucune route ne modifie une copie
  figée (vérifié par un test).
- Lecture : `GET /api/cachets/plans/{plan}/{approbation|visa}/{cachet|signature}`, mêmes droits que les scans de la
  fiche 10 (lecture du plan entier) ; citoyen refusé (403), autre commune et PCO refusés (404).

**Fiche 10 du plan** (`CanevasFeuilles.tsx`, consulté par `ConsultationPlanPage`)
- Ligne « الختم والإمضاء » sous « المصادقة » : qualité, territoire, nom, date de l'acte, puis cachet et signature.
- Tableau « التأشيرة » : la case de visa porte le cachet et la signature du wali.
- Pas d'image : « …… » à sa place. Plan visé avant cette tâche : la case garde le nom du wali comme avant.

**Données personnelles** : le compte effacé perd ses images de profil ; « Mes données » liste les dates de dépôt.

**Tests** : `backend/tests/test_suite7_cachet_signature.py`, 13 tests (droits du dépôt, représentant, remplacer et
retirer, fichiers piégés, trop lourd ou trop grand, ré-encodage et transparence, copie figée à l'approbation et au
visa, plan sans image, acte refusé sans copie, droits de lecture, aucune route d'écriture sur une copie figée,
effacement du compte, écrans).

## Écarts entre la consigne et le code

1. **Le représentant ne fait aujourd'hui ni l'approbation ni le visa.** Dans le code, `est_autorite` vaut pour « le
   titulaire seulement (jamais son représentant) » et la délégation est limitée à la conduite de la crise
   (`delegations/models.py`). Le représentant peut donc déposer ses images comme demandé, mais elles ne figurent sur
   aucun plan tant que cette règle ne change pas ; l'écran le lui dit. Je n'ai pas changé la règle.
2. **« Fiche 10 »** : c'est la fiche d'approbation et de visa du plan **communal**. Pour le plan de **wilaya**, la
   fiche 10 est celle des réserves et l'approbation est la fiche 11 : le cachet et la signature du wali y sont
   affichés de la même façon.
3. Le plan de wilaya n'a pas de visa : seul l'acte d'approbation (par le wali) y porte un cachet.
4. Pillow n'était dans `requirements.txt` que par `fpdf2` ; il y est maintenant écrit (`Pillow>=11`).

## Points à faire valider

1. Taille maximale 1 Mo et 4 000 × 4 000 pixels (choix de l'application).
2. Impression : pas encore traitée (consigne). À l'impression, la case garde le nom, la qualité et la date ; les
   images n'y sont pas encore.
3. Compte effacé : les copies figées sur un plan approuvé ou visé restent (elles font partie de l'acte). À confirmer.
4. Le cachet est celui de l'institution, la signature celle de la personne : faut-il qu'un représentant dépose un
   cachet ? (fait comme demandé).
5. Le PCO et l'agent ne voient pas les images (ils ne lisent pas le plan entier, comme pour les scans).

## Vérifications ici

- `pytest tests/test_suite7_cachet_signature.py` : 15 réussis.
- Routes ajoutées à la liste relue de `test_suite3_securite.py` (motif pour chacune) ; le citoyen n'atteint que
  `GET /api/cachets/moi` (qualité vide). Une sorte ou un acte inconnu dans l'adresse répond 404 (pas 422 qui
  décrirait les valeurs admises) ; sans fichier, les droits passent avant (citoyen : 403, autorité : 422).
- Tests voisins (rédaction, approbation, visa, consultation, délégations, données personnelles, arabe, sécurité) :
  tous réussis ; suite complète : voir la tâche 53.
- `npx tsc -b --noEmit` sans erreur ; `npm run lint` : seulement les 2 anciens avertissements d'AssistantPage.
- CI GitHub : pas lancée, les jobs sont refusés par GitHub (paiement ou limite de dépenses du compte).
