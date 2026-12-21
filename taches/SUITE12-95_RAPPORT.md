# Suite 12, tâche 95 : hors ligne pour tous les comptes

Demande : « ce que l'agent a, tout le monde l'a » (citoyen, PCO, PCF, P/APC, SG, wali, ministre, veille, admin).

Branche `suite12-95-hors-ligne-tous`, partie de `suite12-94-docker` (la plus récente : elle contient les tâches 92, 93
et 94). `main` et `deploiement-2112` ne sont pas touchés. Si la tâche 94 n'est pas gardée, cette branche se reprend sur
`suite12-93-secours-citoyen` sans conflit (aucun fichier commun avec la tâche 94).

## Ce que chaque compte a maintenant sans réseau

| | Avant | Maintenant |
|---|---|---|
| Lire | Agent seulement (tâches, appels, moyens, fiche du module) | **Tous les comptes** : chaque écran déjà ouvert avec le réseau se rouvre avec sa dernière copie |
| Agir | Agent (tâches, alertes au PCO, appels) et signalement du citoyen | + les **actions de suivi** de tous les comptes, mises en file et envoyées seules au retour du réseau |
| Bandeau « Hors ligne » | Écrans de l'agent | **Tous les écrans** (coque commune) : heure des données, envois en attente, refus avec motif |
| Citoyen | Signalement en file | + consignes, abris ouverts (places libres), routes coupées, communiqués, zones interdites, risques de sa commune, gardés **dès la connexion** ; numéros d'urgence 14, 17, 1055 affichés hors ligne |

Effacement inchangé : tout part à la déconnexion et au changement de compte ; **en plus**, au changement de rôle du
même compte (les copies d'un écran de PCO ne restent pas sur le téléphone d'un compte redevenu citoyen).

## Actions mises en file (par rôle)

