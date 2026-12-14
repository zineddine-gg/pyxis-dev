"""En-tête Content-Disposition d'un fichier à télécharger.

Un nom comme « ORSEC-BÉJAÏA-V1.pdf » partait tel quel dans l'en-tête, en latin-1 (non conforme ; un nom hors
latin-1, en arabe par exemple, aurait donné une erreur 500) : le client de test refusait l'export PDF du plan de
wilaya (suite 4, tâche 25, relevé par le kit de test). Le nom est donné deux fois (RFC 6266) : en ASCII, et en
UTF-8 encodé (filename*).
"""

import unicodedata
from urllib.parse import quote


def piece_jointe(nom: str) -> dict[str, str]:
    ascii_ = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode("ascii")
    ascii_ = "".join(c for c in ascii_ if c.isprintable() and c not in '"\\') or "fichier"
    valeur = f'attachment; filename="{ascii_}"'
    if ascii_ != nom:
        valeur += f"; filename*=UTF-8''{quote(nom, safe='')}"
    return {"Content-Disposition": valeur}
