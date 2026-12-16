"""Démo C : relèvement d'une inondation (thème 3), puis exercice et cellule de veille (thème 4), sur la même base."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import theme3_releve, theme4_exercice_veille  # noqa: E402,E401
from commun import lancer  # noqa: E402


def preparer(api):
    r = theme3_releve.preparer(api)
    # Le plan C2 du thème 3 est voulu : le thème 4 ajoute un exercice d'un autre type (C4).
    api.verifier_base_propre = lambda *a, **k: None
    r.update(theme4_exercice_veille.preparer(api))
    return r


if __name__ == "__main__":
    sys.exit(lancer("démo C, exercice, veille et relèvement", preparer))
