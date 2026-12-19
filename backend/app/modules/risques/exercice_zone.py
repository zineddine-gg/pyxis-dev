"""Relecture des lots 0-1 (18/12) : une zone du référentiel est réelle, même pendant un exercice.

Choix de l'application (aucun texte) : interdire une zone prévient de vrais citoyens et la publie sur la carte publique
(`interdiction.py`). Pendant un exercice lancé sur un territoire qui recoupe celui de la zone, rien ne relie une demande
d'interdiction à un signalement ou à un plan : le serveur ne peut pas savoir si elle vient du jeu. La demande de la
Protection civile (`demander`) et la fermeture directe par le module 2 (`changer_etat` vers « interdite ») doivent alors
être confirmées comme RÉELLES (case à cocher). Sans cette confirmation : 409, avec le renvoi vers le périmètre de
sécurité de la coordination, qui est marqué « EXERCICE » et ne touche pas aux citoyens. Hors exercice, rien ne change.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError

MESSAGE_FERMETURE_REELLE = (
    "Un exercice est en cours sur ce territoire : une zone du référentiel est réelle (carte publique, citoyens "
    "prévenus). Pour l'exercice, fermez le lieu par le périmètre de sécurité de la coordination (marqué « EXERCICE ») ; "
    "pour une vraie fermeture, confirmez qu'elle est réelle."
)


def exercice_en_cours_sur_zone(db: Session, zone) -> bool:
    from app.modules.exercices.models import ExerciceProgramme
    from app.modules.exercices.service import territoires_recoupes

    if zone.territoire is None:
        return False
    ids = territoires_recoupes(db, zone.territoire)
    return db.scalars(select(ExerciceProgramme.id).where(
        ExerciceProgramme.territoire_id.in_(ids), ExerciceProgramme.statut == "lance",
        ExerciceProgramme.termine_le.is_(None),
    )).first() is not None


def exiger_fermeture_reelle(db: Session, zone, reelle: bool) -> None:
    """409 si un exercice est en cours sur un territoire qui recoupe celui de la zone et que la fermeture n'est pas
    confirmée comme réelle."""
    if not reelle and exercice_en_cours_sur_zone(db, zone):
        raise ConflictError(MESSAGE_FERMETURE_REELLE)
