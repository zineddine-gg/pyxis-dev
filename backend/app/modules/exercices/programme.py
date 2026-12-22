"""Suite 13, tâche 102 : territoires sans exercice dans l'année (décret 19-59, art. 47 : chaque plan ORSEC est testé par
des simulations « selon un programme établi, annuellement, par le wali, le président de l'assemblée populaire communale »).

Choix de l'application :
- avis en JANVIER et en OCTOBRE, une fois par mois et par territoire, à l'autorité (et à son représentant) et au
  secrétaire général, avec l'événement existant `EXERCICE_RAPPEL` ;
- un territoire est « couvert » pour l'année par un exercice programmé dont la date n'est pas passée, en cours ou terminé
  par le pilote, ou par un plan d'exercice levé dans l'année. Un exercice annulé, interrompu, ou programmé à une date
  passée sans avoir été lancé ne compte pas ;
- le wali (et son secrétaire général) voit les communes de sa wilaya sans exercice.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import DateTime, ForeignKey, Integer, UniqueConstraint, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.core.access.permissions import RoleCode
from app.core.database import Base, atomic
from app.core.exceptions import PermissionDeniedError
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.designations import horloge
from app.modules.exercices.models import ExerciceProgramme
from app.modules.notifications.service import Evenement, notifier
from app.modules.plans.destinataires import autorites_crise
from app.modules.territoires.models import Territoire

MOIS_AVIS = {1: "janvier", 10: "octobre"}


class AvisSansExercice(Base):
    """Un avis envoyé : jamais deux fois pour le même territoire, la même année et le même mois."""

    __tablename__ = "avis_sans_exercice"
    __table_args__ = (UniqueConstraint("territoire_id", "annee", "mois", name="uq_avis_sans_exercice"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    territoire_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"), index=True)
    annee: Mapped[int] = mapped_column(Integer)
    mois: Mapped[int] = mapped_column(Integer)
    envoye_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


def territoires_couverts(db: Session, annee: int, aujourdhui: date) -> set[int]:
    """Territoires qui ont un exercice programmé, en cours ou terminé dans l'année (voir les règles en tête)."""
    from app.modules.plans.models import Plan

    couverts = set()
    for e in db.scalars(select(ExerciceProgramme).where(ExerciceProgramme.annee == annee)):
        a_venir = e.statut == "prevu" and e.date_prevue >= aujourdhui
        joue = e.statut == "lance" and (e.termine_le is None or e.fin != "interrompue")
        if a_venir or joue:
            couverts.add(e.territoire_id)
    # Plan déclenché directement en exercice par l'autorité (hors programme), puis levé.
    leves = db.scalars(select(Plan).where(Plan.exercice.is_(True), Plan.exercice_id.is_(None), Plan.leve_le.is_not(None)))
    couverts |= {p.territoire_id for p in leves if p.leve_le.year == annee}
    return couverts


def communes_sans_exercice(db: Session, user: User, annee: int | None = None) -> tuple[int, list[Territoire]]:
    """Communes de la wilaya du compte sans exercice dans l'année (wali et secrétaire général de la wilaya)."""
    wilaya = user.territoire
    if user.role_code not in (RoleCode.WALI, RoleCode.SECRETAIRE_GENERAL) or wilaya is None or wilaya.type != "wilaya":
        raise PermissionDeniedError("Réservé au wali et au secrétaire général de la wilaya.")
    aujourdhui = horloge.aujourdhui(db)
    annee = annee or aujourdhui.year
    couverts = territoires_couverts(db, annee, aujourdhui)
    communes = db.scalars(select(Territoire).where(Territoire.parent_id == wilaya.id, Territoire.type == "commune")
                          .order_by(Territoire.nom))
    return annee, [c for c in communes if c.id not in couverts]


def prevenir_sans_exercice(db: Session) -> list[Territoire]:
    """Tâche périodique : en janvier et en octobre, prévient l'autorité et le secrétaire général de chaque commune et de
    chaque wilaya sans exercice dans l'année. Un territoire sans aucun compte à prévenir est revu au passage suivant."""
    aujourdhui = horloge.aujourdhui(db)
    if aujourdhui.month not in MOIS_AVIS:
        return []
    annee, mois = aujourdhui.year, aujourdhui.month
    deja = set(db.scalars(select(AvisSansExercice.territoire_id).where(
        AvisSansExercice.annee == annee, AvisSansExercice.mois == mois)))
    couverts = territoires_couverts(db, annee, aujourdhui)
    users = UserRepository(db)
    prevenus = []
    with atomic(db):
        for t in db.scalars(select(Territoire).where(Territoire.type.in_(("commune", "wilaya"))).order_by(Territoire.id)):
            if t.id in deja or t.id in couverts:
                continue
            comptes = [*autorites_crise(db, t), *users.active({RoleCode.SECRETAIRE_GENERAL}, territoire_ids={t.id})]
            notes = notifier(
                db, comptes, Evenement.EXERCICE_RAPPEL,
                f"Aucun exercice programmé ni terminé en {annee} pour {t.nom} : programmez-en un, le plan ORSEC se teste "
                "chaque année (décret 19-59, art. 47).",
                "exercice", None,
            )
            if notes:
                db.add(AvisSansExercice(territoire_id=t.id, annee=annee, mois=mois))
                prevenus.append(t)
        db.flush()
    return prevenus
