"""L4 (EQ02-453, tâche C) : contrôle des moyens de l'inventaire (décret 19-59, art. 46 al. 3 :
« Les ressources recensées doivent être disponibles et opérationnelles à tout moment. » Le contrôle périodique est le
moyen choisi par l'application pour le vérifier).

Choix de l'application (le texte ne fixe ni fréquence ni forme) :
- chaque moyen porte la date de son dernier contrôle, saisie par le PCO ou le directeur (PCF) de son module ;
- un moyen est « à contrôler » s'il n'a jamais été contrôlé ou si son dernier contrôle date de plus de N mois
  (N réglé par l'administrateur, `Parametres.controle_moyens_mois`, 6 par défaut) ;
- tâche périodique : le directeur du module sur le territoire du moyen (à défaut celui de la wilaya) reçoit un rappel,
  une notification par module et par territoire qui liste les moyens concernés ; un moyen n'est rappelé qu'une fois
  par période de N mois (colonne `controle_rappel_le`, remise à zéro par un nouveau contrôle). Rien n'est compté ni
  journalisé si aucun directeur n'est trouvé ;
- le document du plan ORSEC (fiche 09) liste les moyens indisponibles et ceux qui ne sont pas contrôlés à temps.
"""

from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import UTC, date, datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.journal.service import journaliser
from app.modules.moyens.models import Moyen
from app.modules.organismes.models import Organisme

DELAI_DEFAUT_MOIS = 6
RESERVE = "reserve"
NOMS_MAX = 5


def ajouter_mois(jour: date, mois: int) -> date:
    """`jour` décalé de `mois` mois (négatif : en arrière), ramené au dernier jour du mois si besoin (31/08 + 6 mois =
    28 ou 29/02)."""
    total = jour.year * 12 + (jour.month - 1) + mois
    annee, m = divmod(total, 12)
    return date(annee, m + 1, min(jour.day, calendar.monthrange(annee, m + 1)[1]))


def aujourd_hui_algerie() -> date:
    from app.modules.designations.horloge import date_reelle

    return date_reelle()


def delai_mois(db: Session) -> int:
    from app.modules.plans.repository import PlanRepository

    return PlanRepository(db).parametres().controle_moyens_mois or DELAI_DEFAUT_MOIS


def echeance(controle_le: date | None, mois: int) -> date | None:
    """Jour à partir duquel le contrôle est trop ancien (vide si le moyen n'a jamais été contrôlé)."""
    return ajouter_mois(controle_le, mois) if controle_le is not None else None


def a_controler(controle_le: date | None, mois: int, aujourd_hui: date | None = None) -> bool:
    """Jamais contrôlé, ou contrôlé il y a plus de `mois` mois."""
    if controle_le is None:
        return True
    return (aujourd_hui or aujourd_hui_algerie()) > ajouter_mois(controle_le, mois)


def raison_signalement(m: Moyen, mois: int, aujourd_hui: date | None = None) -> str | None:
    """Fiche 09 du document du plan : « indisponible » d'abord, puis « jamais_controle » ou « controle_depasse »."""
    if m.etat == "indisponible":
        return "indisponible"
    if m.controle_le is None:
        return "jamais_controle"
    if a_controler(m.controle_le, mois, aujourd_hui):
        return "controle_depasse"
    return None


class ControleMoyensService:
    def __init__(self, db: Session):
        self.db = db
        self.users = UserRepository(db)

    def _directeurs(self, module_id: int, territoire_id: int | None) -> list[User]:
        """Directeur du module sur le territoire du moyen, à défaut celui de la wilaya (territoire parent)."""
        if territoire_id is None:
            return []
        from app.modules.territoires.models import Territoire

        territoire = self.db.get(Territoire, territoire_id)
        for tid in [territoire_id] + ([territoire.parent_id] if territoire is not None and territoire.parent_id else []):
            directeurs = self.users.active({RoleCode.DIRECTEUR_MODULE}, {module_id}, {tid})
            if directeurs:
                return directeurs
        return []

    def rappeler(self, now: datetime | None = None) -> list[tuple[int, int]]:
        """Rappels dus : [(module_id, territoire_id)] des groupes rappelés."""
        from app.modules.notifications.service import Evenement, notifier

        now = now or datetime.now(UTC)
        mois = delai_mois(self.db)
        from app.modules.designations.horloge import date_de

        aujourd_hui = date_de(now)
        limite_controle = ajouter_mois(aujourd_hui, -mois)
        moyens = self.db.scalars(
            select(Moyen)
            .join(Organisme, Moyen.organisme_id == Organisme.id)
            .where(
                Organisme.module_id.is_not(None),
                Moyen.territoire_id.is_not(None),
                or_(Moyen.controle_le.is_(None), Moyen.controle_le <= limite_controle),
            )
            .order_by(Moyen.territoire_id, Moyen.designation)
        )
        groupes: dict[tuple[int, int], list[Moyen]] = defaultdict(list)
        for m in moyens:
            # Contrôle exactement à l'échéance : pas encore « plus de N mois ». Un rappel par période de N mois.
            if not a_controler(m.controle_le, mois, aujourd_hui):
                continue
            if m.controle_rappel_le is not None and aujourd_hui <= ajouter_mois(date_de(m.controle_rappel_le), mois):
                continue
            groupes[(m.organisme.module_id, m.territoire_id)].append(m)
        envoyes: list[tuple[int, int]] = []
        with atomic(self.db):
            for (module_id, territoire_id), liste in groupes.items():
                directeurs = self._directeurs(module_id, territoire_id)
                if not directeurs:
                    continue
                module = liste[0].organisme.module_ref
                lieu = liste[0].territoire.nom if liste[0].territoire else liste[0].commune
                noms = ", ".join(m.designation for m in liste[:NOMS_MAX]) + (
                    f" et {len(liste) - NOMS_MAX} autre(s)" if len(liste) > NOMS_MAX else "")
                message = (
                    f"Moyens à contrôler — module {module.numero if module else '?'}, {lieu} : {len(liste)} moyen(s) "
                    f"jamais contrôlé(s) ou contrôlé(s) il y a plus de {mois} mois ({noms}). Indiquez la date du "
                    "contrôle dans l'écran « Moyens »."
                )
                notifier(self.db, directeurs, Evenement.RAPPEL_CONTROLE_MOYENS, message, "moyen", liste[0].id)
                for m in liste:
                    m.controle_rappel_le = now
                journaliser(self.db, None, "MOYENS_RAPPEL_CONTROLE", "moyen", liste[0].id,
                            module=module.numero if module else None, territoire=lieu, moyens=[m.id for m in liste],
                            delai_mois=mois, destinataires=[u.id for u in directeurs])
                envoyes.append((module_id, territoire_id))
        return envoyes
