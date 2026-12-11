"""L4 (EQ02-454) : registre des réquisitions d'un plan déclenché.

Décret 19-59, art. 42 et loi 24-04, art. 70 : l'autorité qui conduit le plan peut réquisitionner des personnes et des
moyens. La forme du registre est un choix de l'application (décision de l'utilisateur du 11/12, L4) :

- il est tenu par l'autorité du plan (P/APC ou wali, ou son représentant en cours, `conduit_crise`) ;
- chaque ligne dit ce qui est réquisitionné (personne ou moyen, catégorie prédéfinie, désignation, quantité), son
  propriétaire, le motif (liste prédéfinie, « autre » exige une précision), la référence de l'arrêté de réquisition,
  la durée (début, fin prévue) puis la restitution (date, état au retour choisi dans une liste) ;
- une réquisition n'est enregistrée que sur un plan déclenché ; la restitution reste possible après la levée (le bien
  est rendu après la crise) et met à jour la section « réquisitions » du rapport de levée ;
- chaque action est journalisée sur le plan (main courante, réservée à l'autorité et aux PCF, comme le registre) avec
  le marqueur d'exercice. Jamais de ligne supprimée (traçabilité).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.territoires.models import Territoire

PERSONNE, MOYEN = "personne", "moyen"
NATURES = {PERSONNE: "Personne", MOYEN: "Moyen"}

# Listes prédéfinies : choix de l'application (aucune nomenclature officielle fournie).
CATEGORIES_MOYEN: dict[str, str] = {
    "vehicule": "Véhicule",
    "engin": "Engin de travaux",
    "materiel": "Matériel et équipement",
    "local": "Local ou bâtiment",
    "terrain": "Terrain",
    "ravitaillement": "Vivres, eau ou carburant",
    "autre": "Autre moyen",
}
CATEGORIES_PERSONNE: dict[str, str] = {
    "sante": "Personnel de santé",
    "technicien": "Technicien ou ouvrier qualifié",
    "conducteur": "Conducteur d'engin ou de véhicule",
    "autre": "Autre personne",
}
MOTIFS_REQUISITION: dict[str, str] = {
    "secours": "Secours et sauvetage des personnes",
    "soins": "Soins aux victimes",
    "hebergement": "Hébergement provisoire des sinistrés",
    "transport": "Transport des sinistrés ou des secours",
    "travaux": "Travaux urgents (déblaiement, réparation)",
    "ravitaillement": "Ravitaillement en eau, vivres ou énergie",
    "autre": "Autre",
}
ETATS_RETOUR_MOYEN: dict[str, str] = {
    "bon_etat": "Rendu en bon état",
    "usure": "Rendu avec une usure normale",
    "endommage": "Rendu endommagé",
    "detruit": "Détruit ou perdu",
    "autre": "Autre",
}
ETATS_RETOUR_PERSONNE: dict[str, str] = {
    "liberee": "Libérée de la réquisition",
    "autre": "Autre",
}
# États au retour qui exigent une précision (dommage à décrire) : choix de l'application.
ETATS_A_PRECISER = {"endommage", "detruit", "autre"}

DESIGNATION_MIN, DESIGNATION_MAX = 2, 120
PROPRIETAIRE_MIN, PROPRIETAIRE_MAX = 2, 120
ARRETE_MIN, ARRETE_MAX = 2, 60
QUANTITE_MAX = 99_999
PRECISION_MAX = 300
DUREE_MAX_JOURS = 365


def _now() -> datetime:
    return datetime.now(UTC)


class Requisition(Base):
    __tablename__ = "requisitions"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    territoire_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"))
    nature: Mapped[str] = mapped_column(String(10))
    categorie: Mapped[str] = mapped_column(String(30))
    designation: Mapped[str] = mapped_column(String(DESIGNATION_MAX))
    quantite: Mapped[int] = mapped_column(Integer, default=1)
    proprietaire: Mapped[str] = mapped_column(String(PROPRIETAIRE_MAX))
    motif_code: Mapped[str] = mapped_column(String(30))
    motif_precision: Mapped[str] = mapped_column(String(PRECISION_MAX), default="")
    reference_arrete: Mapped[str] = mapped_column(String(ARRETE_MAX))
    debut: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fin_prevue: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    exercice: Mapped[bool] = mapped_column(Boolean, default=False)
    cree_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    # Autorité au nom de laquelle le représentant a enregistré la réquisition (vide si l'autorité l'a fait elle-même).
    au_nom_de_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    restitue_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    restitue_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    etat_retour_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    etat_retour_precision: Mapped[str | None] = mapped_column(String(PRECISION_MAX), nullable=True)

    territoire: Mapped[Territoire] = relationship(lazy="joined")
    cree_par: Mapped[User] = relationship(foreign_keys=[cree_par_id], lazy="joined")
    au_nom_de: Mapped[User | None] = relationship(foreign_keys=[au_nom_de_id], lazy="joined")
    restitue_par: Mapped[User | None] = relationship(foreign_keys=[restitue_par_id], lazy="joined")

    @property
    def restituee(self) -> bool:
        return self.restitue_le is not None

    @property
    def categorie_libelle(self) -> str:
        table = CATEGORIES_PERSONNE if self.nature == PERSONNE else CATEGORIES_MOYEN
        return table.get(self.categorie, self.categorie)

    @property
    def motif_libelle(self) -> str:
        return MOTIFS_REQUISITION.get(self.motif_code, self.motif_code)

    @property
    def etat_retour_libelle(self) -> str | None:
        if self.etat_retour_code is None:
            return None
        table = ETATS_RETOUR_PERSONNE if self.nature == PERSONNE else ETATS_RETOUR_MOYEN
        return table.get(self.etat_retour_code, self.etat_retour_code)
