"""Modèle de persistance des scénarios d'exercice IA (IA1 / art. 47 décret 19-59, lié à L6 EQ02-455).

Un scénario généré par l'IA :
- est toujours marqué `est_exercice = True` et ne déclenche JAMAIS d'alerte réelle ;
- est créé à l'état `brouillon` et nécessite une validation humaine explicite (`valide` / `rejete`).
"""

from datetime import UTC, datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.plans.models import Plan


def _now() -> datetime:
    return datetime.now(UTC)


class ScenarioExercice(Base):
    __tablename__ = "scenarios_exercice"

    id: Mapped[int] = mapped_column(primary_key=True)
    titre: Mapped[str] = mapped_column(String(220))
    type_risque: Mapped[str] = mapped_column(String(120), index=True)
    territoire: Mapped[str] = mapped_column(String(120))
    niveau: Mapped[str] = mapped_column(String(16), default="commune")
    duree_heures: Mapped[int] = mapped_column(Integer, default=3)
    langue: Mapped[str] = mapped_column(String(8), default="fr")
    # Toujours True : garantit qu'un scénario d'exercice n'est jamais confondu avec une crise réelle.
    est_exercice: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # brouillon | valide | rejete — validation humaine obligatoire.
    statut: Mapped[str] = mapped_column(String(20), default="brouillon", index=True)
    contenu: Mapped[dict] = mapped_column(JSON, default=dict)
    sources: Mapped[list[str]] = mapped_column(JSON, default=list)

    cree_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"), index=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    valide_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    valide_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    commentaire_validation: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Suite 9, tâche 68 : scénario généré pour un exercice du programme (type C1-C10 de cet exercice).
    exercice_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    type_code: Mapped[str | None] = mapped_column(String(4), nullable=True)

    cree_par: Mapped[User] = relationship(foreign_keys=[cree_par_id], lazy="joined")
    valide_par: Mapped[User | None] = relationship(foreign_keys=[valide_par_id], lazy="joined")


# ------------------------------------------------------------------ IA4 : Simulation d'entraînement des utilisateurs


class SimulationExercice(Base):
    """Session de simulation d'entraînement jouée à partir d'un scénario validé (IA4).

    Toujours marquée `est_exercice = True` ; aucune notification réelle n'est jamais envoyée.
    """

    __tablename__ = "simulations_exercice"

    id: Mapped[int] = mapped_column(primary_key=True)
    scenario_id: Mapped[int] = mapped_column(ForeignKey("scenarios_exercice.id", ondelete="CASCADE"), index=True)
    plan_id: Mapped[int | None] = mapped_column(ForeignKey("plans.id", ondelete="SET NULL"), nullable=True, index=True)
    est_exercice: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # en_cours | terminee
    statut: Mapped[str] = mapped_column(String(20), default="en_cours", index=True)
    # demo | accelere | temps_reel
    vitesse: Mapped[str] = mapped_column(String(20), default="accelere")
    notifications_reelles_envoyees: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    lancee_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    lancee_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    cloturee_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    cloturee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    bilan_ia: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    scenario: Mapped[ScenarioExercice] = relationship(lazy="joined")
    plan: Mapped[Plan | None] = relationship(lazy="joined")
    lancee_par: Mapped[User] = relationship(foreign_keys=[lancee_par_id], lazy="joined")
    cloturee_par: Mapped[User | None] = relationship(foreign_keys=[cloturee_par_id], lazy="joined")
    evenements: Mapped[list["EvenementSimulation"]] = relationship(
        back_populates="simulation",
        lazy="selectin",
        order_by="EvenementSimulation.ordre",
        cascade="all, delete-orphan",
    )

    @property
    def reference(self) -> str:
        return f"SIM-EX-{self.id:04d}"


class EvenementSimulation(Base):
    """Un événement minuté du scénario injecté pendant la simulation d'exercice (IA4)."""

    __tablename__ = "evenements_simulation"

    id: Mapped[int] = mapped_column(primary_key=True)
    simulation_id: Mapped[int] = mapped_column(ForeignKey("simulations_exercice.id", ondelete="CASCADE"), index=True)
    ordre: Mapped[int] = mapped_column(Integer, default=0)
    horaire: Mapped[str] = mapped_column(String(30), default="T+00:00")
    delai_minutes: Mapped[int] = mapped_column(Integer, default=0)
    phase: Mapped[str] = mapped_column(String(80), default="")
    evenement: Mapped[str] = mapped_column(Text, default="")
    modules_attendus: Mapped[list[str]] = mapped_column(JSON, default=list)
    actions_a_jouer: Mapped[list[str]] = mapped_column(JSON, default=list)
    resultat_attendu: Mapped[str] = mapped_column(Text, default="")
    heure_prevue: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # programme | envoye
    statut: Mapped[str] = mapped_column(String(16), default="programme")
    envoye_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    simulation: Mapped[SimulationExercice] = relationship(back_populates="evenements")
    reponses: Mapped[list["ReponseSimulation"]] = relationship(
        back_populates="evenement",
        lazy="selectin",
        order_by="ReponseSimulation.id",
        cascade="all, delete-orphan",
    )


class ReponseSimulation(Base):
    """Réponse opérationnelle d'un utilisateur à un événement de simulation d'exercice (IA4)."""

    __tablename__ = "reponses_simulation"

    id: Mapped[int] = mapped_column(primary_key=True)
    evenement_id: Mapped[int] = mapped_column(ForeignKey("evenements_simulation.id", ondelete="CASCADE"), index=True)
    auteur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    module_code: Mapped[str] = mapped_column(String(60), default="")
    action_realisee: Mapped[str] = mapped_column(Text)
    repondu_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    delai_reponse_minutes: Mapped[float] = mapped_column(Float, default=0.0)

    evenement: Mapped[EvenementSimulation] = relationship(back_populates="reponses")
    auteur: Mapped[User] = relationship(lazy="joined")
