# Tâche 8 de la suite : registre des décisions des PCF (branche `suite-8-decisions-pcf`)

## Ce qui est fait

Chaque plan a maintenant un registre des décisions des PCF : motif choisi dans une liste, précision dictée, modules
concernés. Chaque décision est journalisée et apparaît dans la main courante. Le rapport de levée la reprend à l'écran
et dans le PDF.

### Serveur
- Nouvelle table `decisions_pcf` (`backend/app/modules/demandes_pcf/models.py`, classe `DecisionPcf`) : plan, auteur,
  module et territoire de l'auteur, `motif_code`, `precision`, `modules_concernes` (numéros), `fonction` (fonction de
  l'auteur au moment de la décision), `exercice`, `cree_le`. Table nouvelle : créée au démarrage, rien dans
  `_ADDED_COLUMNS`.
- Motifs prédéfinis `MOTIFS_DECISION_PCF` (même fichier) : engager des agents, redéployer des moyens, demander un
  renfort, suspendre ou reprendre une action, relever les équipes, coordonner avec d'autres modules, autre.
- Nouveau service `backend/app/modules/demandes_pcf/decisions.py` (`DecisionPcfService`).
- Routes (`backend/app/modules/demandes_pcf/router.py`) :
  - `GET /api/plans/{plan_id}/decisions-pcf` : le registre, `peut_decider` et les modules qu'une décision peut viser ;
  - `POST /api/plans/{plan_id}/decisions-pcf` : `{motif_code, precision, modules}`.
- Journal : action `DECISION_PCF` sur le plan (décision, module de l'auteur, motif, modules concernés, exercice,
  fonction de l'auteur ; jamais la précision dictée), ajoutée à `ACTIONS_AVEC_FONCTION`.
- Notification : nouvel événement `DECISION_PCF`, à la fin de l'énumération `Evenement`. Les PCF des autres modules
  concernés sont prévenus (pas l'auteur).
- Main courante (`plans/main_courante.py`) : nouvelle catégorie `decision` (« Décisions des PCF »), phrase « Décision du
  PCF du module N : « motif » (modules concernés : …). », sans la précision. Un PCO ne voit que les décisions qui
  concernent son module ou qui viennent de son PCF. La catégorie est ajoutée au filtre de la route.
- Plan (`GET /api/plans/{id}`) : nouveau champ `peut_lire_decisions_pcf`.
- Rapport de levée (`rapports/service.py`, `rapports/pdf.py`) : nouvelle section `decisions_pcf` (date, module, fonction
  de l'auteur, motif, précision, modules concernés) et section « Décisions des PCF (n) » du PDF. La ligne « Décision d'un
  PCF » est aussi dans la chronologie. Un rapport levé avant n'a pas la clé et le PDF n'affiche pas la section.

### Droits (contrôlés par le service)
- Décider : le PCF compétent d'un module mobilisé (non libéré) sur un plan déclenché ; modules concernés choisis parmi
  les modules mobilisés (non libérés) du plan, au moins un. Autre compte : 403 ; plan levé : 409 ; module non
  mobilisé : 422 ; motif inconnu : 422 ; « autre » sans précision : 400.
- Lire : l'autorité du plan (ou d'un niveau supérieur) et son représentant, les PCF des modules mobilisés (ou qui l'ont
  été) lisent tout ; un PCO d'un module mobilisé lit les décisions qui concernent son module ou qui viennent de son
  PCF. Autre compte : 403 ; hors du territoire : 404.

### Écrans
- Nouvel onglet « Décisions des PCF » dans le suivi du plan (`presentation/pro/demandesPcf.tsx`,
  `RegistreDecisionsPcf`), montré seulement si le serveur dit que le compte lit le registre. Motif en puces, précision
  dictée avec phrases rapides, modules concernés en cases à cocher ; jamais de texte libre seul.
- Rapport de levée (`RapportsPage.tsx`) : section « Décisions des PCF (n) ».
- Main courante : catégorie « Décisions des PCF » dans le filtre.
- Notification : bip et titre « Décision d'un PCF qui concerne votre module », ouvre l'onglet du registre.
- Tous les textes en français et en arabe (`application/i18n/demandesPcf.ts`).

## Tests

- Nouveau : `backend/tests/test_decisions_pcf.py` (3 tests) :
  - contrôles de saisie : motif inconnu, « autre » sans précision, aucun module, module non mobilisé, rien journalisé ;
  - décision journalisée (sans la précision, avec la fonction), notification au seul PCF concerné, lecture par
    l'autorité, les PCF, le PCO (son module seulement), refus au PCF d'un module non mobilisé, à un citoyen et hors du
    territoire, champ du plan, lignes de la main courante pour l'autorité et pour deux PCO ;
  - exercice marqué, plan levé (409, registre toujours lisible), section du rapport et de la chronologie, PDF avec la
    précision, PDF d'un rapport sans la clé.
- Front : `npx tsc -b --noEmit` sans erreur, `npm run lint` toujours 20 avertissements, `npm run build` réussi, parité
  des clés fr/ar vérifiée.
- Suite complète : **655 passed, 4 skipped** (7 min 31).

## Choix de l'application (aucun texte ne règle ces points)

- La liste des motifs de décision.
- Qui décide (le PCF d'un module mobilisé) et qui lit (voir les droits).
- La main courante ne reprend pas la précision dictée, comme pour les messages entre PCF ; le rapport de levée la
  reprend, comme il reprend les précisions des réquisitions.
- Seuls les PCF des autres modules concernés sont prévenus.

## Points à faire valider

1. Le PCO lit les décisions qui concernent son module (registre et main courante). Pour les messages entre PCF, un PCO
   ne lit rien : faut-il le même refus ici ?
2. Le rapport de levée reprend la précision dictée de chaque décision. La main courante ne la reprend pas.
3. Faut-il aussi prévenir les PCO des modules concernés, ou l'autorité du plan ?
4. La liste des motifs est à relire.
5. Intégration (tâche 12) : `DECISION_PCF` est ajouté à la fin de `Evenement`, comme `DECISION_AUTORITE_ENGLOBANTE`
   (suite-3) : les deux seront gardés.
