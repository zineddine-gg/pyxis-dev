# CADM — Central Algerian Disaster Management

Plateforme de gestion des catastrophes de l'équipe n° 2 (module Gestion de projet, 4e année ING GL, Université de Béjaïa),
alignée sur le dispositif **ORSEC** algérien (décret exécutif n° 19-59 du 2 février 2019, canevas ORSEC de wilaya de la DGPC).

| Partie | Dossier | Technologies |
|---|---|---|
| Front-end | `src/` | React, Vite, Leaflet — interface du front de l'équipe (EQUIPE-02-Devloppement), branchée sur l'API |
| API | `backend/` | FastAPI, SQLAlchemy (SQLite en développement, PostgreSQL) — voir `backend/README.md` |
| Documentation OC-04 | `docs/OC-04_plan_implementation.md` | état d'avancement, migration, écarts |

## Chaîne ORSEC (OC-04)

Depuis l'ordre de changement n° 04, l'application suit la chaîne d'escalade du plan ORSEC, avec **huit rôles** :
citoyen, agent de module, responsable de module (PCO), directeur de module (PCF), président de l'APC, wali,
ministre de l'Intérieur, administrateur.

1. Le **citoyen** signale une catastrophe : la plateforme l'envoie aux **PCO** (responsables) des modules de premier envoi de la
   commune, ou au PCO le plus proche si la commune n'en a pas. Le PCF, le maire et le wali ne reçoivent rien.
2. Le **PCO** confirme (gravité), lance l'intervention et envoie ses agents sur le terrain.
3. Si la situation est hors de contrôle ou très grave, l'**agent de terrain** prévient son PCO depuis sa tâche (le « message radio »).
4. Le **PCO** déclare la situation **hors de contrôle** : le **PCF** (directeur du module) est prévenu.
5. Le **PCF** demande au **président de l'APC** de déclencher le plan ORSEC communal (sans PCF, la demande part directement au maire).
6. Le **président de l'APC** déclenche le plan communal : **tous les modules prévus** sont mobilisés (santé, énergie, eau, transport,
   télécoms… pas seulement la Protection civile et la police), leurs agents appelés, communes limitrophes et wilaya en alerte.
7. En cas d'escalade (deux plans communaux actifs **du même type**, par exemple deux feux de forêts, ou demande du maire), la
   plateforme propose et c'est le **wali** qui déclare le plan de wilaya, du même type ; il englobe
   les plans communaux, les wilayas limitrophes passent en alerte et le ministre est notifié.
8. Avec deux plans de wilaya actifs, la plateforme propose le plan national au **ministre**.

### Lancer la démonstration

1. API (dossier `backend/`, première fois : `python -m venv .venv`, `.venv\Scripts\activate`, `pip install -r requirements.txt`,
   puis copier `.env.example` en `.env`) :
   ```
   .venv\Scripts\activate
   uvicorn app.main:app --reload --port 8000
   ```
   Au démarrage, l'API crée les tables, le référentiel (13 modules, catégories C1–C10, table type → modules, wilaya de Béjaïa et
   ses wilayas limitrophes), migre les anciens comptes et crée le jeu de démonstration (El Kseur et Béjaïa).
