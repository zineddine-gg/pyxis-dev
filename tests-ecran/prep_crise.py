"""Démo B : crise en direct (thème 1), puis agent en service et GPS du PCO accepté, pour que les points bougent."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import theme1_crise  # noqa: E402
from commun import APC, ErreurPreparation, agent, lancer, pco  # noqa: E402


def preparer(api):
    r = theme1_crise.preparer(api)
    api.etape("l'agent du module 1 confirme son appel ; le PCO accepte le GPS")
    appels = api.get("/api/agents/moi/appels", agent(1))
    if not appels:
        raise ErreurPreparation("l'agent du module 1 n'a pas reçu l'appel du plan.")
    api.post(f"/api/participations/{appels[0]['id']}/confirmer", agent(1))
    api.put("/api/postes-commandement/accord-position", pco(1), {"accord": True})
    api.etape("plan C3 (risques climatiques) sans évacuation : l'anomalie que le contrôle IA doit trouver")
    api.post("/api/plans", APC, {"type_code": "C3", "motif": "Essai : vents violents sur la commune.", "exercice": False})
    return r


if __name__ == "__main__":
    sys.exit(lancer("démo B, crise en direct et GPS", preparer))
