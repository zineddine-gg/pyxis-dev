# Rapport du lot L3 (Jira EQ02-452) : alerte et évacuation

Branche `lot-L3`, depuis `main` (7c58f54). Rien n'a été touché dans les parties IA (assistant_ia, rag, AssistantPage).

## 1. Routes ajoutées ou modifiées

### Mise en alerte par l'autorité (`/api/alertes-autorite`)
| Méthode | Route | Rôle |
|---|---|---|
| GET | `/api/alertes-autorite` | Alertes en cours (et récentes) visibles du compte |
| GET | `/api/alertes-autorite/options` | Territoires et types que le compte peut mettre en alerte, motifs prédéfinis |
| POST | `/api/alertes-autorite` | Mettre un territoire en alerte (type + motifs + précision dictée), sans déclencher le plan |
| GET | `/api/alertes-autorite/{id}` | Détail d'une alerte |
| POST | `/api/alertes-autorite/{id}/lever` | Lever l'alerte à la main (motif prédéfini + précision) |
| GET | `/api/alertes-autorite/{id}/pdf` | Document à transmettre au ministre quand il n'a pas de compte (alerte de wilaya) |

Droits : wali (wilaya), P/APC (commune), ou leur représentant actif (`conduit_crise`). Les autres : 403 ; alerte déjà en cours
pour ce territoire et ce type : 409.

### Évacuation au déclenchement et anomalies
| Méthode | Route | Rôle |
|---|---|---|
| POST | `/api/plans` (déclenchement) et `/api/demandes/{id}/traiter` (acceptation) | Nouveau champ facultatif `evacuation` (même contenu que D28) |
| GET | `/api/plans/evacuation-au-declenchement/options?type_code=` | Listes (zones, modules, communes) pour le formulaire de déclenchement, autorité seulement |
| POST | `/api/evacuations/{id}/anomalies` | La Protection civile (PCO, PCF) signale « évacuation non faite » ou « pas commencée » |
| POST | `/api/evacuations/anomalies/{id}/traiter` | L'autorité marque l'anomalie traitée (motif prédéfini + précision) |
| GET | `/api/plans/{id}/anomalies-evacuation?ouvertes=` | Anomalies du plan (badge de la console) |
| POST | `/api/plans/{id}/evacuations` | Proposition par la Protection civile retirée : 403 pour la PC, l'autorité décide directement |
| GET | `/api/plans/{id}/evacuations/options` | Réservé à l'autorité (rôle « decider » seulement) |

`GET /api/situation` (et la situation publique) renvoie en plus `alertes_autorite`.

## 2. Tables et colonnes
- Nouvelle table `alertes_autorite` (modèle `AlerteAutorite`, `plans/models.py`) : territoire, type, motifs, précision,
  auteur, représentant, exercice, levée (date, auteur, motif, précision), plan qui l'a close, ministre prévenu ou document.
- Nouvelle table `anomalies_evacuation` (modèle `AnomalieEvacuation`, `evacuations/models.py`) : évacuation, nature,
  motifs, précision, position facultative, auteur, traitement (date, auteur, motif, précision).
- Nouvelle colonne `evacuations.au_declenchement` (booléen), ajoutée par `_ADDED_COLUMNS` (`core/database.py`).
- Pas d'Alembic : les tables sont créées par `create_all`.

## 3. Événements (ajoutés à la fin de l'énumération `Evenement`)
- `ALERTE_AUTORITE` : territoire mis en alerte (PCO et PCF des modules, citoyens). Sirène.
- `ALERTE_AUTORITE_LEVEE` : levée de cette alerte. Bip.
- `ALERTE_A_TRANSMETTRE` : alerte de wilaya, pas de compte ministre, document à transmettre par le wali. Bip.
- `EVACUATION_NON_FAITE` : anomalie signalée par la Protection civile, à l'autorité du plan. Sirène.
- `ANOMALIE_EVACUATION_TRAITEE` : anomalie traitée, à la Protection civile. Bip.
- Réutilisés : `MISE_EN_ALERTE` et `ALERTE_LEVEE` (ministre prévenu d'une alerte de wilaya), `ACTE_REPRESENTANT`,
  `EVACUATION_DECIDEE` (évacuation créée au déclenchement).

Chaque action est journalisée avec la marque d'exercice ; les anomalies passent aussi à la main courante et au rapport de
levée (section dédiée).

## 4. Écrans
- Console des plans (wali, P/APC) : bloc « Mises en alerte » (`presentation/pro/alertesAutorite.tsx`) avec le bouton
  « Mettre en alerte » (type, puces de motifs, précision dictée), la liste des alertes en cours, la levée, et le
  téléchargement du document au ministre quand il le faut.
- Formulaire de déclenchement : pour C1, C2, C4, C5, C6 et C9, il demande la zone d'évacuation (zone du référentiel ou cercle
  sur la carte, comme D28) ; le déclenchement et l'évacuation partent ensemble.
- Console d'un plan : bandeau « anomalies d'évacuation ouvertes » qui ouvre l'onglet des évacuations.
- Évacuations : le bouton de proposition par la PC est retiré ; badge « décidée au déclenchement » et badge d'anomalie ;
  dans le détail, section anomalies avec signalement (PC : nature, motifs, précision dictée, position facultative sur la
  carte) et traitement (autorité).
