from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.modules.interventions.models import Intervention
from app.modules.journal.models import Journal
from app.modules.plans.models import MiseEnAlerte, Participation, Plan, PointSituation
from app.modules.rapports.models import CompteRenduModule, RapportLevee
from app.modules.signalements.models import Signalement


class RapportRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, rapport_id: int) -> RapportLevee | None:
        return self.db.get(RapportLevee, rapport_id)

    def of_plan(self, plan_id: int) -> RapportLevee | None:
        return self.db.scalar(select(RapportLevee).where(RapportLevee.plan_id == plan_id))

    def visibles(
        self, user_id: int, role: str, territoire_id: int | None, autorite_de: set[int], depuis: datetime | None = None,
    ) -> list[RapportLevee]:
        """Rapports adressés à l'utilisateur, ou des plans de son territoire (il en est l'auteur ou l'autorité).
        `depuis` : seulement les rapports établis à partir de cette date."""
        conditions = [RapportLevee.auteur_id == user_id]
        if role == "wali" and territoire_id is not None:
            conditions.append((RapportLevee.destinataire_role == "wali") & (RapportLevee.destinataire_territoire_id == territoire_id))
        if role == "ministre":
            conditions.append(RapportLevee.destinataire_role.in_(("ministre", "premier_ministre")))
        stmt = select(RapportLevee).join(Plan, RapportLevee.plan_id == Plan.id)
        if autorite_de:
            conditions.append(Plan.territoire_id.in_(autorite_de))
        if depuis is not None:
            stmt = stmt.where(RapportLevee.cree_le >= depuis)
        return list(self.db.scalars(stmt.where(or_(*conditions)).order_by(RapportLevee.id.desc())))

    def comptes_rendus_du_plan(self, plan_id: int) -> list[CompteRenduModule]:
        self.db.flush()
        return list(self.db.scalars(select(CompteRenduModule).where(CompteRenduModule.plan_id == plan_id)))

    def comptes_rendus_du_module(self, module_id: int) -> list[CompteRenduModule]:
        return list(
            self.db.scalars(
                select(CompteRenduModule).where(CompteRenduModule.module_id == module_id).order_by(CompteRenduModule.id.desc())
            )
        )

    def add(self, rapport: RapportLevee) -> RapportLevee:
        self.db.add(rapport)
        self.db.flush()
        return rapport

    # ------------------------------------------------------------------ matière du rapport

    # La chronologie vient de la main courante du plan (plans/main_courante.py, OC-13 C4).

    def journal_du_plan(self, plan: Plan, participation_ids: list[int] | None = None) -> list[Journal]:
        """Entrées du journal rattachées au plan (et aux participations éventuelles), dans l'ordre chronologique."""
        conditions = [(Journal.objet_type == "plan") & (Journal.objet_id == plan.id)]
        if participation_ids:
            conditions.append((Journal.objet_type == "participation") & (Journal.objet_id.in_(participation_ids)))
        return list(
            self.db.scalars(select(Journal).where(or_(*conditions)).order_by(Journal.id))
        )

    def actions_du_plan(self, plan_id: int, actions: tuple[str, ...]) -> dict[str, int]:
        """Nombre de lignes du journal du plan pour chacune de ces actions (0 si aucune)."""
        rows = self.db.execute(
            select(Journal.action, func.count(Journal.id))
            .where(Journal.objet_type == "plan", Journal.objet_id == plan_id, Journal.action.in_(actions))
            .group_by(Journal.action)
        )
        return {action: 0 for action in actions} | {action: nombre for action, nombre in rows}

    def points_situation(self, plan_id: int) -> list[PointSituation]:
        """Points de situation du plan, du plus récent au plus ancien."""
        return list(self.db.scalars(
            select(PointSituation).where(PointSituation.plan_id == plan_id)
            .order_by(PointSituation.cree_le.desc(), PointSituation.id.desc())
        ))

    def participations(self, plan_id: int) -> list[Participation]:
        return list(self.db.scalars(select(Participation).where(Participation.plan_id == plan_id)))

    def alertes(self, plan_id: int) -> list[MiseEnAlerte]:
        return list(
            self.db.scalars(select(MiseEnAlerte).where(MiseEnAlerte.plan_source_id == plan_id).order_by(MiseEnAlerte.id))
        )

    def interventions(self, territoire_ids: set[int], debut, fin, plan: Plan | None = None) -> list[Intervention]:
        """Interventions du territoire en cours pendant le plan (dont celle qui l'a provoqué, ouverte avant). L1 : avec
        le plan, seulement celles de ses signalements quand un plan d'un autre type le recoupe (plans/perimetre.py)."""
        stmt = (
            select(Intervention)
            .join(Signalement, Intervention.signalement_id == Signalement.id)
            .where(Signalement.commune_id.in_(territoire_ids), or_(Intervention.fin.is_(None), Intervention.fin >= debut))
        )
        if plan is not None:
            from app.modules.plans.perimetre import condition_signalements

            du_plan = condition_signalements(self.db, plan)
            if du_plan is not None:
                stmt = stmt.where(du_plan)
        if fin is not None:
            stmt = stmt.where(Intervention.debut <= fin)
        return list(self.db.scalars(stmt.order_by(Intervention.id)))
