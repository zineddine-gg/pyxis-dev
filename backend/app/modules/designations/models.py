"""Désignations par semestre et cycle du plan ORSEC (OC-10 : EQ02-346 à 351).

- `periodes` : les semestres (S1, S2) d'une année, créés à la demande.
- `designations` : qui tient quel rôle de module (directeur PCF, suppléant PCO, agent), dans quelle unité (module,
  commune ou wilaya) et pour quel semestre. Jamais supprimées : c'est l'historique (le nom et le rôle de l'époque
  sont recopiés à la désignation). Le rôle du compte (`utilisateurs.role_code`) est recopié de sa désignation en
  cours par une seule fonction (`DesignationService.appliquer_droits`).
- `bascules_suppleant` : directeur qui ne peut plus exercer, remplacé par son suppléant n° 1 (wali ou P/APC).
- `cycle_orsec` : une seule ligne (id = 1), état de la bascule et horloge de démonstration.
- `avis_periode` : rappels au secrétaire général et signalements (plan non remis, reconduction, bascule reportée),
  un seul par type, semestre et territoire (clé unique).
"""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.designations import periodes as calc
from app.modules.organismes.models import Module
from app.modules.territoires.models import Territoire

ETATS_DESIGNATION = {
    "prevue": "Prévue",
    "en_vigueur": "En vigueur",
    "reconduite": "Reconduite faute de désignation",
    "terminee": "Terminée",
    "retiree": "Retirée",
}
# Une désignation « occupe » le semestre (le compte ne peut pas en avoir une autre) ; « active » = droits ouverts.
ETATS_OCCUPANTS = ("prevue", "en_vigueur", "reconduite")
ETATS_ACTIFS = ("en_vigueur", "reconduite")

TYPES_AVIS = {
    "rappel_preparation": "Rappel de préparation",
    "plan_en_retard": "Plan non remis à l'échéance",
    "reconduction": "Équipe reconduite faute de désignation",
    "bascule_reportee": "Bascule reportée (plan déclenché)",
}


def _now() -> datetime:
    return datetime.now(UTC)


