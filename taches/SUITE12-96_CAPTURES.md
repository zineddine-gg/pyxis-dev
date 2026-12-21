# Suite 12, tâche 96 : consignes pour prendre les captures du guide

À coller tel quel dans Claude Code, sur le PC où CADM tourne (dépôt `pyxis-dev`, branche `suite12-96-guide`).
Les captures n'ont pas pu être prises dans le cloud : aucun navigateur n'y est disponible. Deux captures existent déjà
(`pco-2-analyse-photo.png`, `pco-4-renforts.png`, reprises du test du 20/12 sur la station).

---

## Consigne à coller dans Claude Code

Tu travailles sur le dépôt `pyxis-dev`, branche `suite12-96-guide` (ne touche pas `main`). Pour la récupérer :
`git fetch origin` puis `git checkout suite12-96-guide` (ou `git checkout -b suite12-96-guide origin/suite12-96-guide`),
puis `npm ci` dans `frontend/`. Si Playwright n'est pas installé : `pip install playwright` puis
`python -m playwright install chromium`. Le guide d'utilisation
(`/guide`) attend des captures d'écran dans `frontend/public/captures-guide/`. Prends-les avec Playwright (Python,
Chromium), en suivant le tableau ci-dessous, puis vérifie que la page `/guide` n'affiche plus aucun cadre
« Capture à venir ».

**Règles**
1. Fenêtre 1280 × 800, échelle 1, PNG, interface en français (avant d'ouvrir une page :
   `localStorage.setItem("cadm-lang", "fr")`). Nom de fichier exact du tableau.
2. Base de démonstration propre avant chaque groupe (comme `tests-ecran/README.md`) : API sur le port 8123,
   Vite sur le port 5186 avec `VITE_MODE_DEMO=true`. Les mots de passe viennent de `backend/.env`
   (`DEMO_PASSWORD`, `SEED_ADMIN_PASSWORD`) : ne les écris nulle part et qu'aucun ne soit visible sur une capture
   (ne capture pas le formulaire rempli ; pour `connexion.png`, formulaire vide).
3. Analyse des photos et conseils de l'IA sans carte graphique : faux modèles `tests-ecran/faux_modele_vision.py`
   (port 8124) et `tests-ecran/faux_modele_conseil.py` (port 8125), réglages de `consignes_8.txt` et `consignes_11.txt`.
4. Aucune vraie photo : seulement les dessins de `tests-ecran/images_essai.py`. Aucun numéro de téléphone réel.
5. Ne lance que les scripts `tests-ecran/theme*.py` du tableau. Pas de test du serveur au-delà de
   `backend/tests/test_suite12_guide.py` (300 tests au plus par lancement).
6. Place chaque fichier dans `frontend/public/captures-guide/` (nom exact du tableau), puis un seul commit sur
   `suite12-96-guide` : « Suite 12, tâche 96 : captures du guide d'utilisation », sans « Co-Authored-By » ni mention
   de l'IA. Ne pousse pas sans l'accord de Zineddine.
7. Après le commit : `python -m pytest backend/tests/test_suite12_guide.py -q`, puis ouvre `/guide` en français et en
   arabe et regarde chaque partie.

**Captures (31 au total, 29 à prendre)**

