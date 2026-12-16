"""Interventions d'un module sur un signalement, affectations des agents et demandes d'appui."""

from datetime import UTC, datetime
import enum
from typing import Any
import uuid

from sqlalchemy import BigInteger, Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text, UUID
from sqlalchemy.orm import Mapped, backref, mapped_column, relationship

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.organismes.models import Module
from app.modules.signalements.models import Signalement

ETATS_INTERVENTION = ("en_cours", "maitrisee", "hors_controle", "terminee")
ETATS_AFFECTATION = ("affecte", "en_route", "sur_place", "termine")
ACTIVES = ("en_cours", "hors_controle")
# Missions d'un renfort (OC-11), cochées par les agents envoyés.
ETATS_MISSION = ("a_faire", "en_cours", "faite")
# Ce que l'agent de terrain annonce à son PCO (l'équivalent du message radio).
NIVEAUX_ALERTE = {"hors_controle": "situation hors de contrôle", "tres_grave": "situation très grave"}
# L1 (décret 19-59, art. 32 et 39 : le PCO formule ses besoins au PCF) : motifs prédéfinis du PCF qui refuse de
# transmettre une demande de renfort de son PCO. « autre » exige une précision. Libellés français (notifications,
# journal) ; l'écran les traduit.
MOTIFS_REJET_RENFORT: dict[str, str] = {
    "moyens_suffisants": "Les moyens déjà engagés suffisent",
    "module_non_adapte": "Module non adapté à la mission demandée",
    "deja_sur_place": "Le module est déjà sur place",
    "situation_maitrisee": "Situation en voie d'être maîtrisée",
    "autre": "Autre",
}
# Comment une demande de renfort a été transmise au module demandé : validée par le PCF, demandée par le PCF lui-même
# (validation implicite), transmise directement faute de PCF joignable, ou transmise d'office après les relances
# restées sans réponse du PCF (la chaîne ne s'arrête jamais).
VALIDATIONS_RENFORT = ("pcf", "implicite", "sans_pcf", "sans_reponse")


def _now() -> datetime:
    return datetime.now(UTC)


