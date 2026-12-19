"""Accès aux données de la chaîne ORSEC (plans, demandes, alertes, participations, paramètres)."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.plans.models import (
    DemandeDeclenchement,
    MiseEnAlerte,
    ModuleMobilise,
    Parametres,
    Participation,
    Plan,
)


class PlanRepository:
    def __init__(self, db: Session):
        self.db = db

    # ------------------------------------------------------------------ plans

    def get(self, plan_id: int) -> Plan | None:
        return self.db.get(Plan, plan_id)

    # L1 (11/12) : plusieurs plans actifs peuvent coexister sur un territoire (un par type de catastrophe). Il n'y a
    # donc plus « le » plan actif d'un territoire : on lit la liste, ou le plan d'un type donné.

    def actifs_sur(self, territoire_id: int, type_code: str | None = None) -> list[Plan]:
        """Plans déclenchés de ce territoire (du plus récent au plus ancien), d'un type donné si demandé."""
        stmt = select(Plan).where(Plan.territoire_id == territoire_id, Plan.etat == "declenche")
        if type_code is not None:
            stmt = stmt.where(Plan.type_code == type_code)
        return list(self.db.scalars(stmt.order_by(Plan.declenche_le.desc(), Plan.id.desc())))

    def actif_du_type(self, territoire_id: int, type_code: str, exercice: bool | None = None) -> Plan | None:
        """Le plan déclenché de ce type sur ce territoire (index uq_plan_actif_type : au plus un réel et un exercice).
        Suite 2, tâche 14 (décision de l'utilisateur) : un exercice ne bloque jamais le plan réel du même type, les deux
        peuvent donc coexister. `exercice` choisit la nature ; sans elle, le plan réel passe avant l'exercice."""
        plans = self.actifs_sur(territoire_id, type_code)
        if exercice is not None:
            plans = [p for p in plans if p.exercice == exercice]
        reels = [p for p in plans if not p.exercice]
        return (reels or plans)[0] if plans else None

    def actives(
        self,
        territoire_ids: set[int] | None = None,
        niveau: str | None = None,
        exercice: bool | None = None,
    ) -> list[Plan]:
        stmt = select(Plan).where(Plan.etat == "declenche")
        if territoire_ids is not None:
            stmt = stmt.where(Plan.territoire_id.in_(territoire_ids))
        if niveau:
            stmt = stmt.where(Plan.niveau == niveau)
        if exercice is not None:
            stmt = stmt.where(Plan.exercice.is_(exercice))
        return list(self.db.scalars(stmt.order_by(Plan.declenche_le.desc())))

    def list(
        self, territoire_ids: set[int] | None, etat: str | None = None, limit: int | None = None, offset: int = 0
    ) -> list[Plan]:
        stmt = select(Plan)
        if territoire_ids is not None:
            stmt = stmt.where(Plan.territoire_id.in_(territoire_ids))
        if etat:
            stmt = stmt.where(Plan.etat == etat)
        stmt = stmt.order_by(Plan.etat, Plan.declenche_le.desc())
        if limit is not None:
            stmt = stmt.limit(limit).offset(offset)
        return list(self.db.scalars(stmt))

    def add(self, obj):
        self.db.add(obj)
        self.db.flush()
        return obj

    def active_modules(self, plan_id: int) -> list[ModuleMobilise]:
        return list(
            self.db.scalars(
                select(ModuleMobilise).where(ModuleMobilise.plan_id == plan_id, ModuleMobilise.libere_le.is_(None))
            )
        )

    # ------------------------------------------------------------------ participations

    def get_participation(self, participation_id: int) -> Participation | None:
        return self.db.get(Participation, participation_id)

    def participations(self, plan_id: int) -> list[Participation]:
        return list(self.db.scalars(select(Participation).where(Participation.plan_id == plan_id)))

    def participations_of(self, agent_id: int) -> list[Participation]:
        return list(
            self.db.scalars(
                select(Participation).where(Participation.agent_id == agent_id).order_by(Participation.id.desc())
            )
        )

    def mobilised_agent_ids(self, pour_exercice: bool = True) -> set[int]:
        """Agents déjà appelés ou confirmés sur un plan actif : on ne les rappelle pas. Un agent libéré (module libéré
        au passage en relèvement) ou qui s'est dit indisponible reste appelable : un nouvel appel, une nouvelle
        participation (OC-13 C6).

        Lot 0 (18/12, règle du 14/12 : le réel passe avant l'exercice) : pour un plan RÉEL (`pour_exercice=False`),
        seuls les plans réels comptent ; un agent appelé dans un plan d'exercice reste appelable pour le réel. Pour un
        plan d'exercice, tout plan actif compte (un agent pris par le réel n'est pas appelé pour un exercice)."""
        stmt = (
            select(Participation.agent_id)
            .join(Plan)
            .where(Plan.etat == "declenche", Participation.etat.in_(("appele", "confirme")))
        )
        if not pour_exercice:
            stmt = stmt.where(Plan.exercice.is_(False))
        return set(self.db.scalars(stmt))

    # ------------------------------------------------------------------ mises en alerte

    def alerts(self, territoire_ids: set[int] | None = None) -> list[MiseEnAlerte]:
        stmt = select(MiseEnAlerte).where(MiseEnAlerte.levee.is_(None))
        if territoire_ids is not None:
            stmt = stmt.where(MiseEnAlerte.territoire_id.in_(territoire_ids))
        return list(self.db.scalars(stmt.order_by(MiseEnAlerte.debut.desc())))

    def alerts_from(self, plan_id: int) -> list[MiseEnAlerte]:
        return list(
            self.db.scalars(
                select(MiseEnAlerte).where(MiseEnAlerte.plan_source_id == plan_id, MiseEnAlerte.levee.is_(None))
            )
        )

    def is_on_alert(self, territoire_id: int) -> bool:
        return bool(self.alerts({territoire_id}))

    # ------------------------------------------------------------------ demandes

    def get_demande(self, demande_id: int) -> DemandeDeclenchement | None:
        return self.db.get(DemandeDeclenchement, demande_id)

    def pending(self, territoire_id: int, signalement_id: int | None = None, any_signalement: bool = False) -> list[DemandeDeclenchement]:
        stmt = select(DemandeDeclenchement).where(
            DemandeDeclenchement.territoire_id == territoire_id, DemandeDeclenchement.etat == "en_attente"
        )
        if not any_signalement:
            stmt = stmt.where(
                DemandeDeclenchement.signalement_id == signalement_id
                if signalement_id is not None
                else DemandeDeclenchement.signalement_id.is_(None)
            )
        return list(self.db.scalars(stmt))

    def demandes(
        self,
        territoire_ids: set[int] | None,
        etat: str | None = None,
        auteur_id: int | None = None,
        limit: int | None = None,
        offset: int = 0,
        auteur_ids: set[int] | None = None,
    ) -> list[DemandeDeclenchement]:
        """Demandes adressées à ces territoires, et celles faites par ces comptes ou en leur nom (L2 : autorité
        représentée)."""
        stmt = select(DemandeDeclenchement)
        ids = set(auteur_ids or set()) | ({auteur_id} if auteur_id is not None else set())
        if territoire_ids is not None and ids:
            stmt = stmt.where(
                DemandeDeclenchement.territoire_id.in_(territoire_ids)
                | DemandeDeclenchement.auteur_id.in_(ids)
                | DemandeDeclenchement.au_nom_de_id.in_(ids)
            )
        elif territoire_ids is not None:
            stmt = stmt.where(DemandeDeclenchement.territoire_id.in_(territoire_ids))
        if etat:
            stmt = stmt.where(DemandeDeclenchement.etat == etat)
        stmt = stmt.order_by(DemandeDeclenchement.etat, DemandeDeclenchement.cree_le.desc())
        if limit is not None:
            stmt = stmt.limit(limit).offset(offset)
        return list(self.db.scalars(stmt))

    def overdue(self, before: datetime) -> list[DemandeDeclenchement]:
        demandes = self.db.scalars(select(DemandeDeclenchement).where(DemandeDeclenchement.etat == "en_attente"))
        return [d for d in demandes if _aware(d.derniere_relance_le or d.cree_le) <= before]

    # ------------------------------------------------------------------ paramètres

    def parametres(self) -> Parametres:
        params = self.db.get(Parametres, 1)
        if params is None:
            params = Parametres(id=1, delai_relance_minutes=15, seuil_escalade_wilaya=2, seuil_escalade_national=2)
            self.db.add(params)
            self.db.flush()
        return params


def _aware(value: datetime) -> datetime:
    """SQLite renvoie des dates sans fuseau : on les considère en UTC."""
    return value if value.tzinfo else value.replace(tzinfo=UTC)
