"""L4 (EQ02-454, tâche A) : ce que le PCF décide et envoie, et ce que les PCF se disent pendant un plan.

Décision de l'utilisateur du 11/12 (décret 19-59, art. 32 et 39 : le PCO formule ses demandes au PCF ; le reste est un
choix de l'application) :

- ce sont les PCF qui parlent aux PCF et qui déploient les agents ; les PCO demandent ;
- DEMANDE INTERNE : le PCO d'une intervention demande à SON PCF des agents en plus (un nombre) et des moyens de
  l'inventaire de son module (avec les quantités), motif prédéfini et précision dictée ; le PCF choisit les agents par
  leur nom, ajuste les quantités et envoie (agents affectés à l'intervention, moyens engagés), ou refuse avec un motif
  prédéfini ; mêmes relances que les renforts (renforts/relance.py) ;
- MOYENS ENVOYÉS : lignes de moyens demandés et envoyés, pour une demande interne ou pour un renfort accepté par le PCF
  du module demandé (renforts/service.py). L'inventaire (table `moyens`) n'est pas modifié : comme pour les points de
  situation, envoyer un moyen ne change pas son état (choix de l'application) ;
- MESSAGES ENTRE PCF : un fil de messages par plan actif entre les PCF des modules mobilisés ; l'autorité du plan et son
  représentant le lisent ; phrase prédéfinie et précision dictée.
- DÉCISIONS DES PCF (suite, tâche 8) : registre des décisions prises par les PCF pendant un plan (motif prédéfini,
  précision dictée, modules concernés), repris par la main courante et le rapport de levée (decisions.py).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, backref, mapped_column, relationship

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.interventions.models import DemandeAppui, Intervention
from app.modules.organismes.models import Module
from app.modules.territoires.models import Territoire

# Demande interne : a_traiter (attend le PCF) | servie (agents et moyens envoyés) | refusee (motif) | annulee
# (intervention close avant la réponse).
A_TRAITER, SERVIE, REFUSEE, ANNULEE = "a_traiter", "servie", "refusee", "annulee"
ETATS_DEMANDE_INTERNE = (A_TRAITER, SERVIE, REFUSEE, ANNULEE)
URGENCES = ("immediat", "des_que_possible")

# Motifs prédéfinis du PCO qui demande (choix de l'application, à faire relire) ; « autre » exige une précision.
MOTIFS_DEMANDE_INTERNE: dict[str, str] = {
    "effectifs_insuffisants": "Effectifs insuffisants sur place",
    "extension_sinistre": "Le sinistre s'étend",
    "releve": "Relève des agents fatigués",
    "materiel_manquant": "Matériel manquant ou en panne",
    "nouvelle_mission": "Nouvelle mission à couvrir",
    "autre": "Autre",
}
# Motifs prédéfinis du PCF qui refuse une demande interne ou un renfort d'un autre module (choix de l'application).
MOTIFS_REFUS_PCF: dict[str, str] = {
    "aucun_agent_disponible": "Aucun agent disponible",
    "moyens_engages_ailleurs": "Moyens déjà engagés ailleurs",
    "hors_attributions": "Mission hors des attributions du module",
    "delai_trop_long": "Délai d'arrivée trop long",
    "situation_maitrisee": "Situation en voie d'être maîtrisée",
    "autre": "Autre",
}
# Phrases prédéfinies des messages entre PCF (choix de l'application, à faire relire) ; « autre » exige une précision.
PHRASES_MESSAGE_PCF: dict[str, str] = {
    "point_moyens": "Point sur les moyens de notre module",
    "besoin_appui": "Nous avons besoin de votre appui",
    "agents_disponibles": "Des agents de notre module sont disponibles",
    "coordination_terrain": "Coordination à organiser sur le terrain",
    "releve_equipes": "Relève de nos équipes prévue",
    "bien_recu": "Bien reçu",
    "autre": "Autre",
}

# Suite, tâche 8 : motifs prédéfinis des décisions d'un PCF (choix de l'application, à faire relire ; aucun texte ne
# les fixe) ; « autre » exige une précision.
MOTIFS_DECISION_PCF: dict[str, str] = {
    "engager_agents": "Engager des agents supplémentaires",
    "redeployer_moyens": "Redéployer des moyens vers un autre secteur",
    "demander_renfort": "Demander un renfort à un autre module",
    "suspendre_action": "Suspendre une action en cours",
    "reprendre_action": "Reprendre une action suspendue",
    "relever_equipes": "Relever les équipes sur le terrain",
    "coordonner_modules": "Coordonner l'action avec d'autres modules",
    "autre": "Autre",
}

NB_AGENTS_MAX = 100
PRECISION_MAX = 500


def _now() -> datetime:
    return datetime.now(UTC)


class DemandeInterne(Base):
    """Le PCO d'une intervention demande à son PCF des agents et des moyens en plus."""

    __tablename__ = "demandes_internes"

    id: Mapped[int] = mapped_column(primary_key=True)
    intervention_id: Mapped[int] = mapped_column(ForeignKey("interventions.id", ondelete="CASCADE"), index=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"), index=True)
    demandeur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    nb_agents: Mapped[int] = mapped_column(Integer, default=0)
    urgence: Mapped[str] = mapped_column(String(20), default="des_que_possible")
    motif_code: Mapped[str] = mapped_column(String(30))
    # Texte complet : libellé du motif, puis la précision dictée.
    motif: Mapped[str] = mapped_column(Text)
    etat: Mapped[str] = mapped_column(String(12), default=A_TRAITER, index=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # Réponse du PCF : agents envoyés (identifiants), refus motivé.
    traite_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    traite_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    agents_envoyes: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)
    refus_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    motif_refus: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Relances du PCF resté muet (mêmes délais que les renforts) et signalement au PCO qui a demandé.
    relances: Mapped[int] = mapped_column(Integer, default=0)
    derniere_relance_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    remontee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    intervention: Mapped[Intervention] = relationship(
        lazy="joined", backref=backref("demandes_internes", lazy="selectin", order_by="DemandeInterne.id")
    )
    module: Mapped[Module] = relationship(lazy="joined")
    demandeur: Mapped[User] = relationship(foreign_keys=[demandeur_id], lazy="joined")
    traite_par: Mapped[User | None] = relationship(foreign_keys=[traite_par_id], lazy="joined")
    lignes: Mapped[list["LigneMoyenPcf"]] = relationship(
        back_populates="demande", lazy="selectin", order_by="LigneMoyenPcf.id"
    )

    @property
    def reference(self) -> str:
        return f"DIA-{self.id:04d}"


class LigneMoyenPcf(Base):
    """Un moyen de l'inventaire demandé (demande interne) et envoyé (demande interne servie ou renfort accepté par le
    PCF). Désignation et type recopiés : la ligne reste lisible si l'inventaire change."""

    __tablename__ = "moyens_envoyes_pcf"

    id: Mapped[int] = mapped_column(primary_key=True)
    demande_id: Mapped[int | None] = mapped_column(
        ForeignKey("demandes_internes.id", ondelete="CASCADE"), nullable=True, index=True
    )
    appui_id: Mapped[int | None] = mapped_column(ForeignKey("demandes_appui.id", ondelete="CASCADE"), nullable=True, index=True)
    moyen_id: Mapped[int | None] = mapped_column(ForeignKey("moyens.id", ondelete="SET NULL"), nullable=True)
    libelle: Mapped[str] = mapped_column(String(120))
    type: Mapped[str] = mapped_column(String(16))
    quantite_demandee: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quantite_envoyee: Mapped[int | None] = mapped_column(Integer, nullable=True)

    demande: Mapped[DemandeInterne | None] = relationship(back_populates="lignes")
    appui: Mapped[DemandeAppui | None] = relationship(
        backref=backref("moyens_envoyes", lazy="selectin", order_by="LigneMoyenPcf.id")
    )


class MessagePcf(Base):
    """Message d'un PCF aux autres PCF du plan (phrase prédéfinie, précision dictée)."""

    __tablename__ = "messages_pcf"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    auteur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    territoire_id: Mapped[int | None] = mapped_column(ForeignKey("territoires.id"), nullable=True)
    phrase_code: Mapped[str] = mapped_column(String(30))
    precision: Mapped[str] = mapped_column(String(500), default="")
    exercice: Mapped[bool] = mapped_column(Boolean, default=False)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)

    auteur: Mapped[User] = relationship(lazy="joined")
    module: Mapped[Module] = relationship(lazy="joined")
    territoire: Mapped[Territoire | None] = relationship(lazy="joined")

    @property
    def phrase(self) -> str:
        return PHRASES_MESSAGE_PCF.get(self.phrase_code, "")


class DecisionPcf(Base):
    """Suite, tâche 8 : décision d'un PCF pendant un plan (motif prédéfini, précision dictée, modules concernés)."""

    __tablename__ = "decisions_pcf"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    auteur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    territoire_id: Mapped[int | None] = mapped_column(ForeignKey("territoires.id"), nullable=True)
    motif_code: Mapped[str] = mapped_column(String(30))
    precision: Mapped[str] = mapped_column(String(500), default="")
    # Numéros des modules concernés (1 à 13), triés.
    modules_concernes: Mapped[list[int]] = mapped_column(JSON, default=list)
    # Fonction de l'auteur au moment de la décision (jamais son nom), pour le rapport de levée.
    fonction: Mapped[str] = mapped_column(String(200), default="")
    exercice: Mapped[bool] = mapped_column(Boolean, default=False)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)

    auteur: Mapped[User] = relationship(lazy="joined")
    module: Mapped[Module] = relationship(lazy="joined")
    territoire: Mapped[Territoire | None] = relationship(lazy="joined")

    @property
    def motif(self) -> str:
        return MOTIFS_DECISION_PCF.get(self.motif_code, "")