class Intervention(Base):
    __tablename__ = "interventions"

    id: Mapped[int] = mapped_column(primary_key=True)
    signalement_id: Mapped[int] = mapped_column(ForeignKey("signalements.id"), index=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"), index=True)
    responsable_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    etat: Mapped[str] = mapped_column(String(16), default="en_cours", index=True)
    debut: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    fin: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    motif_hors_controle: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Le PCO a déclaré « hors de contrôle » et le PCF a été prévenu à cette date.
    pcf_saisi_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Un plan communal de ce type est déjà déclenché : le PCF a demandé au président de l'APC de saisir le wali.
    escalade_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Retour d'expérience facultatif de la Protection civile à la clôture (OC-11).
    retour_commentaire: Mapped[str | None] = mapped_column(Text, nullable=True)

    signalement: Mapped[Signalement] = relationship(
        lazy="joined", backref=backref("interventions", lazy="selectin", order_by="Intervention.id")
    )
    module: Mapped[Module] = relationship(lazy="joined")
    responsable: Mapped[User] = relationship(lazy="joined")
    affectations: Mapped[list["AffectationAgent"]] = relationship(
        back_populates="intervention", lazy="selectin", order_by="AffectationAgent.id"
    )
    appuis: Mapped[list["DemandeAppui"]] = relationship(
        back_populates="intervention", lazy="selectin", order_by="DemandeAppui.id",
        foreign_keys="DemandeAppui.intervention_id",
    )
    # Demandes de renfort auxquelles cette intervention répond (OC-11).
    renforts_recus: Mapped[list["DemandeAppui"]] = relationship(
        back_populates="intervention_renfort", lazy="selectin", order_by="DemandeAppui.id",
        foreign_keys="DemandeAppui.intervention_renfort_id",
    )

    @property
    def reference(self) -> str:
        return f"INT-{self.id:04d}"

    @property
    def active(self) -> bool:
        return self.etat in ACTIVES


class AffectationAgent(Base):
    __tablename__ = "affectations"

    id: Mapped[int] = mapped_column(primary_key=True)
    intervention_id: Mapped[int] = mapped_column(ForeignKey("interventions.id", ondelete="CASCADE"), index=True)
    agent_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"), index=True)
    etat: Mapped[str] = mapped_column(String(16), default="affecte")
    compte_rendu: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Dernière alerte envoyée par l'agent à son PCO (hors de contrôle ou très grave).
    alerte_niveau: Mapped[str | None] = mapped_column(String(16), nullable=True)
    alerte_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    alerte_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    affecte_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # Heure réelle du dernier changement d'état (celle du téléphone si l'agent était hors ligne).
    etat_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    maj_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    intervention: Mapped[Intervention] = relationship(back_populates="affectations", lazy="joined")
    agent: Mapped[User] = relationship(lazy="joined")


class DemandeAppui(Base):
    """Demande de renfort de la Protection civile à un module (OC-11 ; « demande d'appui » jusqu'au sprint 6)."""

    __tablename__ = "demandes_appui"

    id: Mapped[int] = mapped_column(primary_key=True)
    intervention_id: Mapped[int] = mapped_column(ForeignKey("interventions.id", ondelete="CASCADE"), index=True)
    module_sollicite_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    demandeur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    # a_valider (L1 : attend la validation du PCF du module demandeur) | rejetee (refusée par ce PCF, motif) |
    # envoyee (transmise au module demandé) | acceptee (le module sollicité envoie ses agents) | refusee (motif) |
    # annulee (intervention close)
    etat: Mapped[str] = mapped_column(String(16), default="envoyee")
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # immediat | des_que_possible
    urgence: Mapped[str] = mapped_column(String(20), default="des_que_possible")
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Périmètre : cercle centré sur la position du signalement.
    perimetre_rayon_m: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Point de rendez-vous facultatif (par défaut : le lieu du signalement).
    rdv_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    rdv_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    rdv_texte: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # Codes des suggestions montrées à l'écran (celles non choisies comptent aussi pour l'apprentissage futur).
    suggestions_proposees: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    motif_refus: Mapped[str | None] = mapped_column(Text, nullable=True)
    repondu_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    repondu_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    intervention_renfort_id: Mapped[int | None] = mapped_column(ForeignKey("interventions.id"), nullable=True)
    # OC-13 C3 (D39) : relances parvenues au PCO demandé tant qu'il n'a pas répondu, heure de la dernière, et heure à
    # laquelle le renfort sans réponse a été signalé au PCF du module demandé et à celui de la Protection civile.
    relances: Mapped[int] = mapped_column(Integer, default=0)
    derniere_relance_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    remontee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # L1 (décret 19-59, art. 32 et 39) : validation par le PCF du module demandeur avant la transmission au module
    # demandé. `transmise_le` vide : ancienne demande, transmise à sa création (`cree_le`).
    transmise_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    validation: Mapped[str | None] = mapped_column(String(12), nullable=True)
    valide_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    valide_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Refus du PCF : motif prédéfini (MOTIFS_REJET_RENFORT) et texte complet (libellé + précision).
    rejet_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    motif_rejet: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Relances du PCF tant qu'il n'a pas validé (même délai que les relances du module demandé).
    relances_pcf: Mapped[int] = mapped_column(Integer, default=0)
    derniere_relance_pcf_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # L4 (11/12, décision de l'utilisateur : les PCF parlent aux PCF et déploient les agents) : « pcf » = la demande
    # transmise va au PCF du module demandé, qui accepte en envoyant ses agents ou refuse ; vide = circuit de l'OC-11
    # (le PCO du module demandé répond) : demandes d'avant L4, ou module demandé sans PCF joignable (repli, choix de
    # l'application : la chaîne ne s'arrête jamais). Les colonnes `relances` et `derniere_relance_le` comptent alors les
    # relances du PCF du module demandé.
    circuit: Mapped[str | None] = mapped_column(String(8), nullable=True)
    # Refus du PCF du module demandé : motif prédéfini (demandes_pcf.models.MOTIFS_REFUS_PCF), texte dans motif_refus.
    refus_code: Mapped[str | None] = mapped_column(String(30), nullable=True)

    @property
    def depart_le(self) -> datetime:
        """Heure à laquelle la demande est arrivée au module demandé (délais des relances et de la remontée)."""
        return self.transmise_le or self.cree_le

    intervention: Mapped[Intervention] = relationship(back_populates="appuis", foreign_keys=[intervention_id])
    intervention_renfort: Mapped[Intervention | None] = relationship(
        back_populates="renforts_recus", foreign_keys=[intervention_renfort_id]
    )
    module_sollicite: Mapped[Module] = relationship(lazy="joined")
    demandeur: Mapped[User] = relationship(foreign_keys=[demandeur_id], lazy="joined")
    repondu_par: Mapped[User | None] = relationship(foreign_keys=[repondu_par_id], lazy="joined")
    valide_par: Mapped[User | None] = relationship(foreign_keys=[valide_par_id], lazy="joined")
    missions: Mapped[list["MissionRenfort"]] = relationship(
        back_populates="appui", lazy="selectin", order_by="MissionRenfort.id"
    )


class MissionRenfort(Base):
    """Une mission d'une demande de renfort : suggestion choisie (parfois modifiée) ou mission écrite à la main.

    `code`, `origine`, `modifiee`, `etat` et `utile` servent aux retours d'expérience (apprentissage futur).
    """

    __tablename__ = "missions_renfort"

    id: Mapped[int] = mapped_column(primary_key=True)
    appui_id: Mapped[int] = mapped_column(ForeignKey("demandes_appui.id", ondelete="CASCADE"), index=True)
    code: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    origine: Mapped[str] = mapped_column(String(10), default="libre")  # dpc | equipe | libre
    texte: Mapped[str] = mapped_column(String(300))
    modifiee: Mapped[bool] = mapped_column(Boolean, default=False)
    etat: Mapped[str] = mapped_column(String(12), default="a_faire")
    etat_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    agent_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    utile: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    appui: Mapped[DemandeAppui] = relationship(back_populates="missions")
    agent: Mapped[User | None] = relationship(lazy="joined")


class TypeActionHorsLigne(str, enum.Enum):
    CHANGEMENT_ETAT_TACHE = "CHANGEMENT_ETAT_TACHE"
    DEPOT_COMPTE_RENDU = "DEPOT_COMPTE_RENDU"
    REPONSE_APPEL_PCO = "REPONSE_APPEL_PCO"
    ALERTE_URGENCE_PCO = "ALERTE_URGENCE_PCO"


class StatutSynchronisation(str, enum.Enum):
    EN_ATTENTE = "EN_ATTENTE"
    INTEGRE = "INTEGRE"
    REFUSE = "REFUSE"


class EnvoiDiffere(Base):
    """Journal de réconciliation des actions hors ligne pour les agents terrain (D6 & D7)."""

    __tablename__ = "envoi_differe"
    __table_args__ = (
        Index("idx_envoi_differe_agent", "agent_id", "statut"),
    )

    action_uuid: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    agent_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("utilisateurs.id", ondelete="CASCADE"), index=True)
    intervention_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("interventions.id", ondelete="SET NULL"), nullable=True, index=True
    )

    type_action: Mapped[str] = mapped_column(String(40))
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON)

    date_action_reelle: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    date_reception_serveur: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    statut: Mapped[str] = mapped_column(String(20), default="EN_ATTENTE", index=True)
    motif_refus: Mapped[str | None] = mapped_column(String(255), nullable=True)
    est_doublon: Mapped[bool] = mapped_column(Boolean, default=False)

    agent: Mapped[User] = relationship(lazy="joined")
    intervention: Mapped[Intervention | None] = relationship(lazy="joined")

