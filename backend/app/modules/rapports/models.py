"""Rapport détaillé établi à la levée d'un plan ORSEC (décret n° 19-59, art. 48 — EQ02-140, EQ02-141).

Un rapport par plan levé. Le contenu est figé au moment de la levée (photographie de la chaîne) et stocké en JSON :
il ne bouge plus si les comptes ou le référentiel changent ensuite.

Le plan a deux phases : urgence (code « urgence ») puis relèvement (reconstruction). Chaque module engagé
dans une phase rend un compte rendu pour cette phase ; le plan ne se lève qu'une fois remis les comptes rendus des deux
phases : avec le rapport de levée, ils forment le rapport général, complet dès la levée.
"""

from datetime import UTC, date, datetime

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.organismes.models import Module
from app.modules.plans.models import Plan
from app.modules.territoires.models import Territoire

# Destinataire du rapport selon le niveau du plan levé (art. 48).
DESTINATAIRE_DU_NIVEAU = {
    "commune": "wali",
    "wilaya": "ministre",
    "national": "premier_ministre",
}
DESTINATAIRE_LIBELLE = {
    "wali": "Wali",
    "ministre": "Ministre de l'Intérieur",
    "premier_ministre": "Premier ministre",
}


def _now() -> datetime:
    return datetime.now(UTC)


class RapportLevee(Base):
    __tablename__ = "rapports_levee"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), unique=True, index=True)
    auteur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    # wali | ministre | premier_ministre
    destinataire_role: Mapped[str] = mapped_column(String(20))
    # Wilaya du wali, ou vide pour le ministre et le Premier ministre.
    destinataire_territoire_id: Mapped[int | None] = mapped_column(ForeignKey("territoires.id"), nullable=True)
    contenu: Mapped[dict] = mapped_column(JSON, default=dict)
    # Plan ORSEC rédigé en vigueur à la levée (art. 48) : le rapport sert à sa révision.
    plan_orsec_id: Mapped[int | None] = mapped_column(ForeignKey("plans_orsec_redaction.id"), nullable=True, index=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # Suite 13, tâche 103 : comptes du destinataire prévenus à la levée (0 : aucun compte, l'autorité du plan transmet le
    # rapport par ses canaux ; vide pour un rapport d'avant), puis date de cette transmission, notée par l'autorité.
    destinataires_prevenus: Mapped[int | None] = mapped_column(Integer, nullable=True)
    transmis_le: Mapped[date | None] = mapped_column(Date, nullable=True)
    transmis_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)

    plan: Mapped[Plan] = relationship(lazy="joined")
    auteur: Mapped[User] = relationship(foreign_keys=[auteur_id], lazy="joined")
    transmis_par: Mapped[User | None] = relationship(foreign_keys=[transmis_par_id], lazy="joined")
    destinataire_territoire: Mapped[Territoire | None] = relationship(lazy="joined")
    # Comptes rendus des modules pour les deux phases du plan (tous remis avant la levée) : rapport général.
    comptes_rendus: Mapped[list["CompteRenduModule"]] = relationship(
        primaryjoin="RapportLevee.plan_id == foreign(CompteRenduModule.plan_id)",
        viewonly=True, lazy="selectin", order_by="CompteRenduModule.id",
    )

    @property
    def reference(self) -> str:
        return f"RAP-{self.id:04d}"

    @property
    def sans_destinataire(self) -> bool:
        """Aucun compte du destinataire (ni de son représentant) dans l'application au moment de la levée."""
        return self.destinataires_prevenus == 0

    @property
    def a_transmettre(self) -> bool:
        return self.sans_destinataire and self.transmis_le is None

    @property
    def destinataire_libelle(self) -> str:
        libelle = DESTINATAIRE_LIBELLE.get(self.destinataire_role, self.destinataire_role)
        if self.destinataire_territoire is not None:
            return f"{libelle} — {self.destinataire_territoire.nom}"
        return libelle


class CompteRenduModule(Base):
    """Compte rendu du PCF d'un module engagé dans une phase du plan. Au passage en relèvement sont demandés le
    compte rendu d'urgence (fin de la phase) de chaque module qui y était engagé et le compte rendu de
    relèvement (rédigé au fil de la phase) de chaque module mobilisé pour le relèvement ; un module mobilisé
    plus tard dans le relèvement reçoit le sien à sa mobilisation. Un module qui n'est pas engagé dans une phase
    n'a pas de compte rendu pour elle. Tous doivent être remis avant la levée (RapportService.controle_levee) : les
    comptes rendus des deux phases forment le rapport général, complet dès la levée.

    Table `comptes_rendus_phase` ; les comptes rendus faits à la levée avant le sprint 5 (table
    `comptes_rendus_module`) y sont recopiés au démarrage, avec leur numéro (seed._deux_phases).
    """

    __tablename__ = "comptes_rendus_phase"
    __table_args__ = (UniqueConstraint("plan_id", "phase", "module_id", name="uq_compte_rendu_phase"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    # urgence (phase d'urgence) | rehabilitation
    phase: Mapped[str] = mapped_column(String(16))
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    redacteur_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    # a_rediger | remis
    etat: Mapped[str] = mapped_column(String(12), default="a_rediger")
    actions: Mapped[str] = mapped_column(Text, default="")
    ressources_humaines: Mapped[str] = mapped_column(Text, default="")
    moyens_materiels: Mapped[str] = mapped_column(Text, default="")
    bilan: Mapped[str] = mapped_column(Text, default="")
    difficultes: Mapped[str] = mapped_column(Text, default="")
    demande_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    remis_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    maj_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)
    # OC-13 C7 (D43) : rappels envoyés au PCF tant que le compte rendu n'est pas remis (dernier et nombre).
    rappel_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Valeur par défaut aussi en base : la reprise des anciens comptes rendus (seed.py, INSERT ... SELECT) ne la donne
    # pas.
    rappels: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    plan: Mapped[Plan] = relationship(lazy="joined")
    module: Mapped[Module] = relationship(lazy="joined")
    redacteur: Mapped[User | None] = relationship(lazy="joined")
