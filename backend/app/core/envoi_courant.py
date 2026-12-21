"""Suite 12, tâche 95 : action faite hors ligne en cours de traitement (tous les comptes).

Le filtre des envois différés (`app/modules/hors_ligne/differe.py`) pose ici, pour la durée de la requête, l'identifiant
de l'action, son heure réelle et le fait qu'elle a attendu le réseau. `journaliser` les recopie dans chaque ligne du
journal écrite par cette requête : le journal garde l'heure réelle de l'action, même envoyée des heures plus tard.
"""

from contextvars import ContextVar

ENVOI_COURANT: ContextVar[dict | None] = ContextVar("cadm_envoi_courant", default=None)
