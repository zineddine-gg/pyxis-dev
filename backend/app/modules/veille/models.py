"""Bulletins de la cellule de veille de la wilaya (L6, EQ02-455 ; décret 19-59, art. 21).

Un bulletin dit le type de risque (C1 à C10), son niveau, la zone concernée (communes de la wilaya, zones à risque du
référentiel) et sa durée. Les niveaux, les sources prédéfinies, les durées proposées et la levée à la main sont des
choix de l'application (L6, à valider). Aucune zone n'est créée ici : les zones citées sont celles du référentiel
(`zones_risque`), tenu par le secrétaire général à partir des documents des autorités.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.organismes.models import TypeCatastrophe
from app.modules.territoires.models import Territoire

# Choix de l'application (L6) : trois niveaux de GRAVITÉ, du plus faible au plus fort. Ce ne sont pas les niveaux de la
# loi : le décret 19-59 (art. 21) institue la cellule de veille de wilaya sans fixer de niveaux, et les trois niveaux de
# la loi 24-04 (art. 21, dispositif national d'alerte) sont géographiques (national ; local : zone, ville, village ;
# par site). La cellule de veille de l'application est celle de la wilaya.
NIVEAUX_VEILLE: dict[str, str] = {
    "vigilance": "Vigilance",
    "vigilance_renforcee": "Vigilance renforcée",
    "danger": "Danger",
}
# Choix de l'application (L6) : d'où vient l'information du bulletin (puces) ; « autre » exige une précision.
SOURCES_VEILLE: dict[str, str] = {
    "meteo": "Bulletin météorologique spécial",
    "hydrologie": "Information hydrologique (crue, barrage)",
    "sismique": "Information sismique",
    "feux": "Risque de feux de forêts",
    "industriel": "Information d'un site industriel",
    "terrain": "Constat sur le terrain",
    "autre": "Autre source",
}
# Choix de l'application (L6) : durées proposées, en heures.
DUREES_HEURES = (6, 12, 24, 48, 72)
PRECISION_MAX = 1000
MOTIFS_LEVEE: dict[str, str] = {
    "fin_menace": "Fin de la menace",
    "erreur": "Bulletin émis par erreur",
    "remplace": "Remplacé par un nouveau bulletin",
    "autre": "Autre motif",
}


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


class BulletinVeille(Base):
    """Un bulletin de veille. Jamais supprimé : la levée le termine avant sa fin, avec son motif."""

    __tablename__ = "bulletins_veille"

    id: Mapped[int] = mapped_column(primary_key=True)
    wilaya_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"), index=True)
    auteur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    type_code: Mapped[str] = mapped_column(ForeignKey("types_catastrophe.code"))
    niveau: Mapped[str] = mapped_column(String(24))
    source: Mapped[str] = mapped_column(String(20))
    precision: Mapped[str] = mapped_column(String(PRECISION_MAX), default="")
    # Communes de la wilaya concernées ; vide : toute la wilaya.
    commune_ids: Mapped[list] = mapped_column(JSON, default=list)
    # Zones à risque du référentiel citées par le bulletin (la Protection civile décide de leur surveillance).
    zone_ids: Mapped[list] = mapped_column(JSON, default=list)
    # Correction L6 (11/12) : zones citées que le bulletin a mises sous surveillance (elles étaient « normales »).
    zones_surveillance: Mapped[list] = mapped_column(JSON, default=list)
    debut: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fin: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    leve_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    leve_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    motif_levee: Mapped[str | None] = mapped_column(String(20), nullable=True)

    wilaya: Mapped[Territoire] = relationship(lazy="joined")
    auteur: Mapped[User] = relationship(foreign_keys=[auteur_id], lazy="joined")
    leve_par: Mapped[User | None] = relationship(foreign_keys=[leve_par_id], lazy="joined")
    type_ref: Mapped[TypeCatastrophe] = relationship(lazy="joined")

    @property
    def reference(self) -> str:
        return f"BV-{self.id:04d}"

    def etat(self, now: datetime | None = None) -> str:
        """« levee », « expiree », « a_venir » ou « en_cours »."""
        now = now or _now()
        if self.leve_le is not None:
            return "levee"
        if _aware(self.fin) <= now:
            return "expiree"
        if _aware(self.debut) > now:
            return "a_venir"
        return "en_cours"
