"""Suite 9, tâche 66 : préparation des modules mobilisés et demandes précises de la Protection civile.

Décisions du chef de projet du 18/12 : sur le terrain, c'est la Protection civile qui intervient ; les autres modules
se préparent et agissent à sa demande (décision 6), sans tâche autonome. Aucun texte ne décrit cette préparation ni
ces demandes : tout ce qui suit est un choix de l'application (à écrire dans un futur OC).

- PRÉPARATION : le PCF d'un module mobilisé déclare son module « prêt » ou « pas prêt » (motif prédéfini, précision
  dictée facultative). L'écran montre aussi les agents disponibles et les moyens prêts de l'inventaire. La Protection
  civile, le PCF du module et l'autorité du plan le voient.
- DEMANDE DE LA PC : une action choisie dans la liste fermée du module (référentiel de la tâche 64,
  `exercices/attendus.demandes_possibles`). Circuit existant (lot L4) : le PCO de la Protection civile demande à son
  PCF, qui transmet au PCF du module (ou demande lui-même) ; le PCF du module engage ses agents, puis rend compte :
  faite, ou impossible avec un motif prédéfini. Tout est tracé dans la main courante (sans les précisions dictées).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.organismes.models import Module

PRET, PAS_PRET = "pret", "pas_pret"
ETATS_PREPARATION = (PRET, PAS_PRET)

# Motifs prédéfinis d'un module « pas prêt » (choix de l'application, à faire relire) ; « autre » exige une précision.
MOTIFS_PAS_PRET: dict[str, str] = {
    "agents_insuffisants": "Agents disponibles insuffisants",
    "agents_en_route": "Agents appelés, pas encore réunis",
    "vehicules_indisponibles": "Véhicules indisponibles",
    "materiel_manquant": "Matériel manquant ou en panne",
    "acces_coupe": "Accès au secteur coupé",
    "autre": "Autre",
}

# Demande de la PC : a_valider (le PCO a demandé, son PCF décide) | transmise (au PCF du module) | en_cours (agents
# engagés) | faite | impossible (motif) | refusee (par le PCF de la PC) | annulee (par la PC, avant la fin).
A_VALIDER, TRANSMISE, EN_COURS, FAITE, IMPOSSIBLE, REFUSEE, ANNULEE = (
    "a_valider", "transmise", "en_cours", "faite", "impossible", "refusee", "annulee",
)
ETATS_DEMANDE = (A_VALIDER, TRANSMISE, EN_COURS, FAITE, IMPOSSIBLE, REFUSEE, ANNULEE)
OUVERTES = (A_VALIDER, TRANSMISE, EN_COURS)

# Motifs prédéfinis du PCF de la Protection civile qui ne transmet pas la demande de son PCO (choix de l'application).
MOTIFS_REFUS_DEMANDE_PC: dict[str, str] = {
    "deja_demandee": "Action déjà demandée à ce module",
    "plus_necessaire": "Action plus nécessaire",
    "autre_module": "Action à demander à un autre module",
    "autre": "Autre",
}
# Motifs prédéfinis du module qui ne peut pas faire l'action (choix de l'application).
MOTIFS_IMPOSSIBLE: dict[str, str] = {
    "aucun_agent_disponible": "Aucun agent disponible",
    "moyens_indisponibles": "Moyens nécessaires indisponibles",
    "acces_impossible": "Accès au secteur impossible",
    "danger_agents": "Danger pour les agents",
    "hors_attributions": "Hors des attributions du module",
    "autre": "Autre",
}
# Motifs prédéfinis de la Protection civile qui annule sa demande (choix de l'application).
MOTIFS_ANNULATION: dict[str, str] = {
    "plus_necessaire": "Action plus nécessaire",
    "faite_autrement": "Faite autrement",
    "erreur_saisie": "Demande faite par erreur",
    "autre": "Autre",
}

PRECISION_MAX = 500
AGENTS_MAX = 50


def _now() -> datetime:
    return datetime.now(UTC)


class PreparationModule(Base):
    """Déclaration « prêt » ou « pas prêt » du PCF d'un module mobilisé sur un plan (la dernière fait foi)."""

    __tablename__ = "preparations_modules"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    etat: Mapped[str] = mapped_column(String(10))
    motif_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    precision: Mapped[str] = mapped_column(String(PRECISION_MAX), default="")
    declare_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    # Fonction de l'auteur au moment de la déclaration (jamais son nom à l'écran des autres modules).
    fonction: Mapped[str] = mapped_column(String(200), default="")
    exercice: Mapped[bool] = mapped_column(Boolean, default=False)
    declare_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)

    module: Mapped[Module] = relationship(lazy="joined")
    declare_par: Mapped[User] = relationship(lazy="joined")

    @property
    def motif(self) -> str:
        return MOTIFS_PAS_PRET.get(self.motif_code or "", "")


class DemandeActionPc(Base):
    """Une action précise demandée par la Protection civile à un module mobilisé (liste fermée de la tâche 64)."""

    __tablename__ = "demandes_actions_pc"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"), index=True)
    # Code de l'action du référentiel (exercices/attendus.py), par exemple « U-M06-01 » (couper le gaz du secteur).
    action_code: Mapped[str] = mapped_column(String(12))
    # Intervention de la Protection civile qui situe l'action (facultative) et précision dictée (le secteur…).
    intervention_id: Mapped[int | None] = mapped_column(
        ForeignKey("interventions.id", ondelete="SET NULL"), nullable=True
    )
    precision: Mapped[str] = mapped_column(String(PRECISION_MAX), default="")
    etat: Mapped[str] = mapped_column(String(12), default=A_VALIDER, index=True)
    exercice: Mapped[bool] = mapped_column(Boolean, default=False)
    demandeur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    demandeur_fonction: Mapped[str] = mapped_column(String(200), default="")
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    # PCF de la Protection civile : transmission ou refus motivé.
    valide_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    transmise_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # PCF du module : agents engagés, puis compte rendu (faite, impossible avec motif).
    executant_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    agents: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)
    nb_agents: Mapped[int] = mapped_column(Integer, default=0)
    engagee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    termine_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    motif_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    motif_precision: Mapped[str] = mapped_column(String(PRECISION_MAX), default="")

    module: Mapped[Module] = relationship(lazy="joined")
    demandeur: Mapped[User] = relationship(foreign_keys=[demandeur_id], lazy="joined")

    @property
    def reference(self) -> str:
        return f"DPC-{self.id:04d}"

    @property
    def ouverte(self) -> bool:
        return self.etat in OUVERTES
