"""Suite 12, tâche 94 : données de départ au premier démarrage par Docker (service « donnees » de docker-compose.yml).

Sur une base neuve, lance dans l'ordre scripts/donnees_serveur.py (comptes, désignations, moyens) puis
scripts/plan_serveur.py (plans ORSEC de la commune d'El Kseur et de la wilaya de Béjaïa portés « en vigueur »).
Aux démarrages suivants, ne fait rien : un plan est déjà en vigueur, ou la base a déjà servi.

    python scripts/premier_demarrage.py --csv /app/comptes/comptes_serveur.csv

Sort toujours avec le code 0 (sauf erreur de connexion à la base) : un souci dans les données ne doit pas empêcher
l'application de démarrer. Le résultat est écrit dans la console (docker compose logs donnees) et dans le fichier
etat_donnees.txt à côté du CSV.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
if str(DOSSIER) not in sys.path:
    sys.path.insert(0, str(DOSSIER))

import donnees_serveur as ds  # noqa: E402

TABLE_PLANS = "plans_orsec_redaction"


def etat_base(url: str) -> dict[str, int]:
    """Plans ORSEC en vigueur, plans ORSEC tous états, lignes d'activité (tables absentes : 0)."""
    from sqlalchemy import inspect, text

    lecture = ds.moteur_lecture(url)
    try:
        presentes = set(inspect(lecture).get_table_names())
        with lecture.connect() as c:
            if TABLE_PLANS in presentes:
                en_vigueur = c.execute(text(f"SELECT COUNT(*) FROM {TABLE_PLANS} WHERE etat = 'en_vigueur'")).scalar_one()
                plans = c.execute(text(f"SELECT COUNT(*) FROM {TABLE_PLANS}")).scalar_one()
            else:
                en_vigueur = plans = 0
        activite = sum(ds.activite(lecture).values())
    finally:
        lecture.dispose()
    return {"en_vigueur": en_vigueur, "plans": plans, "activite": activite}


def decider(etat: dict[str, int], mot_de_passe: str) -> str | None:
    """Raison de ne rien faire, ou None s'il faut remplir la base."""
    if etat["en_vigueur"]:
        return "Base déjà prête (plan ORSEC en vigueur) : rien à faire."
    if etat["activite"]:
        return "La base a déjà servi (signalements, plans déclenchés…) : rien n'est ajouté."
    if etat["plans"]:
        return ("Un plan ORSEC est déjà commencé sans être en vigueur (premier remplissage interrompu ?) : rien n'est "
                "ajouté. Pour repartir de zéro : docker compose down -v, puis relancer.")
    if not mot_de_passe:
        return ("DONNEES_MOT_DE_PASSE est vide dans .env : seuls l'administrateur et les référentiels sont créés. "
                "Remplir la ligne puis : docker compose run --rm donnees")
    return None


def lancer(script: str, *args: str) -> int:
    print(f"--- {script} {' '.join(args)}".rstrip(), flush=True)
    return subprocess.call([sys.executable, str(DOSSIER / script), *args], cwd=DOSSIER.parent)


def noter(csv: Path, message: str) -> None:
    print(message, flush=True)
    try:
        csv.parent.mkdir(parents=True, exist_ok=True)
        horodatage = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        (csv.parent / "etat_donnees.txt").write_text(f"{horodatage} : {message}\n", encoding="utf-8")
    except OSError:
        pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--csv", type=Path, default=Path.home() / "comptes_serveur.csv",
                        help="fichier des comptes créés (sans mot de passe)")
    args = parser.parse_args(argv)

    os.environ["SEED_DEMO_DATA"] = "false"
    from app.core.config import get_settings

    get_settings.cache_clear()
    url = get_settings().database_url
    # Base neuve : les tables n'existent pas encore ; l'application les crée au premier passage (scripts ci-dessous).
    raison = decider(etat_base(url), ds.lire_env("DONNEES_MOT_DE_PASSE"))
    if raison:
        noter(args.csv, raison)
        return 0

    code = lancer("donnees_serveur.py", "--csv", str(args.csv))
    if code == 0:
        code = lancer("plan_serveur.py")
    if code == 0:
        noter(args.csv, "Données de départ créées : comptes, désignations, moyens et plans ORSEC en vigueur. "
                        f"Liste des comptes (sans mot de passe) : {args.csv.name}.")
    else:
        noter(args.csv, f"ÉCHEC du remplissage (code {code}) : voir « docker compose logs donnees ». L'application "
                        "démarre quand même.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
