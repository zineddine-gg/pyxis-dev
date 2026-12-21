"""CADM : change d'un coup les mots de passe des comptes de démonstration (adresses @cadm.dz).

Lancer depuis ~/cadm/backend :  .venv/bin/python ~/cadm-outils/changer_mdp_demo.py
Les mots de passe se tapent au clavier (rien ne s'affiche, rien n'est gardé dans l'historique).
Les comptes créés par d'autres personnes (adresses qui ne finissent pas par @cadm.dz) ne sont pas touchés.
Toutes les sessions ouvertes de ces comptes sont fermées.
"""
import getpass
import os
import sys
from pathlib import Path

BACKEND = Path(os.environ.get("CADM_BACKEND", Path.home() / "cadm" / "backend")).resolve()
sys.path.insert(0, str(BACKEND))
os.chdir(BACKEND)

from sqlalchemy import select  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.database import new_session  # noqa: E402
from app.core.security import hash_password, invalider_jetons  # noqa: E402
from app.modules.auth.models import User  # noqa: E402


def demander(libelle: str) -> str:
    while True:
        a = getpass.getpass(f"{libelle} (10 caractères au moins) : ")
        if len(a) < 10:
            print("Trop court, recommencez.")
            continue
        if getpass.getpass("Retapez-le : ") != a:
            print("Les deux ne sont pas pareils, recommencez.")
            continue
        return a


def main() -> None:
    admin = get_settings().seed_admin_email.lower()
    db = new_session()
    comptes = db.scalars(select(User).where(User.email.like("%@cadm.dz"))).all()
    if not comptes:
        raise SystemExit(f"Aucun compte @cadm.dz dans la base ({BACKEND}/.env). Rien n'est changé.")
    print(f"{len(comptes)} comptes @cadm.dz trouvés, dont l'administrateur {admin}.")
    mdp_admin = demander(f"Nouveau mot de passe de l'administrateur {admin}")
    mdp_demo = demander("Nouveau mot de passe commun des autres comptes @cadm.dz")
    if mdp_demo == mdp_admin:
        raise SystemExit("Prenez deux mots de passe différents. Rien n'est changé.")
    print("Changement en cours (environ une minute)…")
    for i, u in enumerate(comptes, 1):
        u.mot_de_passe_hash = hash_password(mdp_admin if u.email.lower() == admin else mdp_demo)
        invalider_jetons(u)
        if i % 50 == 0:
            print(f"  {i}/{len(comptes)}")
    db.commit()
    db.close()
    print(f"Terminé : {len(comptes)} comptes changés, leurs sessions ouvertes sont fermées.")


if __name__ == "__main__":
    main()
