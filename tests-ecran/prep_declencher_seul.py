"""Bouton « Déclencher un plan » du P/APC et du wali (20/12), El Kseur.

Prépare : un plan RÉEL « C3 » déjà déclenché à El Kseur par le P/APC (son type doit apparaître grisé dans la fenêtre :
un seul plan par type). Aucune demande en attente : le P/APC et le wali déclenchent SEULS. Données d'essai seulement.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from commun import APC, Api, lancer  # noqa: E402

TITRE = "bouton Déclencher un plan (P/APC et wali, El Kseur)"


def preparer(api: Api) -> dict:
    api.verifier_base_propre(APC)
    api.etape("plan réel C3 déjà déclenché à El Kseur (son type sera grisé dans la fenêtre)")
    plan = api.post("/api/plans", APC, {"type_code": "C3", "motif": "Essai : plan déjà en cours avant le test.",
                                        "gravite": "normale"})
    return {"plan C3 déjà en cours": plan["reference"]}


if __name__ == "__main__":
    sys.exit(lancer(TITRE, preparer))
