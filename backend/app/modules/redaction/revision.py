"""Révision du plan ORSEC (décret exécutif n° 19-59, art. 46 et 48) : rappel au secrétaire général.

- Le plan en vigueur doit être révisé au moins tous les deux ans (plan communal) ou cinq ans (plan de wilaya), art. 46.
- Le secrétaire général reçoit un rappel tous les six mois, et plus tôt si l'échéance légale approche (un mois avant),
  pour ne jamais la dépasser. Pas de rappel quand une révision est déjà ouverte (nouvelle version en rédaction ou
  soumise).
- Les rapports de levée et d'exercice sont rattachés au plan en vigueur au moment de la levée (art. 48) : le
  secrétaire général s'en sert pour la révision.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access.permissions import RoleCode
from app.core.database import atomic
from app.modules.auth.repository import UserRepository
from app.modules.hors_ligne.service import utc
from app.modules.journal.service import journaliser
from app.modules.notifications.service import Evenement, notifier
from app.modules.redaction.models import PlanOrsec

# Délai légal de révision (art. 46) : en années, selon le niveau du plan.
DELAI_LEGAL_ANS = {"commune": 2, "wilaya": 5}
INTERVALLE_RAPPEL = timedelta(days=182)  # tous les six mois
PREAVIS = timedelta(days=30)  # dernier rappel un mois avant l'échéance légale
ETATS_REVISION_OUVERTE = ("en_redaction", "soumis", "vise_attente")


def _ajouter_ans(d: datetime, ans: int) -> datetime:
    try:
        return d.replace(year=d.year + ans)
    except ValueError:  # 29 février
        return d.replace(year=d.year + ans, day=28)


def echeance_legale(plan: PlanOrsec) -> datetime | None:
    """Date avant laquelle le plan en vigueur doit être révisé (art. 46)."""
    if plan.etat != "en_vigueur" or plan.en_vigueur_le is None:
        return None
    return _ajouter_ans(utc(plan.en_vigueur_le), DELAI_LEGAL_ANS.get(plan.niveau, 2))


def prochain_rappel(plan: PlanOrsec) -> datetime | None:
    """Six mois après le dernier rappel (ou l'entrée en vigueur), et au plus tard un mois avant l'échéance légale.

    Date à laquelle le rappel devient dû (elle peut être passée si la tâche périodique ne l'a pas encore envoyé).
    """
    echeance = echeance_legale(plan)
    if echeance is None:
        return None
    depuis = utc(plan.rappel_revision_le or plan.en_vigueur_le)
    dates = [depuis + INTERVALLE_RAPPEL]
    if echeance - PREAVIS > depuis:
        dates.append(echeance - PREAVIS)
    return min(dates)


def _date(d: datetime) -> str:
    return d.strftime("%d/%m/%Y")


class RevisionService:
    def __init__(self, db: Session):
        self.db = db
        self.users = UserRepository(db)

    def _revision_ouverte(self, plan: PlanOrsec) -> bool:
        return self.db.scalar(
            select(PlanOrsec.id).where(
                PlanOrsec.territoire_id == plan.territoire_id, PlanOrsec.etat.in_(ETATS_REVISION_OUVERTE)
            ).limit(1)
        ) is not None

    def rappeler(self, maintenant: datetime | None = None) -> list[PlanOrsec]:
        """Envoie les rappels dus ; renvoie les plans concernés. Appelé par les tâches périodiques."""
        maintenant = maintenant or datetime.now(UTC)
        rappeles: list[PlanOrsec] = []
        plans = self.db.scalars(select(PlanOrsec).where(PlanOrsec.etat == "en_vigueur")).all()
        for plan in plans:
            prochain = prochain_rappel(plan)
            if prochain is None or prochain > maintenant or self._revision_ouverte(plan):
                continue
            echeance = echeance_legale(plan)
            assert echeance is not None
            sgs = self.users.active({RoleCode.SECRETAIRE_GENERAL}, territoire_ids={plan.territoire_id})
            if not sgs:
                # Aucun secrétaire général actif : le rappel n'est pas compté comme envoyé, il repartira dès
                # qu'un compte sera créé ou réactivé.
                continue
            depasse = echeance <= maintenant
            ans = DELAI_LEGAL_ANS.get(plan.niveau, 2)
            message = (
                f"Révision du plan ORSEC {plan.libelle} : en vigueur depuis le {_date(utc(plan.en_vigueur_le))}. "
                + (
                    f"Le délai de révision de {ans} ans (décret 19-59, art. 46) est dépassé depuis le {_date(echeance)} : "
                    "ouvrez une nouvelle version sans attendre."
                    if depasse
                    else f"À réviser au plus tard le {_date(echeance)} (décret 19-59, art. 46 : tous les {ans} ans au moins). "
                    "Les rapports de levée et d'exercice rattachés au plan servent à la révision (art. 48)."
                )
            )
            with atomic(self.db):
                plan.rappel_revision_le = maintenant
                notifier(self.db, sgs, Evenement.REVISION_PLAN, message, "plan_orsec", plan.id)
                journaliser(
                    self.db, None, "RAPPEL_REVISION_PLAN", "plan_orsec", plan.id,
                    echeance=echeance.date().isoformat(), depasse=depasse, destinataires=[u.id for u in sgs],
                )
            rappeles.append(plan)
        return rappeles