| Fichier | Préparation | Compte | Écran et ce qu'on doit voir |
|---|---|---|---|
| `connexion.png` | aucune | aucun | `/login`, formulaire vide, liste « Comptes de démonstration » fermée |
| `citoyen-1-inscription.png` | aucune | aucun | `/register`, formulaire vide (commune et téléphone visibles) |
| `citoyen-2-signaler.png` | aucune | citoyen.elkseur | `/signaler` : catégorie Feu de forêt, commune El Kseur, description courte, photo d'essai (`images_essai.py`), carte visible ; ne pas envoyer |
| `citoyen-3-mes-signalements.png` | `theme8_analyse_photo.py` | citoyen.elkseur | `/mes-signalements`, un signalement et son état |
| `citoyen-4-alerte.png` | `theme1_crise.py` | citoyen.elkseur | accueil citoyen : bandeau du plan C4 d'El Kseur avec ses consignes |
| `citoyen-5-abris.png` | `theme1_crise.py` | citoyen.elkseur | `/resources` (Abris & secours), sites d'El Kseur |
| `citoyen-6-assistant.png` | `theme1_crise.py` | citoyen.elkseur | assistant « CADM IA », question « il y a un feu je vais ou » : numéros d'urgence puis abris |
| `agent-1-accueil.png` | `theme1_crise.py` | agent.m1.elkseur | `/pro` : tâche du moment et interrupteur Disponible |
| `agent-2-appels.png` | `theme1_crise.py` | agent2.m1.elkseur | `/pro/appels` : appel à confirmer (sinon agent.m1.elkseur) |
| `agent-3-taches.png` | `theme1_crise.py` | agent.m1.elkseur | `/pro/taches` : une tâche avec sa carte |
| `pco-1-alertes.png` | `theme8_analyse_photo.py` | resp.m1.elkseur | `/pro/alertes` : liste des signalements, une fiche ouverte |
| `pco-3-confirmer.png` | `theme8_analyse_photo.py` | resp.m1.elkseur | fiche « inondation » : gravité choisie, boutons « Fausse alerte » et « Vraie alerte » visibles ; ne pas valider |
| `pco-5-coordination.png` | `theme1_crise.py` | resp.m1.elkseur | `/pro/coordination-securite` : périmètre et messages |
| `pcf-1-equipe.png` | aucune | pcf.elkseur | `/pro/equipe` |
| `pcf-2-renfort.png` | `theme1_crise.py` | PCF du module annoncé par le script (pcf.m3.elkseur par défaut) | `/pro/alertes` : « Renfort à décider » ouvert |
| `pcf-3-espace-plan.png` | `theme1_crise.py` | pcf.elkseur | espace du plan C4 (Accueil › Plans en cours › Entrer), onglet Situation |
| `pcf-4-point.png` | `theme1_crise.py` | pcf.elkseur | même espace, onglet « Point de situation » |
| `apc-1-situation.png` | `theme2_temps_reel.py` | apc.elkseur | `/pro/situation` : plan, zone d'évacuation, tente du PCO, positions |
| `apc-2-declencher.png` | `prep_declencher_seul.py` ou une demande de plan du PCF | apc.elkseur | fenêtre « Accepter la demande » ou « Déclencher », étape « Zone » avec la zone proposée ; ne pas déclencher |
| `apc-3-conseils.png` | `theme11_conseiller.py` (faux conseiller) | apc.elkseur | console du plan C4, panneau « Conseils de l'IA » avec anomalies et conseils |
| `apc-4-releve.png` | `theme3_releve.py` | apc.elkseur | console du plan C2 en relèvement : les 4 mesures et leur état |
| `apc-5-kpi.png` | `theme6_kpi.py` | apc.elkseur | `/pro/kpi`, période d'hier à demain |
| `wali-1-points.png` | `theme1_crise.py` puis un point de situation envoyé par un PCF | wali | `/pro/points-superieurs` |
| `ministre-1-kpi.png` | `theme6_kpi.py` | ministre | `/pro/kpi` |
| `sg-1-redaction.png` | `theme5_plan_orsec.py` | sg.elkseur | `/pro/redaction` : fiches des 13 modules et contrôles |
| `sg-2-plan.png` | `theme5_plan_orsec.py` | sg.elkseur | `/pro/consultation` : couverture ou sommaire du plan en arabe |
| `sg-3-scenario.png` | `theme4_exercice_veille.py` | sg.elkseur | `/pro/scenarios-exercice` : scénario préparé, à relire (« Préparer le scénario » si vide) |
| `veille-1-bulletin.png` | `theme4_exercice_veille.py` | veille.bejaia | `/pro/veille` : bulletin en cours |
| `admin-1-comptes.png` | aucune | admin | `/pro/comptes` : liste des comptes (aucun mot de passe affiché) |

Déjà présentes (ne pas refaire) : `pco-2-analyse-photo.png`, `pco-4-renforts.png`.

**Si un écran ne correspond pas** (bouton renommé, page vide), prends la capture la plus proche, puis écris dans
`taches/SUITE12-96_RAPPORT.md`, partie « Captures », ce qui diffère, pour corriger le texte du guide.

---

## Une fois les captures faites

- Si une capture manque, la page montre à sa place un cadre « Capture à venir » avec la légende : le guide reste lisible.
- Export PDF : bouton « Imprimer ou PDF » de la page `/guide` (format A4, un rôle par page), en français puis en arabe.
