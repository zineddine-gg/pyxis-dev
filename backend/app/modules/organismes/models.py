"""Modules d'intervention du plan ORSEC (fiche 06), organismes, catégories de catastrophes et
table « type → modules » (fiche 02)."""

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.territoires.models import Territoire

# Phases d'un plan, et étapes de la table « type → modules » : urgence (code « urgence ») puis relèvement
# (reconstruction). OC-11 : la table est fixe (app/seed.py, TYPES) et le « premier envoi » est retiré, la Protection
# civile reçoit seule chaque signalement.
PHASES = ("urgence", "rehabilitation")


class Module(Base):
    __tablename__ = "modules"

    id: Mapped[int] = mapped_column(primary_key=True)
    numero: Mapped[int] = mapped_column(Integer, unique=True)
    nom: Mapped[str] = mapped_column(String(160))
    nom_arabe: Mapped[str] = mapped_column(String(160), default="")

    organismes: Mapped[list["Organisme"]] = relationship(back_populates="module_ref", lazy="selectin")


class Organisme(Base):
    __tablename__ = "organismes"

    id: Mapped[int] = mapped_column(primary_key=True)
    nom: Mapped[str] = mapped_column(String(120), unique=True)
    sigle: Mapped[str] = mapped_column(String(20))
    # Libellé du module, gardé pour les organismes créés avant l'OC-04.
    module: Mapped[str] = mapped_column(String(160))
    module_id: Mapped[int | None] = mapped_column(ForeignKey("modules.id"), nullable=True, index=True)
    territoire_id: Mapped[int | None] = mapped_column(ForeignKey("territoires.id"), nullable=True)
    actif: Mapped[bool] = mapped_column(Boolean, default=True)

    territoire: Mapped[Territoire | None] = relationship(lazy="joined")
    module_ref: Mapped[Module | None] = relationship(back_populates="organismes", lazy="joined")


class TypeCatastrophe(Base):
    """Catégorie C1 à C10 ; les consignes sont diffusées aux citoyens quand un plan est déclenché."""

    __tablename__ = "types_catastrophe"

    code: Mapped[str] = mapped_column(String(4), primary_key=True)
    libelle: Mapped[str] = mapped_column(String(120))
    consignes: Mapped[str] = mapped_column(Text, default="")


class ModuleParType(Base):
    __tablename__ = "modules_par_type"
    __table_args__ = (UniqueConstraint("type_code", "module_id", "etape", name="uq_module_par_type"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    type_code: Mapped[str] = mapped_column(ForeignKey("types_catastrophe.code", ondelete="CASCADE"), index=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id", ondelete="CASCADE"))
    etape: Mapped[str] = mapped_column(String(16))

    module: Mapped[Module] = relationship(lazy="joined")
