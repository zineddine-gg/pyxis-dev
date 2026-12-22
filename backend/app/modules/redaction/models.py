"""Rédaction du plan ORSEC d'une commune ou d'une wilaya (sprint 3 : D16, D17, EQ02-147, 148, 149, D18, D19).

Le secrétaire général ouvre une version du plan ; une fiche par module (13) est confiée au PCF du module, qui
y inscrit le responsable, ses deux suppléants, les agents (nom, prénom, fonction, deux numéros), les missions
et les moyens. Le secrétaire général relance, revoit chaque fiche, lance les contrôles de cohérence et soumet le
plan à l'autorité (président de l'APC ou wali), qui l'approuve par arrêté. Le plan communal est ensuite visé par le
wali (décret 19-59, art. 10 : « Le plan ORSEC communal est visé par le wali ») : il entre alors en vigueur et la
version précédente est archivée (entrée en vigueur au visa et archivage : choix de l'application). Un plan approuvé (et
visé) n'est plus modifiable : la révision passe par une nouvelle version.

Les tables « plans_orsec » et « activations » du sprint 2 restent en base sans être utilisées : d'où le nom
« plans_orsec_redaction ».
"""

from datetime import UTC, date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.designations.models import Periode
from app.modules.organismes.models import Module
from app.modules.territoires.models import Territoire

ETATS_PLAN = {
    "en_redaction": "En rédaction",
    "soumis": "Soumis à l'approbation",
    # Décret 19-59, art. 10 : le plan communal, approuvé par le P/APC, est visé par le wali. Choix de l'application :
    # il n'est en vigueur (ou approuvé pour le prochain semestre) qu'une fois visé.
    "vise_attente": "Approuvé par le P/APC — en attente du visa du wali",
    # OC-10 : plan du prochain semestre approuvé avant l'échéance ; il entre en vigueur à la bascule.
    "approuve": "Approuvé — en vigueur à l'échéance",
    "en_vigueur": "En vigueur",
    "archive": "Archivé",
}
# Versions « ouvertes » : une seule à la fois par territoire (rédaction, soumission, visa du wali).
ETATS_OUVERTS = ("en_redaction", "soumis", "vise_attente")
# Versions figées : approuvées (et visées pour un plan communal) ou archivées. Plus rien ne s'y modifie, par personne :
# la révision passe par une nouvelle version.
ETATS_FIGES = ("approuve", "en_vigueur", "archive")
ETATS_FICHE = {
    "a_remplir": "À remplir",
    "remise": "Remise au secrétaire général",
    "a_corriger": "À corriger",
    "validee": "Validée",
}


def _now() -> datetime:
    return datetime.now(UTC)