- Page situation des modules : bandeaux des alertes en cours sur leur territoire.
- Citoyen : bandeau « territoire en alerte » avec les consignes du type (celles saisies par l'admin).
- Textes en français et en arabe (`application/i18n/alerteEvacuation.ts`, `evacuations.ts` mis à jour).

## 5. Tests
- Nouveau : `backend/tests/test_alerte_evacuation_l3.py`, 19 tests, tous passés :
  droits (autorité, représentant, refus des autres), alerte sans déclenchement puis levée, déclenchement qui clôt l'alerte,
  ministre (avec et sans compte, pas pour une commune), citoyens prévenus (commune, communes de la wilaya, pas en exercice),
  évacuation créée au déclenchement pour C1, C2, C4, C5, C6, C9, pas pour C3, évacuation invalide qui annule le
  déclenchement, options réservées à l'autorité, proposition PC retirée, signalement et traitement d'une anomalie,
  signalement réservé à la PC, anomalie reprise au rapport de levée.
- Mis à jour : `backend/tests/test_evacuations.py` (10 passés). Les anciennes propositions de la PC y sont créées
  directement en base pour vérifier qu'elles restent lisibles et décidables.
- Suite complète (`python -m pytest -q`, sans le test de dictée `test_turbo…` qui demande le moteur) : 562 passés,
  4 ignorés, 5 échecs. Les 5 échecs (`test_dictee_metrics.py` : 4, `test_traduction.py::test_model_folder_is_detected` : 1)
  échouent de la même façon sur `main` : ils demandent les modèles de dictée et de traduction, absents de l'environnement.
- Interface : `npx tsc -b --noEmit` sans erreur ; `npm run lint` sans erreur (seulement des avertissements déjà présents
  sur `main`, aucun dans les fichiers du lot).

## 6. Choix faits (« choix de l'application », commentés dans le code)
1. Table séparée `alertes_autorite`, distincte de `mises_en_alerte` (alerte automatique des voisins), pour garder la levée
   à la main et l'auteur.
2. La mise en alerte automatique des voisins au déclenchement est gardée, avec un commentaire sur l'écart aux art. 27 et 34.
3. Motifs d'alerte : menace, alerte d'un organisme de veille, catastrophe sur un territoire voisin, autre. Motifs de levée :
   menace écartée, retour à la normale, autre. « Autre » exige une précision.
4. Le déclenchement d'un plan du même type clôt l'alerte seulement si les deux sont de même nature (réel ou exercice).
5. Ministre prévenu seulement pour une alerte de wilaya (art. 27 al. 2), comme demandé.
6. Les modules prévenus sont les PCO et PCF des modules prévus pour le type en phase urgence (`ModuleParType`).
7. Citoyens : événement `ALERTE_AUTORITE` avec sirène, et non `CONSIGNES` dont le titre dit « plan déclenché ».
   Pas de diffusion au public pour une alerte d'exercice.
8. Évacuation au déclenchement : obligatoire côté serveur pour C1, C2, C4, C5, C6, C9 depuis la relecture du 12/12
   (422 sans zone, sur `POST /api/plans` et à l'acceptation d'une demande ; hors niveau national ; le lancement d'un
   exercice programmé par L6 ne l'exige pas). Une évacuation fournie pour C3, C7, C8 ou C10 est refusée (422) ; une
   évacuation invalide annule le déclenchement.
9. Proposition par la PC retirée ; les anciennes propositions restent lisibles et l'autorité peut toujours les décider,
   refuser ou retirer.
10. Traiter une anomalie demande un plan actif. Les anomalies (liste, détail de l'évacuation, main courante) sont
    réservées à l'autorité du plan et à la Protection civile concernée (relecture du 12/12 : la liste et le détail les
    donnaient aussi aux autres modules prévenus).

## 6 bis. Corrections de la relecture adverse du 12/12 (choix de l'application, à faire valider)
1. Alerte d'exercice : rien au public, ni bandeau ni page publique ni notification aux citoyens (mise en alerte et levée).
   Les modules prévus et les autorités sont prévenus avec « [EXERCICE] ».
2. Un exercice ne bloque jamais une alerte réelle : une alerte en cours par territoire, type et nature (index
   `uq_alerte_autorite_active_nature`, l'ancien index est remplacé au démarrage). Pas d'alerte d'exercice par-dessus un
   plan ou une alerte du même type. Reste de L1 : un plan d'exercice actif empêche encore de DÉCLENCHER le plan réel du
   même type (un plan actif par territoire et par type) : à trancher.
3. Plan de wilaya déclenché : les alertes du même type et de même nature des communes de la wilaya sont closes (motif
   « plan déclenché ») et leur P/APC en est prévenu.
4. Évacuation obligatoire au déclenchement côté serveur (voir choix 8).
5. Écrans : phrases prédéfinies au motif de « Accepter et déclencher » (types à évacuer), textes « Déclenchement… » et
   « … déclenché » en fr et ar, section « Évacuations non faites signalées » dans le rapport de levée à l'écran (comme
   le PDF ; codes ajoutés au contenu du rapport pour les libellés fr/ar).

## 7. Points à valider
1. Acceptation d'une demande de déclenchement : fait (l'écran demande la zone, le serveur l'exige depuis le 12/12).
2. Plan national : la zone d'évacuation n'est pas demandée au déclenchement, car la tâche ne cite que le wali et le P/APC.
3. Motifs prédéfinis (alerte, levée, anomalie, traitement) à relire par le métier.
4. Alerte de wilaya : faut-il aussi prévenir les P/APC des communes ? (non fait, la tâche ne le demande pas).
5. Les tests de dictée et de traduction cités plus haut échouent déjà sur `main` sans les modèles ; sans lien avec ce lot.
