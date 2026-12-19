# Suite 11, tâche 86 : signalement hors ligne, envoyé au retour du réseau (point 6)

Branche `suite11-86-signalement-hors-ligne`, partie de `suite11-85-consignes-publiques`. `main` n'est pas touché.

## Serveur
- `POST /api/signalements` accepte trois champs facultatifs : `cle_envoi` (UUID créé par le téléphone), `fait_le` et
  `envoye_le` (heures du téléphone). Même règles que la file de l'agent (`hors_ligne/service.py`).
- **Pas de double envoi** : un signalement renvoyé avec la même clé par le même compte rend celui déjà créé (pas de
  deuxième signalement, pas de deuxième alerte aux modules).
- **Heure réelle** : nouvelle colonne `signalements.signale_le` = heure du téléphone corrigée de son décalage, jamais
  après la réception ; vide pour un envoi direct (`cree_le` fait foi, comme avant). Une horloge fausse ne fait jamais
  refuser un signalement. Colonnes `cle_envoi`, `signale_le` dans `_ADDED_COLUMNS`. `SignalementOut.signale_le`.
- Clé ou heure mal formée : 422 (français et arabe).

## Écran (citoyen)
- `data/fileSignalements.ts` : file dans IndexedDB (une photo ne tient pas dans le stockage local), rattachée au
  compte ; effacée à la déconnexion (téléphone partagé, comme pour l'agent).
- `application/fileSignalements.ts` : envoi direct si le serveur répond ; sinon, ou si le réseau tombe pendant
  l'envoi, le signalement entre dans la file avec sa clé et son heure. Envoi seul au retour du réseau, puis toutes les
  15 s tant qu'il en reste ; dans l'ordre ; un refus du serveur reste affiché avec son motif (rien de perdu en silence).
- Photo réduite avant la mise en file : elle l'était déjà au choix du fichier ; la photo de la caméra intégrée passe
  maintenant aussi par la réduction.
- « Mes signalements » : bloc « Signalements en attente d'envoi », chaque ligne avec « Sera envoyé dès le retour du
  réseau » (ou le motif du refus et « Retirer »), bouton « Réessayer maintenant ». Après l'envoi, le détail montre
  « Signalé le …, envoyé quand le réseau est revenu ».

## Tests
- Nouveau `test_suite11_signalement_hors_ligne.py` (3 tests : même clé = un seul signalement, heure corrigée du
  décalage, envoi direct sans heure et valeurs mal formées refusées).
- Avec `test_signalements`, `test_suite2_arabe`, `test_traductions_suite5`, `test_lint_suite11`,
  `test_suite10_citoyen`, `test_suite4_donnees_personnelles`, `test_suite3_securite` : **94 réussis**.
- Écran : `tsc -b --noEmit` sans erreur ; `oxlint` : seulement les 2 avertissements déjà présents d'`AssistantPage`.
- Pas d'essai sans réseau sur un vrai téléphone depuis ma machine : à faire chez toi (mode avion, signaler, revenir).

## Fichiers d'IA modifiés
- Aucun.

## Points à valider
- La file est effacée à la déconnexion, même s'il reste un signalement en attente (même règle que l'agent). Faut-il
  plutôt avertir avant la déconnexion ?
