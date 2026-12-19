"""Suite 10, tâche 70 : met à jour la copie locale des niveaux ThinkHazard (GFDRR) de Béjaïa.

L'application lit seulement la copie locale (`app/modules/zone_evacuation_ia/thinkhazard_bejaia.json`) : elle marche
sans internet. Ce script, lancé à la main sur une machine qui a internet, relit l'API publique (sans compte) et réécrit
la copie avec la date du jour. Licence CC-BY : « ThinkHazard (GFDRR) », à citer avec l'année des données.

    python scripts/maj_thinkhazard.py              # réécrit la copie locale
    python scripts/maj_thinkhazard.py --verifier   # affiche les niveaux reçus sans rien écrire
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.modules.zone_evacuation_ia.thinkhazard import FICHIER, lire_reponse_api  # noqa: E402

URL = "https://thinkhazard.org/en/report/{code}.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--verifier", action="store_true", help="afficher sans écrire")
    args = parser.parse_args()
    copie = json.loads(FICHIER.read_text(encoding="utf-8"))
    code = copie["division_code"]
    reponse = httpx.get(URL.format(code=code), timeout=30)
    reponse.raise_for_status()
    niveaux = lire_reponse_api(reponse.json())
    for alea, niveau in sorted(niveaux.items()):
        print(f"{alea} : {niveau or 'pas de donnée'}")
    if args.verifier:
        return 0
    copie["niveaux"] = niveaux
    copie["recupere_le"] = date.today().isoformat()
    FICHIER.write_text(json.dumps(copie, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Copie locale mise à jour : {FICHIER}")
    print("Vérifiez l'année des données sur https://thinkhazard.org et corrigez « annee_donnees » si elle a changé.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