Règle (choix de l'application) : ce qui **suit ou rend compte** part plus tard ; ce qui **décide pour la population ou
le plan** attend le réseau. Liste complète : `frontend/src/data/actionsHorsLigne.ts`.

- Tous : marquer lu (notifications, échanges), message d'échange d'information, disponibilité.
- PCO : confirmer / rejeter / corriger un signalement ; lancer une intervention, ajouter des agents, demander des
  renforts, escalade, hors de contrôle, demande de plan, clôture ; répondre aux renforts ; moyens (état, contrôle) ;
  comptes rendus ; messages de coordination ; prise en charge d'une zone interdite.
- PCF : renforts et demandes internes ; messages et décisions du PCF ; points de situation ; préparation ; demandes au
  poste de commandement ; relance des agents sans réponse ; mesures du relèvement ; occupation d'un site d'hébergement ;
  accusé de réception et anomalie d'une évacuation ; état d'une route ; départ / arrivée d'une navette.
- P/APC, wali, ministre, SG : messages, points de situation aux supérieurs, demande de plan à l'autorité supérieure.

## Décisions jamais différées (et ce que j'ai choisi)

Déclencher, lever, changer la gravité ou la phase d'un plan ; traiter une demande de plan ; alerte de l'autorité ;
bulletin de veille ; proposer / décider / refuser / lever / retirer une évacuation ; communiqués ; zones à risque ;
réquisitions ; engager ou mettre en attente un module.

- **Écran** : sans réseau, ces boutons ne gardent rien ; le message dit « cette décision n'est pas gardée pour plus tard,
  elle se prend en ligne. En urgence, prévenez par téléphone. » Le bandeau des comptes qui décident le rappelle.
- **Serveur** (double sécurité) : une de ces décisions qui arrive avec une heure d'action de plus d'une minute est
  refusée (409, motif en français et en arabe) et n'est pas appliquée.
- Raison : un plan levé ou une évacuation décidée qui arrive des heures plus tard peut ne plus correspondre à la
  situation (plan redéclenché, zone déjà évacuée).
- La rédaction du plan ORSEC (fiches, documents, visas), les exercices, les désignations et l'administration restent
  en ligne seulement (travail de bureau, risque d'écraser le travail d'un autre).

## Serveur

- Nouveau filtre `backend/app/modules/hors_ligne/differe.py`, posé sur toute l'API : une action envoyée avec
  `X-Cadm-Action` (UUID) n'est appliquée **qu'une fois** ; un renvoi reçoit **la même réponse** (acceptée ou refusée,
  même code, même corps, en-tête `X-Cadm-Rejoue`). Heures du téléphone : `X-Cadm-Fait-Le`, `X-Cadm-Envoye-Le`
  (décalage de l'horloge corrigé, même règle que l'agent).
- Refus motivé gardé ; action de plus de **48 heures** refusée ; identifiant d'un autre compte ou d'une autre action
  refusé (409) ; session expirée, délai ou erreur du serveur : rien n'est gardé, le téléphone renverra.
- Deux renvois simultanés : le second reçoit 425 (« en cours ») et réessaie seul. Serveur arrêté en plein milieu :
  au bout de 2 minutes le renvoi reçoit un refus « vérifiez à l'écran » plutôt qu'un risque de doublon.
- **Journal** : chaque ligne écrite par une action différée porte `action_id`, `differe` et `fait_le` (heure réelle).
  `app/core/envoi_courant.py` + 4 lignes dans `journaliser`.
- Nouvelle table `action_differee` (créée au démarrage). Aucune route modifiée. L'agent garde sa propre file
  (`envoi_differe`), inchangée.
- Messages arabes ajoutés dans `messages_ar.py`.

## Écrans

- `data/http.ts` : copie de chaque lecture (GET) du compte connecté, rendue si le serveur ne répond pas (plus de 400 ko
  non gardé ; au-delà de 3 Mo en tout, les plus anciennes partent). Pas gardés : assistant IA, dictée, traduction,
  pages d'administration, journal.
- `data/actionsHorsLigne.ts` : la liste des actions mises en file et des décisions jamais différées.
- Une action mise en file affiche « Pas de réseau : votre action est gardée sur l'appareil et partira seule au retour
  du réseau » et apparaît dans « Envois en attente » (heure, nom de l'action). Une action refusée au retour reste
  affichée avec le motif du serveur.
- `presentation/pro/HorsLigne.tsx` : `HorsLigneGlobal` dans la coque commune (`AppShell`), avec ses styles
  (`HorsLigneGlobal.css`, l'espace citoyen ne charge pas `pro.css`) ; pas de doublon sur les écrans de l'agent.
- Synchronisation automatique pour tout compte connecté (retour du réseau, nouvelle action, toutes les 10 s).
- 425, 429 et 503 ne sont plus pris pour des refus (aussi pour l'agent) : l'action attend et repart.
- Textes en français et en arabe : `application/i18n/suite12HorsLigne.ts` ; page « Cookies » mise à jour ; commentaire
  du service worker (inchangé sinon, `cadm-app-v2`).

## Tests

- Nouveau `test_suite12_hors_ligne_tous.py` : **9 réussis** (une seule application d'une action rejouée et heure réelle
  au journal ; envoi direct ; refus gardé à l'identique ; décision de plan refusée en différé et acceptée en ligne ;
  48 heures ; identifiant d'un autre compte / invalide ; sans en-tête ou sans session ; mêmes décisions jamais
  différées à l'écran et au serveur ; tous les comptes rattachés).
- Voisins (`test_hors_ligne`, `test_renforts`, `test_suite11_signalement_hors_ligne`, `test_echanges_information`,
  `test_suite2_arabe`, `test_suite3_securite`, `test_suite4_securite`, `test_traductions_suite5`, `test_suite12_pwa`,
  `test_pages_legales`, `test_lint_suite11`) : **142 réussis, 2 échecs déjà présents sur la branche de départ**
  (`test_pages_legales::test_chaque_texte_existe…` : clés `DPS_*` de la tâche 93 ; `test_lint_suite11::
  test_ai_assistant_is_untouched` : `dialogue.py` modifié par la tâche 93).
- Écrans : `tsc -b` sans erreur ; `oxlint` : les 2 avertissements connus d'`AssistantPage` ; `vite build` OK.
- Pas d'essai en mode avion sur un vrai téléphone depuis ici : à faire (voir ci-dessous).

## Points à valider

1. **La règle « suivre ou rendre compte part plus tard, décider attend le réseau »** et la liste des décisions jamais
   différées : manque-t-il une action, ou faut-il en retirer une ? (Par exemple « hors de contrôle » et « demande de
   plan » partent plus tard ; elles demandent, elles ne décident pas.)
2. Une intervention lancée sans réseau par le PCO ne prévient les agents qu'au retour du réseau : garder, ou la
   classer « jamais différée » ?
3. Les écrans du citoyen jamais ouverts avec le réseau n'ont pas de copie, sauf ceux préchargés à la connexion
   (consignes, abris, routes, communiqués, zones, situation, risques de sa commune). Faut-il précharger aussi des
   écrans de PCO / PCF / autorités (tableau de situation, plans en cours) ?
4. Les données personnelles copiées sur le téléphone (signalements, noms et numéros sur les écrans des PCO) sont
   effacées à la déconnexion ; un téléphone perdu **sans** déconnexion les garde. À mentionner dans la notice loi 25-11 ?
5. Essai réel : se connecter avec un compte de PCO et un de citoyen, ouvrir quelques écrans, passer en mode avion,
   faire une action de suivi, essayer de lever un plan (refusé), revenir en ligne et vérifier l'envoi et le journal.
