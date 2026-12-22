# Tâche 102 : les exercices

Branche `suite13-102-exercices`, partie de `main` (`0d01fb1`). `main` n'est pas touché. Décret 19-59, art. 47 et 48.

## Ce qui change

- **Chaque exercice fini laisse un rapport** (« REX-0001 »), même sans plan déclenché : déroulement heure par heure, note,
  raison de l'arrêt, plans déclenchés s'il y en a. Il se lit sur les pages « Exercices » et « Rapports », et en PDF.
- **Destinataire** (art. 48) : le wali pour une commune, le ministre pour une wilaya, ou leur représentant. Sans compte pour le
  recevoir, l'autorité est prévenue de le transmettre par ses canaux.
- **Interruption** : l'autorité choisit pourquoi (le réel d'abord, sécurité, météo, moyens, autre avec précision dictée). La
  raison va dans le rapport et dans l'avis envoyé aux acteurs.
- **Note** : calculée dès la fin de l'exercice. Si le pilote la recalcule, le rapport suit.
- **Aucun exercice dans l'année** : l'autorité et le SG sont prévenus une fois en janvier et une fois en octobre, avec
  l'événement existant `EXERCICE_RAPPEL`. Le wali et le SG de la wilaya voient la liste des communes sans exercice.

## Tests

- Nouveau : `tests/test_suite13_exercices.py` (18 tests).
- Lancés avec les 14 fichiers voisins : **191 réussis, 0 échec** (188 au premier passage ; 3 oublis de documentation et
  d'arabe corrigés puis relancés avec succès). `tsc` propre, `lint` : les 3 avertissements déjà là. Pas essayé dans un
  vrai navigateur.

## Points à valider

1. **Ce qui compte comme un exercice de l'année** : programmé à une date à venir, en cours, ou terminé. Un exercice annulé,
   interrompu, ou dont la date est passée sans lancement ne compte pas. Un plan d'exercice déclenché directement compte.
2. **Un exercice par territoire** : une commune n'est pas « couverte » par l'exercice de sa wilaya.
3. **Premier envoi** : si la mise à jour est installée en janvier, tous les territoires sans exercice qui ont un compte
   reçoivent l'avis le jour même.
4. **Date de transmission** : notée pour les rapports de levée (tâche 103), pas pour les rapports d'exercice.
5. **Anciens exercices** : leur rapport se crée quand on l'ouvre. Personne n'est prévenu pour ceux-là.

## Fichiers partagés modifiés

`backend/app/core/database.py`, `backend/app/core/messages_ar.py` (à la fin), `backend/app/main.py`, `backend/app/tasks.py`,
`frontend/src/application/i18n/index.ts`, `frontend/src/application/notifications.ts`.
