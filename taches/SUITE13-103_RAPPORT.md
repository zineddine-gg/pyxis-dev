# Tâche 103 : le rapport de levée que personne ne recevait

Branche `suite13-103-rapport-destinataire`, partie de `main` (`0d01fb1`). `main` n'est pas touché. Décret 19-59, art. 33, 40
et 48.

## Ce qui change

- **Aucun compte pour le destinataire** (wali pour une commune, ministre pour une wilaya) : l'autorité du plan, et son
  représentant s'il y en a un, reçoit « Rapport de levée … à transmettre par vos canaux ».
- **Date de transmission** : sur la page « Rapports », le rapport porte l'étiquette « À transmettre ». L'autorité note la date
  où elle l'a transmis ; elle peut la corriger, le journal garde les deux. Pas de date future, ni avant le rapport.
- Le PDF du rapport dit la même chose : « à transmettre », ou « transmis le … ».
- **Représentant du destinataire** : il reçoit maintenant le rapport en même temps que le wali. Pour qu'il puisse l'ouvrir, il
  a le droit de lire les rapports **pendant sa délégation**, sur le territoire délégué seulement.

## Tests

- Nouveau : `tests/test_suite13_rapport_destinataire.py` (6 tests).
- Lancés avec les 15 fichiers voisins : **176 réussis, 0 échec**. `tsc` propre. Pas essayé dans un vrai navigateur.

## Points à valider

1. **Droit du représentant** : pendant sa délégation, il voit tous les rapports de l'autorité, y compris les anciens. C'est le
   même droit que l'autorité, retiré dès la fin de la délégation.
2. **Anciens rapports** : l'application ne sait pas qui avait été prévenu. Ils ne sont donc pas marqués « À transmettre ».
3. **Un seul avis** : l'autorité est prévenue une fois, à la levée. L'étiquette reste ensuite jusqu'à la date notée.
4. **Titre de la notification** : « Rapport de levée reçu » devient « Rapport de levée », car il sert maintenant aux deux
   cas (`notifications/service.py` est réservé à Claude Code, je n'ai pas créé de nouvel événement).

## Fichiers partagés modifiés

`backend/app/core/database.py`, `backend/app/core/access/permissions.py`, `backend/app/core/messages_ar.py` (à la fin),
`frontend/src/application/i18n/index.ts`, `frontend/src/data/sprint3Api.ts`, `frontend/src/application/sprint3.ts`,
`frontend/src/domain/redaction.ts`.
