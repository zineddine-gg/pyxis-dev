"""Suite 6, tâche 41 : anomalies détectées sur un plan, par une règle (constaté) ou par l'IA (supposé, à vérifier).

Une anomalie par (plan, clé) : la clé dit quelle règle et sur quel objet (« evacuation_sans_abri:12 »). Elle n'est
jamais recréée en double : la détection suivante met à jour la même ligne. Traitée (vue, corrigée, fausse alerte,
reportée) par l'autorité ou le module concerné ; elle ne revient pas toutes les minutes (voir anomalies.py).
"""

from datetime import UTC, datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

ORIGINE_REGLE, ORIGINE_IA = "regle", "ia"
OUVERTE, VUE, CORRIGEE, FAUSSE_ALERTE, REPORTEE = "ouverte", "vue", "corrigee", "fausse_alerte", "reportee"
ETATS = (OUVERTE, VUE, CORRIGEE, FAUSSE_ALERTE, REPORTEE)

# Motifs prédéfinis d'une fausse alerte (choix de l'application) ; « autre » exige une précision dictée.
MOTIFS_FAUSSE_ALERTE: dict[str, tuple[str, str]] = {
    "donnee_ailleurs": ("La donnée existe mais n'est pas saisie dans l'application", "المعطى موجود لكنه غير مسجل في التطبيق"),
    "situation_connue": ("Situation connue et prise en charge", "وضعية معروفة ومتكفل بها"),
    "regle_inadaptee": ("Règle inadaptée à cette situation", "القاعدة غير ملائمة لهذه الوضعية"),
    "erreur_saisie": ("Erreur de saisie corrigée ailleurs", "خطأ في الإدخال صُحح في مكان آخر"),
    "autre": ("Autre", "أخرى"),
}
# Report : durées proposées à l'écran, en minutes.
REPORTS_MINUTES = (30, 60, 180)


def _now() -> datetime:
    return datetime.now(UTC)