2. Front (racine du dépôt) :
   ```
   npm install
   npm run dev
   ```
   puis ouvrir http://localhost:5185. Trois pages de connexion, comme dans le front de l'équipe, pour un seul compte :
   `/login` (citoyen), `/responsable/login` (agents, PCO, PCF, président de l'APC, wali, ministre) et `/admin/login`
   (administrateur). Chacune propose ses « Comptes de démonstration » : un clic remplit le formulaire. La liste
   n'apparaît que si `VITE_MODE_DEMO=true` dans `frontend/.env.local` (jamais sur le serveur de la faculté).

Mot de passe de tous les comptes de démonstration : celui de `DEMO_PASSWORD` dans `backend/.env` (à recopier dans `VITE_DEMO_PASSWORD` de `frontend/.env.local`) ;
administrateur : `admin@cadm.dz` / valeur de `SEED_ADMIN_PASSWORD`.

L'administrateur gère **sa wilaya** (Béjaïa pour le compte de démonstration) : les comptes de la wilaya et de ses communes
(jamais un autre administrateur ni le ministre), les communes et leur voisinage, l'**historique des signalements** de la
wilaya (il peut bannir un citoyen qui envoie de fausses alertes, puis le réactiver), les modules, la table « type → modules »
et le délai de relance. L'escalade est proposée dès deux plans actifs du même type (seuil fixe).

Chaque commune de démonstration a 6 agents de la Protection civile (`agent.m1.elkseur`, `agent2.m1.elkseur` … `agent6.m1.elkseur`),
3 des forêts (module 10), 2 pour la sécurité, la santé et les travaux publics, 1 pour les autres modules, et des **moyens
matériels** (camions-citernes, ambulances, engins…) : le PCO les gère dans « Moyens », le PCF et les autorités les consultent.

| Rôle | Compte |
|---|---|
| Citoyens | `citoyen.elkseur@cadm.dz`, `citoyen.bejaia@cadm.dz` |
| El Kseur : PCO et agent de chacun des 13 modules | `resp.m1.elkseur@` … `resp.m13.elkseur@`, `agent.m1.elkseur@` … `agent.m13.elkseur@cadm.dz` |
| Béjaïa : PCO et agent de chacun des 13 modules | `resp.m1.bejaia@` … `resp.m13.bejaia@`, `agent.m1.bejaia@` … `agent.m13.bejaia@cadm.dz` |
| PCF des communes (directeur du module 1) ; PCF de la wilaya de Béjaïa | `pcf.elkseur@cadm.dz`, `pcf.bejaia@cadm.dz` ; `directeur.m1@cadm.dz` |
| Présidents d'APC | `apc.elkseur@cadm.dz`, `apc.bejaia@cadm.dz` |
| Wali de Béjaïa | `wali@cadm.dz` |
| Walis des wilayas limitrophes | `wali.15@`, `wali.10@`, `wali.34@`, `wali.19@`, `wali.18@cadm.dz` |
| Ministre de l'Intérieur | `ministre@cadm.dz` |

Voisinage saisi : Béjaïa – Oued Ghir – El Kseur – Amizour (le reste se complète dans l'écran *Territoires*). Les anciennes
communes fictives « Commune A à E (test) » ne servent plus qu'aux tests automatiques : dans une base existante, elles et
leurs comptes sont désactivés au démarrage, sans rien supprimer.

### Jouer le scénario de recette (base neuve)

| Étape | Compte | Action dans l'application |
|---|---|---|
| 1 | `citoyen.elkseur` | **Signaler** : type « Incendie de forêt », wilaya Béjaïa, commune El Kseur. Seuls les PCO des modules 1 et 10 d'El Kseur reçoivent l'alerte (cloche). |
| 2 | `resp.m1.elkseur` | **Alertes du module** → **Confirmer** (gravité), puis **Lancer l'intervention** avec l'agent du module. |
| 3 | `agent.m1.elkseur`, puis `resp.m1.elkseur`, puis `pcf.elkseur` | L'agent, dans **Mes tâches** → **Alerter mon PCO** → *Hors de contrôle* (sirène chez le PCO). Le PCO, dans **Interventions** → **Hors de contrôle** (motif obligatoire) : le PCF est prévenu. Le PCF, dans **Situations remontées** → **Demander le plan ORSEC au maire**. Sans réponse, la demande est relancée après le délai (15 min par défaut, réglable dans *Paramètres*). |
| 4 | `apc.elkseur` | **Demandes** → **Accepter et déclencher**. Plan communal d'El Kseur : 12 modules mobilisés et un agent appelé dans chacun (santé, énergie, eau, transport…), Oued Ghir et Amizour en alerte, wilaya de Béjaïa en alerte (`wali` notifié), consignes et sirène chez `citoyen.elkseur`. |
| 5 | `citoyen.bejaia`, `resp.m1.bejaia`, `agent.m1.bejaia`, `pcf.bejaia`, `apc.bejaia` | Même chaîne à Béjaïa (feu de forêt aussi) ; le PCF est celui de la commune. Avec deux plans communaux actifs du même type, le **wali** reçoit la proposition du plan de wilaya « feux de forêts ». Un plan d'un autre type (ex. inondation) ne compte pas. |
| 6 | `wali` | **Demandes** → accepter la proposition. Le plan de wilaya englobe El Kseur et Béjaïa ; les 5 wilayas limitrophes passent en alerte ; le ministre est notifié (*Situation* : chaque commune de la wilaya à sa place sur la carte). |
| 7 | `wali`, puis `apc.elkseur` | **Plan ORSEC** → phase **Réhabilitation** : modules 1, 2, 3, 8 et 10 du plan de wilaya libérés. Les présidents d'APC reçoivent une proposition ; quand `apc.elkseur` passe à son tour son plan en réhabilitation, les agents de ces modules à El Kseur sont libérés. |
| 8 | `wali` | **Lever le plan** : alertes des wilayas limitrophes levées, `apc.elkseur` et `apc.bejaia` reçoivent une proposition de levée. |
| 9 | un président d'APC sans plan actif | **Plan ORSEC** → déclencher en cochant **Exercice** : notifications préfixées « [EXERCICE] », rien ne change pour les indicateurs réels. |

### Alerte sonore quand un plan touche sa commune

Un citoyen indique sa commune à l'inscription ou sur son accueil (« Alertes de ma commune »). Quand un plan ORSEC y est déclenché,
il entend une **sirène** (dans les 10 secondes), voit une **fenêtre d'alerte** avec les consignes et, s'il l'a autorisé depuis la
cloche, reçoit une **notification de l'appareil**. Les agents appelés et les autorités saisies ont la même alerte ; une nouvelle tâche
ou un nouveau signalement donne un bip court. Le son se coupe et se teste depuis la cloche.

Pour l'essayer : connectez `citoyen.elkseur` dans un navigateur et cliquez une fois dans la page (les navigateurs
n'autorisent le son qu'après un clic), puis, dans une fenêtre privée, connectez `apc.elkseur` et déclenchez le plan communal.
L'application doit rester ouverte dans un onglet : elle ne sonne pas navigateur fermé.

Le scénario est automatisé dans `backend/tests/test_orsec_scenario.py` (sur les communes fictives A à E des tests) :
```
cd backend
.venv\Scripts\python -m pytest
```
