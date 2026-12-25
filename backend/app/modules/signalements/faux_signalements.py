"""Faux signalements : ce qui compte contre un auteur, et quand l'administrateur est prévenu (25/12, décision du chef
de projet ; seuil et limite réglables, choix de l'application).

Au rejet, la Protection civile dit si c'était une erreur de bonne foi (jamais comptée : personne ne doit hésiter à
signaler) ou une fausse alerte volontaire. À partir du seuil, l'administrateur de la wilaya reçoit UNE notification qui
nomme les auteurs ; il lit les preuves et décide : bannir ou ignorer. Rien n'est jamais banni automatiquement.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.exceptions import DomainError
from app.modules.auth.models import User
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.signalements.models import DossierFauxSignalements, Signalement
from app.modules.territoires.models import Territoire
from app.modules.territoires.repository import TerritoireRepository

BONNE_FOI, VOLONTAIRE = "bonne_foi", "volontaire"
NATURES_REJET: dict[str, str] = {
    BONNE_FOI: "Erreur de bonne foi",
    VOLONTAIRE: "Fausse alerte volontaire",
}
A_TRAITER, IGNORE, BANNI = "a_traiter", "ignore", "banni"
NOMS_MAX = 5


class TropDeSignalementsError(DomainError):
    status_code = 429


def verifier_debit(db: Session, auteur: User, maximum: int) -> None:
    """Au plus `maximum` signalements par heure pour un citoyen (0 : pas de limite). Le message garde les numéros
    d'urgence : la personne peut toujours appeler."""
    if not maximum or auteur.role_code != RoleCode.CITOYEN:
        return
    recents = db.scalar(select(func.count(Signalement.id)).where(
        Signalement.auteur_id == auteur.id, Signalement.cree_le > datetime.now(UTC) - timedelta(hours=1),
        Signalement.exercice.is_not(True),
    ))
    if recents >= maximum:
        raise TropDeSignalementsError(
            f"Vous avez déjà envoyé {maximum} signalements en une heure. Réessayez plus tard. "
            "Urgence : appelez le 14 ou le 1021."
        )


def volontaires(db: Session, auteurs: Iterable[int], perimetre: set[int]) -> dict[int, int]:
    """Fausses alertes volontaires de chaque auteur dans la wilaya. Plusieurs envois pour la même fausse catastrophe
    (une même carte) comptent une fois."""
    auteurs = list(auteurs)
    if not auteurs or not perimetre:
        return {}
    carte = func.coalesce(Signalement.principal_id, Signalement.id)
    lignes = db.execute(
        select(Signalement.auteur_id, func.count(func.distinct(carte)))
        .where(Signalement.auteur_id.in_(auteurs), Signalement.commune_id.in_(perimetre),
               Signalement.nature_rejet == VOLONTAIRE, Signalement.exercice.is_not(True))
        .group_by(Signalement.auteur_id)
    )
    return {auteur: n for auteur, n in lignes}


def dossier_de(db: Session, auteur_id: int, wilaya_id: int) -> DossierFauxSignalements | None:
    return db.scalar(select(DossierFauxSignalements).where(
        DossierFauxSignalements.auteur_id == auteur_id, DossierFauxSignalements.wilaya_id == wilaya_id))


def _noms(users: list[User]) -> str:
    noms = [u.nom_complet for u in users]
    if len(noms) > NOMS_MAX:
        return ", ".join(noms[:NOMS_MAX]) + f" (+{len(noms) - NOMS_MAX})"
    return ", ".join(noms)


def signaler_a_l_admin(db: Session, commune: Territoire | None, auteurs: Iterable[User], seuil: int) -> list[User]:
    """Après un rejet « fausse alerte volontaire » : ouvre (ou rouvre) le dossier des auteurs qui atteignent le seuil
    et prévient l'administrateur de la wilaya, une seule fois par nouvelle fausse alerte. Renvoie les auteurs signalés."""
    from app.modules.donnees_personnelles.service import admins_de

    territoires = TerritoireRepository(db)
    wilaya = territoires.wilaya_of(commune) if commune is not None else None
    if wilaya is None:
        return []
    db.flush()
    uniques = {u.id: u for u in auteurs if u.role_code == RoleCode.CITOYEN and u.actif}
    nombres = volontaires(db, uniques, territoires.descendant_ids(wilaya))
    signales: list[User] = []
    for user_id, user in uniques.items():
        n = nombres.get(user_id, 0)
        if n < seuil:
            continue
        dossier = dossier_de(db, user_id, wilaya.id)
        if dossier is None:
            db.add(DossierFauxSignalements(auteur_id=user_id, wilaya_id=wilaya.id, nombre=n))
        elif n > dossier.nombre:
            dossier.etat, dossier.nombre, dossier.alerte_le = A_TRAITER, n, datetime.now(UTC)
        else:
            continue
        signales.append(user)
    if signales:
        db.flush()
        if len(signales) == 1:
            texte = (
                f"{_noms(signales)} fait de fausses alertes volontaires (confirmé par la Protection civile). "
                "Lisez les preuves, puis décidez : bannir ou ignorer."
            )
        else:
            texte = (
                f"Ces comptes font de fausses alertes volontaires (confirmé par la Protection civile) : "
                f"{_noms(signales)}. Lisez les preuves, puis décidez : bannir ou ignorer."
            )
        notifier(db, admins_de(db, wilaya.id), Evenement.FAUX_SIGNALEMENTS, texte, "faux_signalements", signales[0].id)
        journaliser(db, None, "FAUX_SIGNALEMENTS_A_TRAITER", "utilisateur", signales[0].id,
                    comptes=[u.id for u in signales])
    return signales