class AnomalieDetectee(Base):
    __tablename__ = "conseil_anomalies"
    __table_args__ = (UniqueConstraint("plan_id", "cle", name="uq_conseil_anomalie_plan_cle"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    cle: Mapped[str] = mapped_column(String(80))
    regle: Mapped[str] = mapped_column(String(40))
    origine: Mapped[str] = mapped_column(String(8), default=ORIGINE_REGLE)
    exercice: Mapped[bool] = mapped_column(Boolean, default=False)
    gravite: Mapped[str] = mapped_column(String(8), default="moyenne")
    # Numéro du module concerné (vide : tout le plan) ; il décide qui la voit parmi les modules.
    module: Mapped[int | None] = mapped_column(Integer, nullable=True)
    objet_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    objet_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Valeurs qui ont fait déclencher la règle (nombres, codes), pour le texte FR/AR et pour l'IA ; jamais de nom.
    valeurs: Mapped[dict] = mapped_column(JSON, default=dict)
    # Anomalie d'évacuation déjà signalée par la Protection civile sur le même objet (pas de doublon).
    anomalie_evacuation_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    etat: Mapped[str] = mapped_column(String(14), default=OUVERTE, index=True)
    detectee_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    constatee_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # La règle ne la voit plus : gardée pour l'historique, plus présentée comme à traiter.
    disparue_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    traitee_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    traitee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    motif_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    precision: Mapped[str] = mapped_column(Text, default="")
    reportee_jusqu_au: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Lecture de l'IA (deuxième temps) : rang d'urgence, cause commune, explication, quoi vérifier, faits cités.
    ia_rang: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ia_groupe: Mapped[str | None] = mapped_column(String(40), nullable=True)
    ia_explication: Mapped[str] = mapped_column(Text, default="")
    ia_a_verifier: Mapped[str] = mapped_column(Text, default="")
    ia_faits: Mapped[list] = mapped_column(JSON, default=list)
    ia_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Tâche 47 : portée du compte qui a demandé la lecture (« autorite » ou « module N »). La lecture de l'IA n'est
    # montrée qu'aux comptes de la même portée (elle a été faite sur leur dossier, numéros de faits compris).
    ia_portee: Mapped[str | None] = mapped_column(String(20), nullable=True)


# ------------------------------------------------------------------------------------------ tâche 42 : calculs
EN_ATTENTE, EN_COURS, FINI, ERREUR, ARRETE = "en_attente", "en_cours", "fini", "erreur", "arrete"


class ConseilCalcul(Base):
    """Un calcul de conseils (un cas, pour un plan ou un plan ORSEC du semestre), avec son résultat contrôlé.

    Le résultat garde les conseils retenus, les faits qu'ils citent (texte à l'heure du calcul), ce qui manque et le
    nombre de conseils retirés par motif. `situation_le` est l'heure du dossier (« situation de 18 h 20 ») ; `empreinte`
    permet de voir si la situation a changé depuis. La file de la tâche 43 utilise etat, priorite, etape et processus.
    """

    __tablename__ = "conseil_calculs"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int | None] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), nullable=True, index=True)
    plan_orsec_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    cas: Mapped[str] = mapped_column(String(20))
    langue: Mapped[str] = mapped_column(String(2), default="fr")
    hypothese_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    precision: Mapped[str] = mapped_column(Text, default="")
    exercice: Mapped[bool] = mapped_column(Boolean, default=False)
    demande_par_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id"), index=True)
    priorite: Mapped[int] = mapped_column(Integer, default=3)
    etat: Mapped[str] = mapped_column(String(12), default=EN_ATTENTE, index=True)
    etape: Mapped[str] = mapped_column(String(20), default="")
    processus: Mapped[str | None] = mapped_column(String(80), nullable=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    debut_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fin_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    situation_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    empreinte: Mapped[str] = mapped_column(String(64), default="")
    resultat: Mapped[dict] = mapped_column(JSON, default=dict)
    retires: Mapped[dict] = mapped_column(JSON, default=dict)
    erreur: Mapped[str] = mapped_column(String(30), default="")
    modele: Mapped[str] = mapped_column(String(60), default="")
    duree_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Tâche 43 : nombre de prises par la file (reprise après un arrêt du processus) et dernier signe de vie du calcul.
    tentatives: Mapped[int] = mapped_column(Integer, default=0)
    vu_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


# Suite 6, tâche 44 : avis sur un conseil (Utile / Pas utile). Un avis par conseil d'un calcul, modifiable. Les
# statistiques et le journal ne gardent ni le compte ni le plan : seulement le cas, l'action, l'avis et le motif.
MOTIFS_PAS_UTILE: dict[str, tuple[str, str]] = {
    "deja_fait": ("Déjà fait", "تم بالفعل"),
    "faux": ("Ne correspond pas à la situation", "لا يطابق الوضعية"),
    "pas_mon_role": ("Ce n'est pas à moi de le faire", "ليس من مهامي"),
    "trop_tard": ("Trop tard", "متأخر جداً"),
    "pas_clair": ("Pas clair", "غير واضح"),
    "autre": ("Autre raison (précisez en dictant)", "سبب آخر (وضّحوه بالإملاء)"),
}


class ConseilAvis(Base):
    __tablename__ = "conseil_avis"
    __table_args__ = (UniqueConstraint("calcul_id", "numero", name="uq_conseil_avis_calcul_numero"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    calcul_id: Mapped[int] = mapped_column(ForeignKey("conseil_calculs.id", ondelete="CASCADE"), index=True)
    numero: Mapped[str] = mapped_column(String(10))
    cas: Mapped[str] = mapped_column(String(20))
    action: Mapped[str] = mapped_column(String(40))
    utile: Mapped[bool] = mapped_column(Boolean)
    motif_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    precision: Mapped[str] = mapped_column(Text, default="")
    exercice: Mapped[bool] = mapped_column(Boolean, default=False)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