class PlanOrsec(Base):
    __tablename__ = "plans_orsec_redaction"
    __table_args__ = (UniqueConstraint("territoire_id", "version", name="uq_plan_redaction_version"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    territoire_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"), index=True)
    niveau: Mapped[str] = mapped_column(String(12))  # commune | wilaya
    version: Mapped[int] = mapped_column(Integer, default=1)
    etat: Mapped[str] = mapped_column(String(14), default="en_redaction", index=True)
    echeance: Mapped[date | None] = mapped_column(Date, nullable=True)
    ouvert_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    ouvert_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    soumis_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decide_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    decide_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    arrete_numero: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # L5 (EQ02-454) : délibération de l'APC (plan communal) ou de l'APW (plan de wilaya) qui précède l'approbation
    # (décret 19-59, art. 10 : « approuvés [...] après délibération de l'APW [...] ou de l'APC »), numéro et date
    # obligatoires, et scan du plan imprimé, signé et cacheté (PDF ou image). Colonnes ajoutées (database.py).
    deliberation_numero: Mapped[str | None] = mapped_column(String(40), nullable=True)
    deliberation_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    scan_plan: Mapped[str | None] = mapped_column(String(80), nullable=True)
    scan_plan_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Scan du plan communal visé par le wali (signé et cacheté), déposé par le wali avant son visa.
    scan_visa: Mapped[str | None] = mapped_column(String(80), nullable=True)
    scan_visa_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Complément de la tâche 51 (suite 7) : scans des actes signés du dossier d'approbation, déposés par l'autorité
    # du territoire : {"deliberation" | "arrete_designation" | "arrete_approbation": {"fichier": nom, "le": iso}}.
    # Colonne ajoutée (database.py).
    scans_actes: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # Suite 13, tâche 100 (décret 19-59, art. 9) : synthèse de l'analyse des risques (texte dicté, document joint, ou les
    # deux) et déclaration « aucune catastrophe connue » du secrétaire général. Écrites en rédaction seulement, donc
    # figées avec la version. Colonnes ajoutées (database.py).
    synthese_risques: Mapped[str | None] = mapped_column(Text, nullable=True)
    synthese_fichier: Mapped[str | None] = mapped_column(String(80), nullable=True)
    synthese_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    synthese_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    aucune_catastrophe_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    aucune_catastrophe_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    # Suite 4, tâche 26 : copie du document du plan (D48 : fiches, désignations, commission, moyens à signaler, réserves)
    # figée à l'approbation définitive (entrée en vigueur, ou approbation pour le prochain semestre). L'écran et
    # l'impression d'un plan figé lisent cette copie ; vide pour un plan figé avant cette tâche.
    document_fige: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    document_fige_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Visa du wali sur le plan communal approuvé par le P/APC (décret 19-59, art. 10). Colonnes ajoutées (database.py).
    vise_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    vise_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    motif_renvoi: Mapped[str | None] = mapped_column(Text, nullable=True)
    en_vigueur_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    archive_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Dernier rappel de révision envoyé au secrétaire général (art. 46, sprint 4).
    rappel_revision_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # OC-10 : semestre ORSEC du plan (S1, S2). Colonne ajoutée aux bases existantes, sans index (voir database.py).
    periode_id: Mapped[int | None] = mapped_column(ForeignKey("periodes.id"), nullable=True)
    # Résultat des contrôles CC-01 à CC-08 au moment de la soumission.
    controles: Mapped[list] = mapped_column(JSON, default=list)

    territoire: Mapped[Territoire] = relationship(lazy="joined")
    ouvert_par: Mapped[User] = relationship(foreign_keys=[ouvert_par_id], lazy="joined")
    decide_par: Mapped[User | None] = relationship(foreign_keys=[decide_par_id], lazy="joined")
    vise_par: Mapped[User | None] = relationship(foreign_keys=[vise_par_id], lazy="joined")
    periode: Mapped[Periode | None] = relationship(lazy="joined")
    fiches: Mapped[list["FichePlan"]] = relationship(
        back_populates="plan", lazy="selectin", order_by="FichePlan.module_id", cascade="all, delete-orphan"
    )

    @property
    def reference(self) -> str:
        return f"ORSEC-{self.territoire.nom.upper().replace(' ', '')[:12]}-V{self.version}"

    @property
    def libelle(self) -> str:
        quoi = "communal" if self.niveau == "commune" else "de wilaya"
        return f"Plan ORSEC {quoi} — {self.territoire.nom} (version {self.version})"


class FichePlan(Base):
    """Fiche d'un module dans une version du plan. Les personnes sont stockées en JSON :
    {nom, prenom, fonction, organisme, telephone, telephone2, email}."""

    __tablename__ = "fiches_plan"
    __table_args__ = (UniqueConstraint("plan_id", "module_id", name="uq_fiche_plan_module"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans_orsec_redaction.id", ondelete="CASCADE"), index=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    etat: Mapped[str] = mapped_column(String(12), default="a_remplir")
    # PCF du module sur le territoire du plan ; vide si aucun PCF n'existe encore.
    redacteur_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    responsable: Mapped[dict] = mapped_column(JSON, default=dict)
    suppleants: Mapped[list] = mapped_column(JSON, default=list)
    membres: Mapped[list] = mapped_column(JSON, default=list)
    # Missions de la phase d'urgence (les missions d'avant L5 y restent) puis, L5, missions de la phase de relèvement.
    missions: Mapped[list] = mapped_column(JSON, default=list)
    missions_releve: Mapped[list | None] = mapped_column(JSON, default=list, nullable=True)
    moyens: Mapped[list] = mapped_column(JSON, default=list)
    commentaire: Mapped[str | None] = mapped_column(Text, nullable=True)
    remise_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    validee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    relances: Mapped[int] = mapped_column(Integer, default=0)
    derniere_relance_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    maj_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    plan: Mapped[PlanOrsec] = relationship(back_populates="fiches")
    module: Mapped[Module] = relationship(lazy="joined")
    redacteur: Mapped[User | None] = relationship(lazy="joined")


class ImportCsv(Base):
    """Journal des imports de la liste des agents d'une fiche (aperçu, puis application)."""

    __tablename__ = "imports_csv"

    id: Mapped[int] = mapped_column(primary_key=True)
    fiche_id: Mapped[int] = mapped_column(ForeignKey("fiches_plan.id", ondelete="CASCADE"), index=True)
    auteur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    nom_fichier: Mapped[str] = mapped_column(String(160), default="")
    lignes: Mapped[list] = mapped_column(JSON, default=list)
    erreurs: Mapped[list] = mapped_column(JSON, default=list)
    # Agents du fichier sans compte sur la plateforme : le PCF peut demander leur création à l'administrateur.
    a_creer: Mapped[list | None] = mapped_column(JSON, default=list, nullable=True)
    applique: Mapped[bool] = mapped_column(Boolean, default=False)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


ETATS_DEMANDE_COMPTES = {"en_attente": "En attente", "traitee": "Comptes créés", "refusee": "Refusée"}


class DemandeComptes(Base):
    """Demande du PCF à l'administrateur de sa wilaya : créer les comptes des agents qui n'en ont pas.

    lignes : [{nom, prenom, fonction, categorie, telephone, telephone2, commune_id, commune, email, statut,
    compte_id, annee}] ; statut : a_creer | cree | refuse. E-mail par défaut nomprenom@cadm.dz ; mot de passe
    initial : nomprenom suivi de l'année de création du compte (jamais stocké en clair)."""

    __tablename__ = "demandes_comptes"

    id: Mapped[int] = mapped_column(primary_key=True)
    fiche_id: Mapped[int | None] = mapped_column(ForeignKey("fiches_plan.id", ondelete="SET NULL"), nullable=True, index=True)
    demandeur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"), index=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    territoire_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"), index=True)
    lignes: Mapped[list] = mapped_column(JSON, default=list)
    etat: Mapped[str] = mapped_column(String(12), default="en_attente", index=True)
    motif_refus: Mapped[str | None] = mapped_column(Text, nullable=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    traitee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    traitee_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)

    demandeur: Mapped[User] = relationship(foreign_keys=[demandeur_id], lazy="joined")
    traitee_par: Mapped[User | None] = relationship(foreign_keys=[traitee_par_id], lazy="joined")
    module: Mapped[Module] = relationship(lazy="joined")
    territoire: Mapped[Territoire] = relationship(lazy="joined")


# ---------------------------------------------------------------------- OC-12 C1 (D27) : commission
#
# Décret 19-59, art. 8 : la commission est présidée par le secrétaire général et son secrétariat est assuré par la
# Protection civile. Rien d'autre n'est écrit : l'art. 13 renvoie à un guide ministériel que nous n'avons pas, et la
# composition de la commission est fixée par un arrêté que nous n'avons pas non plus. Choix de l'application (OC-12) :
# le SG convoque les directeurs des 13 modules du territoire ; chacun accuse réception de la convocation, pointe sa
# présence, et dépose ses remarques ; le secrétariat (module 1, Protection civile, art. 8) rédige le brouillon du
# procès-verbal, le SG le relit et le clôt. Aucun vote ni position
# « d'accord / pas d'accord » : aucun texte ne le prévoit.

ETATS_REUNION = {
    "convoquee": "Convoquée",
    "pv_clos": "Procès-verbal clos",
    "annulee": "Annulée",
}
# Points de l'ordre du jour proposés au SG (choix de l'application, pas une liste officielle) ; « autre » demande une
# précision. Ordre d'affichage : celui du dictionnaire.
POINTS_ORDRE_DU_JOUR = {
    "examen_projet": "Examen du projet de plan ORSEC",
    "examen_fiches": "Examen des fiches des modules",
    "moyens": "Recensement des moyens humains et matériels",
    "coordination": "Coordination entre les modules",
    "renvoi": "Suite donnée au renvoi du plan par l'autorité",
    "revision": "Révision du plan en vigueur",
    "autre": "Autre point",
}


class ReunionCommission(Base):
    """Réunion de la commission sur une version du plan en rédaction. Le PV (contenu figé à la clôture) est
    stocké en JSON : {président, secrétariat, date, lieu, ordre du jour, présents, absents, remarques, texte, ...}."""

    __tablename__ = "reunions_commission"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans_orsec_redaction.id", ondelete="CASCADE"), index=True)
    convoquee_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    convoquee_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    date_reunion: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    lieu: Mapped[str] = mapped_column(String(200))
    # Texte complet de l'ordre du jour (libellés des points choisis, puis la précision) ; codes dans `points_odj`.
    ordre_du_jour: Mapped[str] = mapped_column(Text)
    points_odj: Mapped[list | None] = mapped_column(JSON, nullable=True)
    precision_odj: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Semestre ORSEC du plan au moment de la convocation : un PV clos pour un autre semestre (plan rattaché au
    # semestre suivant par la bascule) ne vaut plus pour la soumission. Vide si le plan n'a pas encore de semestre.
    periode_id: Mapped[int | None] = mapped_column(ForeignKey("periodes.id"), nullable=True)
    etat: Mapped[str] = mapped_column(String(12), default="convoquee", index=True)
    # Texte du procès-verbal rédigé par le SG (brouillon tant que la réunion est convoquée, figé dans `pv` ensuite).
    texte_pv: Mapped[str | None] = mapped_column(Text, nullable=True)
    pv_clos_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    pv_clos_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    pv: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    motif_annulation: Mapped[str | None] = mapped_column(Text, nullable=True)

    plan: Mapped[PlanOrsec] = relationship()
    convoquee_par: Mapped[User] = relationship(foreign_keys=[convoquee_par_id], lazy="joined")
    pv_clos_par: Mapped[User | None] = relationship(foreign_keys=[pv_clos_par_id], lazy="joined")
    convocations: Mapped[list["ConvocationCommission"]] = relationship(
        back_populates="reunion", lazy="selectin", order_by="ConvocationCommission.module_id", cascade="all, delete-orphan"
    )
    remarques: Mapped[list["RemarqueCommission"]] = relationship(
        back_populates="reunion", lazy="selectin", order_by="RemarqueCommission.id", cascade="all, delete-orphan"
    )


class ConvocationCommission(Base):
    """Convocation d'un module à une réunion (une par module du plan) : directeur prévenu à la convocation (vide si
    le module n'avait pas de directeur désigné), accusé de lecture, pointage de présence."""

    __tablename__ = "convocations_commission"
    __table_args__ = (UniqueConstraint("reunion_id", "module_id", name="uq_convocation_reunion_module"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    reunion_id: Mapped[int] = mapped_column(ForeignKey("reunions_commission.id", ondelete="CASCADE"), index=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    # Directeur prévenu à la convocation, puis celui qui a lu ou pointé en dernier.
    directeur_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    convoque_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    lue_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    present_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    reunion: Mapped[ReunionCommission] = relationship(back_populates="convocations")
    module: Mapped[Module] = relationship(lazy="joined")
    directeur: Mapped[User | None] = relationship(foreign_keys=[directeur_id], lazy="joined")


class RemarqueCommission(Base):
    """Remarque d'un module présent à la réunion, éventuellement sur une fiche du plan. Plusieurs par module ; retirée
    par le directeur du module tant que le PV n'est pas clos."""

    __tablename__ = "remarques_commission"

    id: Mapped[int] = mapped_column(primary_key=True)
    reunion_id: Mapped[int] = mapped_column(ForeignKey("reunions_commission.id", ondelete="CASCADE"), index=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    auteur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    fiche_id: Mapped[int | None] = mapped_column(ForeignKey("fiches_plan.id", ondelete="SET NULL"), nullable=True)
    texte: Mapped[str] = mapped_column(Text)
    creee_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    reunion: Mapped[ReunionCommission] = relationship(back_populates="remarques")
    module: Mapped[Module] = relationship(lazy="joined")
    auteur: Mapped[User] = relationship(foreign_keys=[auteur_id], lazy="joined")
    fiche: Mapped[FichePlan | None] = relationship(lazy="joined")


# ---------------------------------------------------------------------- L5 (EQ02-454) : historique des catastrophes
#
# Fiche 01 du plan : catastrophes passées du territoire. Les plans levés de l'application y figurent d'office (leur
# rapport de levée : date, type, gravité, bilan) ; ce tableau-ci ne garde que les événements saisis à la main par le
# secrétaire général, pour ceux d'avant l'application. Une ligne n'est jamais supprimée : elle est retirée avec un
# motif (comme une zone à risque). Choix de l'application (OC-…) : bilan en chiffres (les mêmes que les points de
# situation), gravité « normale » ou « critique » comme un plan, précision dictée facultative.

class EvenementHistorique(Base):
    __tablename__ = "historique_catastrophes"

    id: Mapped[int] = mapped_column(primary_key=True)
    territoire_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"), index=True)
    date_evenement: Mapped[date] = mapped_column(Date)
    type_code: Mapped[str] = mapped_column(String(4))
    gravite: Mapped[str] = mapped_column(String(10), default="normale")
    # Bilan : {deces, blesses, disparus, sinistres, heberges}, chiffres connus seulement.
    bilan: Mapped[dict] = mapped_column(JSON, default=dict)
    precision: Mapped[str | None] = mapped_column(Text, nullable=True)
    cree_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    actif: Mapped[bool] = mapped_column(Boolean, default=True)
    motif_retrait: Mapped[str | None] = mapped_column(Text, nullable=True)
    retire_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    retire_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    territoire: Mapped[Territoire] = relationship(lazy="joined")
    cree_par: Mapped[User] = relationship(foreign_keys=[cree_par_id], lazy="joined")
