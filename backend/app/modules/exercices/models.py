"""Programme annuel des exercices d'un territoire (L6, EQ02-455 ; décret 19-59, art. 47).

Une ligne par exercice programmé : date, type de risque (C1 à C10), territoire, et, une fois lancé, le plan déclenché en
exercice (`plans.exercice`). Le rappel avant la date, son délai, les motifs d'annulation et le fait que le titulaire de
l'autorité programme sont des choix de l'application (L6, à valider). Les scénarios et l'entraînement par l'IA sont au
pôle IA (IA1, IA2, IA4) : rien ici.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.auth.models import User
from app.modules.organismes.models import TypeCatastrophe
from app.modules.plans.models import Plan
from app.modules.territoires.models import Territoire

STATUTS_EXERCICE = {"prevu": "Programmé", "lance": "Lancé", "annule": "Annulé"}
# Choix de l'application (L6) : motifs prédéfinis d'annulation ; « autre » exige une précision.
MOTIFS_ANNULATION: dict[str, str] = {
    "crise_reelle": "Crise réelle en cours",
    "meteo": "Conditions météorologiques",
    "moyens": "Moyens indisponibles",
    "report": "Report à une autre date",
    "autre": "Autre motif",
}
PRECISION_MAX = 300
# Correction L6 (11/12) : art. 47, programme « en concertation avec la protection civile ». Le PCF du module 1 du
# territoire donne un avis avant que l'autorité arrête l'exercice (choix de l'application : deux avis possibles).
AVIS_PC: dict[str, str] = {
    "favorable": "Avis favorable",
    "reserves": "Avis favorable avec réserves",
}
# Choix de l'application (L6) : rappel envoyé une fois, 7 jours avant la date (ou dès la programmation si elle est plus
# proche).
RAPPEL_JOURS = 7
# Lot 1 (18/12, choix de l'application, réglage de l'administrateur) : qui pilote un exercice (le lance, envoie le
# signalement de départ, le termine). Le chef de projet n'a pas encore choisi : le secrétaire général du territoire
# par défaut (il ne joue pas : l'autorité, elle, accepte la demande de déclenchement).
PILOTES_EXERCICE: dict[str, str] = {
    "secretaire_general": "Secrétaire général du territoire",
    "autorite": "Autorité du territoire (président de l'APC ou wali)",
}
PILOTE_PAR_DEFAUT = "secretaire_general"
# Relecture des lots 0-1 (choix de l'application) : fin d'un exercice lancé.
FINS_EXERCICE: dict[str, str] = {
    "terminee": "Terminé par le pilote",
    "interrompue": "Interrompu par l'autorité : le réel passe d'abord",
}
# Suite 13, tâche 102 (choix de l'application) : pourquoi l'autorité interrompt un exercice, en français et en arabe (repris
# dans le rapport de l'exercice, art. 48) ; « autre » exige une précision.
MOTIF_INTERRUPTION_PAR_DEFAUT = "evenement_reel"
MOTIFS_INTERRUPTION: dict[str, tuple[str, str]] = {
    "evenement_reel": ("Le réel passe d'abord", "الحقيقي أولا"),
    "securite": ("Sécurité des participants", "سلامة المشاركين"),
    "meteo": ("Conditions météorologiques", "الأحوال الجوية"),
    "moyens": ("Moyens indisponibles", "عدم توفر الوسائل"),
    "autre": ("Autre motif", "سبب آخر"),
}
# Choix de l'application : un exercice lancé depuis plus de 12 heures sans être terminé est rappelé au pilote et à
# l'autorité (une fois). Remplace la règle « exercice resté ouvert » du conseiller, muet pendant l'exercice.
OUVERT_RAPPEL_HEURES = 12


def _now() -> datetime:
    return datetime.now(UTC)


class ExerciceProgramme(Base):
    """Un exercice du programme annuel. Jamais supprimé : l'annulation le garde avec son motif."""

    __tablename__ = "exercices_programmes"

    id: Mapped[int] = mapped_column(primary_key=True)
    territoire_id: Mapped[int] = mapped_column(ForeignKey("territoires.id"), index=True)
    annee: Mapped[int] = mapped_column(Integer, index=True)
    date_prevue: Mapped[date] = mapped_column(Date)
    type_code: Mapped[str] = mapped_column(ForeignKey("types_catastrophe.code"))
    statut: Mapped[str] = mapped_column(String(10), default="prevu", index=True)
    cree_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # Plan déclenché en exercice au lancement (lien vers la console du plan).
    plan_id: Mapped[int | None] = mapped_column(ForeignKey("plans.id"), nullable=True)
    lance_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    annule_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    annule_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    motif_annulation: Mapped[str | None] = mapped_column(String(20), nullable=True)
    precision_annulation: Mapped[str] = mapped_column(String(PRECISION_MAX), default="")
    rappel_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Correction L6 (11/12, art. 47) : avis de la Protection civile (PCF du module 1), puis arrêt par l'autorité.
    avis_pc: Mapped[str | None] = mapped_column(String(12), nullable=True)
    avis_precision: Mapped[str] = mapped_column(String(PRECISION_MAX), default="")
    avis_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    avis_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    arrete_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    arrete_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    # Lot 1 (18/12, choix de l'application) : le pilote lance l'exercice (sans plan), envoie le signalement de départ,
    # puis termine l'exercice. Le plan d'exercice vient du vrai circuit (demande acceptée par l'autorité).
    lance_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    termine_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    termine_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    # Relecture des lots 0-1 (choix de l'application) : comment l'exercice a fini (« terminee » par le pilote,
    # « interrompue » par l'autorité parce que le réel passe d'abord) ; rappel « exercice resté ouvert » (une fois).
    fin: Mapped[str | None] = mapped_column(String(12), nullable=True)
    # Suite 13, tâche 102 : motif de l'interruption (MOTIFS_INTERRUPTION) et précision dictée.
    motif_fin: Mapped[str | None] = mapped_column(String(20), nullable=True)
    precision_fin: Mapped[str] = mapped_column(String(PRECISION_MAX), default="")
    ouvert_rappel_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Suite 9, tâche 68 (choix de l'application) : scénario de l'exercice (généré pour lui, validé par le pilote) et
    # heure où le pilote l'a démarré (signalement de départ ; les événements prévus partent à partir de là).
    scenario_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    demarre_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    territoire: Mapped[Territoire] = relationship(lazy="joined")
    type_ref: Mapped[TypeCatastrophe] = relationship(lazy="joined")
    cree_par: Mapped[User] = relationship(foreign_keys=[cree_par_id], lazy="joined")
    annule_par: Mapped[User | None] = relationship(foreign_keys=[annule_par_id], lazy="joined")
    avis_par: Mapped[User | None] = relationship(foreign_keys=[avis_par_id], lazy="joined")
    arrete_par: Mapped[User | None] = relationship(foreign_keys=[arrete_par_id], lazy="joined")
    lance_par: Mapped[User | None] = relationship(foreign_keys=[lance_par_id], lazy="joined")
    termine_par: Mapped[User | None] = relationship(foreign_keys=[termine_par_id], lazy="joined")

    @property
    def en_cours(self) -> bool:
        """Lot 1, corrigé à la relecture : exercice lancé, pas encore terminé (par le pilote) ni interrompu (par
        l'autorité). La levée de son plan d'exercice ne le termine pas : d'autres plans peuvent porter cet exercice
        (plan de wilaya demandé au niveau supérieur), des demandes peuvent attendre ; le pilote le termine ensuite."""
        return self.statut == "lance" and self.termine_le is None
    plan: Mapped[Plan | None] = relationship(lazy="joined")


def raison_de_fin(exercice: ExerciceProgramme) -> tuple[str, str]:
    """Suite 13, tâche 102 : pourquoi l'exercice est fini, en français et en arabe."""
    if exercice.fin != "interrompue":
        return "Exercice mené à son terme et terminé par le pilote", "انتهى التمرين وأنهاه القائد"
    fr, ar = MOTIFS_INTERRUPTION.get(exercice.motif_fin or MOTIF_INTERRUPTION_PAR_DEFAUT, MOTIFS_INTERRUPTION["autre"])
    return f"Interrompu par l'autorité : {fr[:1].lower()}{fr[1:]}", f"أوقفته السلطة: {ar}"


# ---------------------------------------------------------------------- suite 9, tâche 65 : note de l'exercice

# Parties de la note (choix de l'application) : note globale, chaîne d'alerte, autorité, un module.
CIBLES_NOTE = ("global", "chaine", "autorite", "module")
# Commentaire du bilan : écrit par les règles (toujours), ou relecture de l'IA (route « après l'exercice », suite 6).
SOURCES_COMMENTAIRE = ("regles", "ia")


class ExerciceNote(Base):
    """Suite 9, tâche 65 : une note de l'exercice, calculée par des règles (exercices/notation.py), sur 20. Le détail
    garde chaque critère, ses points et chaque point perdu avec sa raison (fr et ar) ; la version de la grille et les
    poids du moment sont gardés pour relire une note ancienne. Recalculée, la ligne est remplacée."""

    __tablename__ = "exercice_notes"
    __table_args__ = (UniqueConstraint("exercice_id", "cible", "module_numero", name="uq_exercice_note"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    exercice_id: Mapped[int] = mapped_column(ForeignKey("exercices_programmes.id", ondelete="CASCADE"), index=True)
    plan_id: Mapped[int | None] = mapped_column(ForeignKey("plans.id"), nullable=True)
    cible: Mapped[str] = mapped_column(String(10))
    module_numero: Mapped[int | None] = mapped_column(Integer, nullable=True)
    note: Mapped[float] = mapped_column(Float)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    version_grille: Mapped[str] = mapped_column(String(40))
    commentaire_fr: Mapped[str] = mapped_column(Text, default="")
    commentaire_ar: Mapped[str] = mapped_column(Text, default="")
    commentaire_source: Mapped[str] = mapped_column(String(8), default="regles")
    calculee_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    calculee_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)


class ExerciceConstat(Base):
    """Suite 9, tâche 65 : action du référentiel que la machine ne voit pas dans les tables (contrôle « manuel ») ;
    le pilote constate qu'elle est faite ou non. Sans constat, elle n'est pas comptée dans la note."""

    __tablename__ = "exercice_constats"
    __table_args__ = (UniqueConstraint("exercice_id", "code", name="uq_exercice_constat"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    exercice_id: Mapped[int] = mapped_column(ForeignKey("exercices_programmes.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(20))
    fait: Mapped[bool] = mapped_column(Boolean)
    par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"))
    le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ExerciceInjection(Base):
    """Suite 9, tâche 68 : un événement prévu par le scénario validé de l'exercice (liste fermée), injecté à l'heure par
    la tâche de fond comme un vrai objet marqué exercice. Urgence : minutes après le démarrage ; relèvement : minutes
    après le passage du plan d'exercice en relèvement. Jamais un conseil."""

    __tablename__ = "exercice_injections"

    id: Mapped[int] = mapped_column(primary_key=True)
    exercice_id: Mapped[int] = mapped_column(ForeignKey("exercices_programmes.id", ondelete="CASCADE"), index=True)
    scenario_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ordre: Mapped[int] = mapped_column(Integer)
    phase: Mapped[str] = mapped_column(String(16))
    nature: Mapped[str] = mapped_column(String(24))
    minutes: Mapped[int] = mapped_column(Integer)
    commune_id: Mapped[int | None] = mapped_column(ForeignKey("territoires.id"), nullable=True)
    parametres: Mapped[dict] = mapped_column(JSON, default=dict)
    statut: Mapped[str] = mapped_column(String(10), default="prevue", index=True)
    raison: Mapped[str] = mapped_column(String(300), default="")
    injectee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    objet_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    objet_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
