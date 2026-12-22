"""L4 (EQ02-453) : postes de commandement d'un plan déclenché, sur le terrain (tente du PCO) et au poste fixe (PCF).

Décret 19-59, art. 31 (wilaya) et 38 (commune) : le dispositif de commandement comprend un poste de commandement fixe
(PCF), dirigé par l'autorité, où se regroupent les directeurs des modules, et un poste de commandement opérationnel
(PCO), dirigé par la Protection civile, sur les lieux du sinistre. Le reste est un choix de l'application (décision
de l'utilisateur du 11/12, L4) :

- le PCO est une TENTE installée sur le terrain par la Protection civile (module 1 : son directeur, qui dirige le PCO,
  ou son suppléant par délégation) au début de l'intervention, rattachée à un plan actif et à un lieu ; les PCO des autres modules engagés peuvent la REJOINDRE
  (et la quitter) ; elle peut être déplacée et fermée ; elle est fermée d'office à la levée du plan ;
- le POSTE FIXE (un par plan) est choisi par l'autorité du plan (ou son représentant), et peut changer de place ;
- chaque position est soit le GPS de l'appareil du responsable (seulement avec son accord, enregistré et révocable :
  table `accords_geolocalisation`), soit un point choisi sur la carte ; chaque position est gardée (historique des
  déplacements), avec son auteur et sa source, pour la traçabilité ;
- emplacements, motifs de déplacement, de fermeture et de départ : listes prédéfinies (puces) ; « autre » exige une
  précision (dictée).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.access.permissions import RoleCode
from app.core.database import Base
from app.modules.auth.models import User
from app.modules.organismes.models import Module
from app.modules.territoires.models import Territoire

TENTE, FIXE = "tente", "fixe"
NATURES = (TENTE, FIXE)
GPS, CARTE = "gps", "carte"
SOURCES = (GPS, CARTE)
# Poste fixe : lieu officiel dont la position est connue, ou placé au centre du territoire faute de position (lieux.py).
LIEU, CENTRE = "lieu", "centre"

# Emplacements prédéfinis (choix de l'application) ; « autre » exige une précision.
EMPLACEMENTS_TENTE: dict[str, str] = {
    "pres_sinistre": "Près du sinistre, en zone sûre",
    "acces_routier": "Carrefour ou accès routier",
    "place_publique": "Place publique",
    "terrain_degage": "Terrain dégagé",
    "autre": "Autre emplacement",
}
EMPLACEMENTS_FIXE: dict[str, str] = {
    "siege_autorite": "Siège de l'APC ou de la wilaya",
    "siege_protection_civile": "Siège de la Protection civile",
    "daira": "Siège de la daïra",
    "centre_culturel": "Centre culturel",
    # Anciennes valeurs, gardées pour lire les postes déjà déclarés (plus proposées).
    "batiment_public": "Autre bâtiment public",
    "autre": "Autre emplacement",
}
MOTIFS_DEPLACEMENT: dict[str, str] = {
    "evolution_sinistre": "Évolution du sinistre",
    "securite": "Sécurité du poste",
    "acces": "Meilleur accès des secours",
    "rapprochement": "Rapprochement des équipes",
    "autre": "Autre",
}
MOTIFS_FERMETURE: dict[str, str] = {
    "intervention_terminee": "Intervention terminée sur ce lieu",
    "regroupement": "Regroupement avec une autre tente",
    "autre": "Autre",
}
MOTIFS_DEPART: dict[str, str] = {
    "mission_terminee": "Mission du module terminée sur ce lieu",
    "retour_module": "Retour auprès de son module",
    "autre": "Autre",
}
# Motifs posés par l'application (jamais choisis à l'écran).
MOTIFS_AUTOMATIQUES: dict[str, str] = {
    "installation": "Installation",
    "declaration": "Première déclaration",
    "levee_plan": "Levée du plan",
    "autre_tente": "A rejoint une autre tente",
    "tente_fermee": "Tente fermée",
    "plus_en_fonction": "N'est plus en fonction",
}
PRECISION_MAX = 300


def _now() -> datetime:
    return datetime.now(UTC)


class AccordGeolocalisation(Base):
    """Accord d'un compte pour que la position GPS de son appareil soit enregistrée comme position d'un poste de
    commandement. Une ligne par accord donné ; le retrait la termine (jamais supprimée : traçabilité, loi 25-11)."""

    __tablename__ = "accords_geolocalisation"

    id: Mapped[int] = mapped_column(primary_key=True)
    compte_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"), index=True)
    donne_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    retire_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PosteCommandement(Base):
    """Une tente (PCO) ou le poste fixe (PCF) d'un plan, à sa position actuelle (l'historique est dans
    `positions_postes`)."""

    __tablename__ = "postes_commandement"
    __table_args__ = (
        # Un seul poste fixe ouvert par plan ; une seule tente ouverte par plan et par territoire.
        Index("uq_poste_fixe_ouvert", "plan_id", unique=True,
              sqlite_where=text("nature = 'fixe' AND ferme_le IS NULL"),
              postgresql_where=text("nature = 'fixe' AND ferme_le IS NULL")),
        Index("uq_tente_ouverte", "plan_id", "territoire_id", unique=True,
              sqlite_where=text("nature = 'tente' AND ferme_le IS NULL"),
              postgresql_where=text("nature = 'tente' AND ferme_le IS NULL")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    nature: Mapped[str] = mapped_column(String(8))
    # Territoire du poste : celui du PCO qui installe la tente, celui du plan pour le poste fixe.
    territoire_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"))
    # Module qui tient la tente (Protection civile) ; vide pour le poste fixe.
    module_id: Mapped[int | None] = mapped_column(ForeignKey("modules.id"), nullable=True)
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(8))
    precision_m: Mapped[int | None] = mapped_column(Integer, nullable=True)
    emplacement_code: Mapped[str] = mapped_column(String(30))
    emplacement_precision: Mapped[str] = mapped_column(String(PRECISION_MAX), default="")
    installe_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    installe_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    deplace_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ferme_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ferme_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    motif_fermeture_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    motif_fermeture: Mapped[str | None] = mapped_column(String(400), nullable=True)

    territoire: Mapped[Territoire] = relationship(lazy="joined")
    module: Mapped[Module | None] = relationship(lazy="joined")
    installe_par: Mapped[User] = relationship(foreign_keys=[installe_par_id], lazy="joined")
    ferme_par: Mapped[User | None] = relationship(foreign_keys=[ferme_par_id], lazy="joined")
    positions: Mapped[list[PositionPoste]] = relationship(
        back_populates="poste", lazy="selectin", order_by="PositionPoste.id", cascade="all, delete-orphan"
    )
    presences: Mapped[list[PresenceTente]] = relationship(
        back_populates="poste", lazy="selectin", order_by="PresenceTente.id", cascade="all, delete-orphan"
    )

    @property
    def ouvert(self) -> bool:
        return self.ferme_le is None

    @property
    def presents(self) -> list[PresenceTente]:
        return [p for p in self.presences if p.depart_le is None]

    def direction_pco(self) -> dict[int, str]:
        """Qui dirige le PCO dans cette tente, par présence : « directeur » (directeur de la Protection civile, décret
        19-59, art. 31 et 38) ; à défaut « delegation » pour son suppléant arrivé le premier."""
        gens = [p for p in self.presents if p.pco.module_id == self.module_id and p.pco.territoire_id == self.territoire_id]
        directeur = next((p for p in gens if p.pco.role_code == RoleCode.DIRECTEUR_MODULE), None)
        if directeur is not None:
            return {directeur.id: "directeur"}
        suppleant = next((p for p in gens if p.pco.role_code == RoleCode.RESPONSABLE_MODULE), None)
        return {suppleant.id: "delegation"} if suppleant is not None else {}


class PositionPoste(Base):
    """Une position d'un poste (installation, puis chaque déplacement), avec son auteur, sa source et son motif."""

    __tablename__ = "positions_postes"

    id: Mapped[int] = mapped_column(primary_key=True)
    poste_id: Mapped[int] = mapped_column(ForeignKey("postes_commandement.id", ondelete="CASCADE"), index=True)
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(8))
    precision_m: Mapped[int | None] = mapped_column(Integer, nullable=True)
    motif_code: Mapped[str] = mapped_column(String(30))
    motif: Mapped[str] = mapped_column(String(400), default="")
    auteur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    poste: Mapped[PosteCommandement] = relationship(back_populates="positions")
    auteur: Mapped[User] = relationship(lazy="joined")


class PresenceTente(Base):
    """Présence d'un PCO dans une tente : arrivée, départ (et son motif). Un PCO n'est que dans une tente à la fois sur
    un plan."""

    __tablename__ = "presences_tente"
    __table_args__ = (
        Index("uq_presence_ouverte", "plan_id", "pco_id", unique=True,
              sqlite_where=text("depart_le IS NULL"), postgresql_where=text("depart_le IS NULL")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    poste_id: Mapped[int] = mapped_column(ForeignKey("postes_commandement.id", ondelete="CASCADE"), index=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    pco_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"), index=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    territoire_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"))
    arrivee_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    depart_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    motif_depart_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    motif_depart: Mapped[str | None] = mapped_column(String(400), nullable=True)

    poste: Mapped[PosteCommandement] = relationship(back_populates="presences")
    pco: Mapped[User] = relationship(lazy="joined")
    module: Mapped[Module] = relationship(lazy="joined")
    territoire: Mapped[Territoire] = relationship(lazy="joined")