class Periode(Base):
    __tablename__ = "periodes"
    __table_args__ = (UniqueConstraint("annee", "semestre", name="uq_periode"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    annee: Mapped[int] = mapped_column(Integer)
    semestre: Mapped[int] = mapped_column(Integer)
    debut: Mapped[date] = mapped_column(Date)
    fin: Mapped[date] = mapped_column(Date)

    @property
    def code(self) -> str:
        return calc.code(self.semestre)

    @property
    def court(self) -> str:
        return calc.court(self.annee, self.semestre)

    @property
    def libelle(self) -> str:
        return calc.libelle(self.annee, self.semestre)

    @property
    def echeance(self) -> date:
        return self.debut

    @property
    def fenetre_debut(self) -> date:
        return calc.fenetre_debut(self.annee, self.semestre)

    @property
    def cle(self) -> tuple[int, int]:
        return self.annee, self.semestre


class Designation(Base):
    __tablename__ = "designations"
    __table_args__ = (
        # Un compte n'occupe qu'une désignation par semestre, même si deux demandes arrivent en même temps
        # (même méthode que uq_plan_actif : index unique partiel, SQLite et PostgreSQL).
        Index(
            "uq_designation_compte_occupe",
            "periode_id",
            "compte_id",
            unique=True,
            sqlite_where=text("etat IN ('prevue', 'en_vigueur', 'reconduite')"),
            postgresql_where=text("etat IN ('prevue', 'en_vigueur', 'reconduite')"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    periode_id: Mapped[int] = mapped_column(ForeignKey("periodes.id"), index=True)
    compte_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"), index=True)
    role_code: Mapped[str] = mapped_column(String(32))
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    # Unité : commune ou wilaya du directeur (le territoire du plan ORSEC). Pour un agent d'un directeur de wilaya,
    # c'est la wilaya (son compte reste rattaché à sa commune).
    territoire_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"), index=True)
    etat: Mapped[str] = mapped_column(String(12), index=True, default="en_vigueur")
    # Vide : la plateforme (reprise des comptes existants, reconduction).
    designe_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    designe_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    debut_le: Mapped[date | None] = mapped_column(Date, nullable=True)
    fin_le: Mapped[date | None] = mapped_column(Date, nullable=True)
    motif_fin: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Reconduction : la désignation du semestre précédent qui a été recopiée.
    origine_id: Mapped[int | None] = mapped_column(ForeignKey("designations.id"), nullable=True)
    # Instantanés : nom et rôle de l'époque (l'historique ne change pas si le compte est renommé).
    nom_complet: Mapped[str] = mapped_column(String(120))
    libelle: Mapped[str] = mapped_column(String(200))

    periode: Mapped[Periode] = relationship(lazy="joined")
    compte: Mapped[User] = relationship(foreign_keys=[compte_id], lazy="joined")
    designe_par: Mapped[User | None] = relationship(foreign_keys=[designe_par_id], lazy="joined")
    module: Mapped[Module] = relationship(lazy="joined")
    territoire: Mapped[Territoire] = relationship(lazy="joined")

    @property
    def active(self) -> bool:
        return self.etat in ETATS_ACTIFS

    @property
    def occupe(self) -> bool:
        return self.etat in ETATS_OCCUPANTS


# Décision du chef de projet (11/12) : l'équipe reste figée pendant le semestre, sauf si le directeur d'un module ne
# peut plus exercer. Son suppléant n° 1 prend alors le commandement (aucune personne extérieure). Motifs prédéfinis.
MOTIFS_BASCULE = {
    "deces": "Décès",
    "cessation_fonctions": "Cessation de fonctions",
    "incapacite_durable": "Incapacité durable",
    "mutation": "Mutation hors du territoire",
}
PRECISION_BASCULE_MAX = 500


class BasculeSuppleant(Base):
    """Passage du commandement d'un module au suppléant n° 1, décidé par le wali ou le P/APC du territoire. Gardé
    pour l'historique et la fiche 10 du plan ORSEC (jamais supprimé)."""

    __tablename__ = "bascules_suppleant"

    id: Mapped[int] = mapped_column(primary_key=True)
    periode_id: Mapped[int] = mapped_column(ForeignKey("periodes.id"), index=True)
    territoire_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"), index=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    # Désignation du directeur qui se termine, désignation de suppléant qui se termine, nouvelle désignation de directeur.
    ancienne_id: Mapped[int] = mapped_column(ForeignKey("designations.id"))
    suppleance_id: Mapped[int] = mapped_column(ForeignKey("designations.id"))
    nouvelle_id: Mapped[int] = mapped_column(ForeignKey("designations.id"))
    # Noms de l'époque (l'historique ne change pas si un compte est renommé).
    ancien_nom: Mapped[str] = mapped_column(String(120))
    nouveau_nom: Mapped[str] = mapped_column(String(120))
    motif: Mapped[str] = mapped_column(String(32))
    precision: Mapped[str | None] = mapped_column(Text, nullable=True)
    par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    faite_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    periode: Mapped[Periode] = relationship(lazy="joined")
    module: Mapped[Module] = relationship(lazy="joined")
    territoire: Mapped[Territoire] = relationship(lazy="joined")
    par: Mapped[User] = relationship(foreign_keys=[par_id], lazy="joined")

    @property
    def motif_libelle(self) -> str:
        return MOTIFS_BASCULE.get(self.motif, self.motif)


class CycleOrsec(Base):
    """Une seule ligne (id = 1)."""

    __tablename__ = "cycle_orsec"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Horloge de démonstration : lue seulement si DEMO_HORLOGE=true.
    date_simulee: Mapped[date | None] = mapped_column(Date, nullable=True)
    # Dernier semestre pour lequel la bascule a tourné.
    periode_appliquee_id: Mapped[int | None] = mapped_column(ForeignKey("periodes.id"), nullable=True)
    # Semestre trouvé au tout premier passage (mise en service) : ni bascule, ni reconduction, ni retard pour lui.
    periode_initiale_id: Mapped[int | None] = mapped_column(ForeignKey("periodes.id"), nullable=True)
    derniere_bascule_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Devient vrai au premier « Avancer » du mode démonstration et ne redevient jamais faux.
    horloge_avancee: Mapped[bool] = mapped_column(Boolean, default=False)

    periode_appliquee: Mapped[Periode | None] = relationship(foreign_keys=[periode_appliquee_id], lazy="joined")
    periode_initiale: Mapped[Periode | None] = relationship(foreign_keys=[periode_initiale_id], lazy="joined")


class AvisPeriode(Base):
    __tablename__ = "avis_periode"

    id: Mapped[int] = mapped_column(primary_key=True)
    periode_id: Mapped[int] = mapped_column(ForeignKey("periodes.id"), index=True)
    territoire_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"), index=True)
    # Reconduction : numéros des modules reconduits faute de directeur désigné.
    modules: Mapped[list] = mapped_column(JSON, default=list)
    type: Mapped[str] = mapped_column(String(24), index=True)
    # « type:periode:territoire » : un seul avis, même avec plusieurs processus.
    cle: Mapped[str] = mapped_column(String(80), unique=True)
    message: Mapped[str] = mapped_column(Text)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    regle_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    periode: Mapped[Periode] = relationship(lazy="joined")
    territoire: Mapped[Territoire] = relationship(lazy="joined")
