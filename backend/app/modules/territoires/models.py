"""Territoires (commune → wilaya → national) et voisinage entre territoires de même niveau."""

from sqlalchemy import Boolean, CheckConstraint, Float, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

NIVEAUX = ("commune", "wilaya", "national")


class Territoire(Base):
    __tablename__ = "territoires"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str | None] = mapped_column(String(10), nullable=True)
    nom: Mapped[str] = mapped_column(String(80))
    type: Mapped[str] = mapped_column(String(16))  # niveau : commune | wilaya | national
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("territoires.id"), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Données de démonstration (communes de test, wilayas limitrophes du jeu d'essai).
    demo: Mapped[bool] = mapped_column(Boolean, default=False)
    # Territoire retiré (anciennes communes de test A à E) : gardé en base, absent des listes et des cartes.
    actif: Mapped[bool] = mapped_column(Boolean, default=True)

    parent: Mapped["Territoire | None"] = relationship(remote_side=[id], lazy="joined", join_depth=2)

    @property
    def niveau(self) -> str:
        return self.type


class Voisinage(Base):
    """Relation symétrique « limitrophe de », stockée une seule fois (territoire_a_id < territoire_b_id)."""

    __tablename__ = "voisinages"
    __table_args__ = (
        UniqueConstraint("territoire_a_id", "territoire_b_id", name="uq_voisinage"),
        CheckConstraint("territoire_a_id < territoire_b_id", name="ck_voisinage_ordre"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    territoire_a_id: Mapped[int] = mapped_column(ForeignKey("territoires.id", ondelete="CASCADE"), index=True)
    territoire_b_id: Mapped[int] = mapped_column(ForeignKey("territoires.id", ondelete="CASCADE"), index=True)

    territoire_a: Mapped[Territoire] = relationship(foreign_keys=[territoire_a_id], lazy="joined")
    territoire_b: Mapped[Territoire] = relationship(foreign_keys=[territoire_b_id], lazy="joined")
