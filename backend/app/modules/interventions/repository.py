from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.modules.interventions.models import ACTIVES, AffectationAgent, DemandeAppui, Intervention
from app.modules.signalements.models import Signalement


class InterventionRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, intervention_id: int) -> Intervention | None:
        return self.db.get(Intervention, intervention_id)

    def list(
        self,
        commune_ids: set[int],
        module_id: int | None = None,
        actives: bool = False,
    ) -> list[Intervention]:
        stmt = select(Intervention).join(Signalement).where(Signalement.commune_id.in_(commune_ids))
        if module_id is not None:
            stmt = stmt.where(Intervention.module_id == module_id)
        if actives:
            stmt = stmt.where(Intervention.etat.in_(ACTIVES))
        return list(self.db.scalars(stmt.order_by(Intervention.debut.desc(), Intervention.id.desc())))

    def list_by_responsable(self, responsable_id: int, actives: bool = False) -> list[Intervention]:
        stmt = select(Intervention).where(Intervention.responsable_id == responsable_id)
        if actives:
            stmt = stmt.where(Intervention.etat.in_(ACTIVES))
        return list(self.db.scalars(stmt.order_by(Intervention.debut.desc(), Intervention.id.desc())))

    def active_for(self, signalement_id: int, module_id: int | None = None) -> list[Intervention]:
        stmt = select(Intervention).where(Intervention.signalement_id == signalement_id, Intervention.etat.in_(ACTIVES))
        if module_id is not None:
            stmt = stmt.where(Intervention.module_id == module_id)
        return list(self.db.scalars(stmt))

    def add(self, intervention: Intervention) -> Intervention:
        self.db.add(intervention)
        self.db.flush()
        return intervention

    # ------------------------------------------------------------------ affectations

    def get_affectation(self, affectation_id: int) -> AffectationAgent | None:
        return self.db.get(AffectationAgent, affectation_id)

    def affectations_de(self, intervention_id: int) -> list[AffectationAgent]:
        return list(self.db.scalars(select(AffectationAgent).where(AffectationAgent.intervention_id == intervention_id)))

    def affectations_of(self, agent_id: int) -> list[AffectationAgent]:
        return list(
            self.db.scalars(
                select(AffectationAgent).where(AffectationAgent.agent_id == agent_id).order_by(AffectationAgent.id.desc())
            )
        )

    def active_counts(self, agent_ids: set[int]) -> dict[int, int]:
        """Nombre de tâches en cours par agent (pour aider le responsable à choisir)."""
        if not agent_ids:
            return {}
        rows = self.db.execute(
            select(AffectationAgent.agent_id, func.count())
            .join(Intervention)
            .where(
                AffectationAgent.agent_id.in_(agent_ids),
                AffectationAgent.etat != "termine",
                Intervention.etat.in_(ACTIVES),
            )
            .group_by(AffectationAgent.agent_id)
        )
        return {agent_id: count for agent_id, count in rows}

    def add_affectation(self, affectation: AffectationAgent) -> AffectationAgent:
        self.db.add(affectation)
        self.db.flush()
        return affectation

    # ------------------------------------------------------------------ appuis

    def appuis_for(self, signalement_id: int, module_id: int) -> list[DemandeAppui]:
        """Renforts transmis au module et sans réponse, auxquels son PCO répond. L4 : sauf ceux que décide le PCF du
        module (circuit « pcf ») : le PCO n'y répond pas."""
        return list(
            self.db.scalars(
                select(DemandeAppui)
                .join(Intervention, DemandeAppui.intervention_id == Intervention.id)
                .where(
                    Intervention.signalement_id == signalement_id,
                    DemandeAppui.module_sollicite_id == module_id,
                    DemandeAppui.etat == "envoyee",
                    or_(DemandeAppui.circuit.is_(None), DemandeAppui.circuit != "pcf"),
                )
            )
        )

    def add_appui(self, appui: DemandeAppui) -> DemandeAppui:
        self.db.add(appui)
        self.db.flush()
        return appui
