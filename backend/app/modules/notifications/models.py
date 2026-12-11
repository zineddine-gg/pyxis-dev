"""Notifications créées par la couche métier et lues par interrogation régulière du front."""

from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def _now() -> datetime:
    return datetime.now(UTC)


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    destinataire_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id", ondelete="CASCADE"), index=True)
    evenement: Mapped[str] = mapped_column(String(40), index=True)
    objet_type: Mapped[str | None] = mapped_column(String(30), nullable=True)
    objet_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    message: Mapped[str] = mapped_column(Text)
    canal: Mapped[str] = mapped_column(String(16), default="app")
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    lu_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
