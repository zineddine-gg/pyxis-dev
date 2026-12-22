"""Schémas du programme annuel des exercices (L6, décret 19-59, art. 47)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import object_session

from app.modules.exercices.models import (
    AVIS_PC, MOTIFS_ANNULATION, PRECISION_MAX, STATUTS_EXERCICE, ExerciceProgramme,
)

MotifAnnulation = Literal["crise_reelle", "meteo", "moyens", "report", "autre"]


class ExerciceIn(BaseModel):
    date_prevue: date
    type_code: str = Field(min_length=1, max_length=4)


class AnnulationIn(BaseModel):
    motif: MotifAnnulation
    precision: str = Field(default="", max_length=PRECISION_MAX)


class InterruptionIn(BaseModel):
    """Suite 13, tâche 102 : motif de l'interruption (MOTIFS_INTERRUPTION) ; « autre » exige une précision."""

    motif: Literal["evenement_reel", "securite", "meteo", "moyens", "autre"] = "evenement_reel"
    precision: str = Field(default="", max_length=PRECISION_MAX)


class AvisIn(BaseModel):
    """Correction L6 (art. 47) : avis du PCF de la Protection civile ; la précision est exigée pour des réserves."""

    avis: Literal["favorable", "reserves"]
    precision: str = Field(default="", max_length=PRECISION_MAX)


class LancementIn(BaseModel):
    gravite: Literal["normale", "critique"] | None = None


class ExerciceOut(BaseModel):
    id: int
    territoire_id: int
    territoire_nom: str
    territoire_niveau: str
    annee: int
    date_prevue: date
    type_code: str
    type_libelle: str
    statut: Literal["prevu", "lance", "annule"]
    statut_libelle: str
    cree_par: str
    cree_le: datetime
    plan_id: int | None
    plan_reference: str | None
    plan_actif: bool
    lance_le: datetime | None
    annule_le: datetime | None
    annule_par: str | None
    motif_annulation: str | None
    motif_annulation_libelle: str | None
    precision_annulation: str
    rappel_le: datetime | None
    # Correction L6 (art. 47) : avis de la Protection civile (PCF du module 1), puis arrêt par l'autorité.
    avis_pc: Literal["favorable", "reserves"] | None = None
    avis_libelle: str | None = None
    avis_precision: str = ""
    avis_par: str | None = None
    avis_le: datetime | None = None
    arrete_le: datetime | None = None
    arrete_par: str | None = None
    # Art. 48 : rapport détaillé établi à la levée du plan déclenché en exercice (rapport de levée existant).
    rapport_id: int | None = None
    rapport_reference: str | None = None
    # Lot 1 (18/12) : pilote (lance, envoie les signalements, termine) et fin de l'exercice.
    lance_par: str | None = None
    termine_le: datetime | None = None
    termine_par: str | None = None
    en_cours: bool = False
    # Vrai pour le compte qui lit, s'il est le pilote de cet exercice (boutons de l'écran).
    pilote: bool = False
    # Relecture des lots 0-1 : fin (« terminee » par le pilote, « interrompue » par l'autorité) ; plan d'exercice levé
    # (le jeu est fini, le pilote termine) ; l'autorité qui lit peut interrompre l'exercice (le réel passe d'abord).
    fin: Literal["terminee", "interrompue"] | None = None
    jeu_fini: bool = False
    peut_interrompre: bool = False
    # Suite 13, tâche 102 : motif de l'interruption (codes de MOTIFS_INTERRUPTION) et précision.
    motif_fin: str | None = None
    precision_fin: str = ""

    @classmethod
    def of(cls, e: ExerciceProgramme, lecteur=None) -> "ExerciceOut":
        return cls(
            id=e.id,
            territoire_id=e.territoire_id,
            territoire_nom=e.territoire.nom,
            territoire_niveau=e.territoire.type,
            annee=e.annee,
            date_prevue=e.date_prevue,
            type_code=e.type_code,
            type_libelle=e.type_ref.libelle,
            statut=e.statut,
            statut_libelle=STATUTS_EXERCICE.get(e.statut, e.statut),
            cree_par=e.cree_par.nom_complet,
            cree_le=e.cree_le,
            plan_id=e.plan_id,
            plan_reference=e.plan.reference if e.plan else None,
            # Relecture des lots 0-1 : un plan d'exercice actif parmi tous ceux de l'exercice (wilaya comprise).
            plan_actif=_plan_actif(e),
            lance_le=e.lance_le,
            annule_le=e.annule_le,
            annule_par=e.annule_par.nom_complet if e.annule_par else None,
            motif_annulation=e.motif_annulation,
            motif_annulation_libelle=MOTIFS_ANNULATION.get(e.motif_annulation or "") if e.motif_annulation else None,
            precision_annulation=e.precision_annulation or "",
            rappel_le=e.rappel_le,
            avis_pc=e.avis_pc,
            avis_libelle=AVIS_PC.get(e.avis_pc) if e.avis_pc else None,
            avis_precision=e.avis_precision or "",
            avis_par=e.avis_par.nom_complet if e.avis_par else None,
            avis_le=e.avis_le,
            arrete_le=e.arrete_le,
            arrete_par=e.arrete_par.nom_complet if e.arrete_par else None,
            lance_par=e.lance_par.nom_complet if e.lance_par else None,
            termine_le=e.termine_le,
            termine_par=e.termine_par.nom_complet if e.termine_par else None,
            en_cours=e.en_cours,
            pilote=_pilote(e, lecteur),
            fin=e.fin if e.fin in ("terminee", "interrompue") else None,
            jeu_fini=_jeu_fini(e),
            peut_interrompre=_peut_interrompre(e, lecteur),
            motif_fin=e.motif_fin, precision_fin=e.precision_fin or "",
            **_rapport(e),
        )


def _plan_actif(e: ExerciceProgramme) -> bool:
    session = object_session(e)
    if session is None:
        return bool(e.plan and e.plan.actif)
    from app.modules.exercices.service import plans_actifs_de_l_exercice

    return bool(plans_actifs_de_l_exercice(session, e)) or bool(e.plan and e.plan.actif)


def _jeu_fini(e: ExerciceProgramme) -> bool:
    session = object_session(e)
    if session is None or not e.en_cours:
        return False
    from app.modules.exercices.service import jeu_fini

    return jeu_fini(session, e)


def _peut_interrompre(e: ExerciceProgramme, lecteur) -> bool:
    session = object_session(e)
    if lecteur is None or session is None:
        return False
    from app.modules.exercices.service import ExerciceService

    return ExerciceService(session).peut_interrompre(lecteur, e)


def _pilote(e: ExerciceProgramme, lecteur) -> bool:
    session = object_session(e)
    if lecteur is None or session is None:
        return False
    from app.modules.exercices.service import ExerciceService

    return ExerciceService(session).est_pilote(lecteur, e)


class EtapeExerciceOut(BaseModel):
    """Lot 1 : une ligne du journal horodaté de l'exercice (sans les détails : ils restent au journal)."""

    date: datetime
    action: str
    objet_type: str
    objet_id: int | None
    acteur: str | None

    @classmethod
    def of(cls, j) -> "EtapeExerciceOut":
        return cls(date=j.date, action=j.action, objet_type=j.objet_type, objet_id=j.objet_id,
                   acteur=j.acteur.nom_complet if j.acteur else None)


class SignalementExerciceOut(BaseModel):
    """Lot 1 : un signalement envoyé par le pilote d'un exercice (suivi de son état)."""

    id: int
    reference: str
    exercice_id: int | None
    categorie: str
    type_code: str | None
    commune: str
    statut: str
    gravite: int | None
    cree_le: datetime
    decide_le: datetime | None

    @classmethod
    def of(cls, s) -> "SignalementExerciceOut":
        return cls(
            id=s.id, reference=s.reference, exercice_id=s.exercice_id, categorie=s.categorie, type_code=s.type_code,
            commune=s.commune, statut=s.statut, gravite=s.gravite, cree_le=s.cree_le, decide_le=s.decide_le,
        )


def _rapport(e: ExerciceProgramme) -> dict:
    """Rapport de levée du plan lancé depuis le programme (un par plan, créé à la levée : art. 48)."""
    session = object_session(e)
    if e.plan_id is None or session is None:
        return {}
    from app.modules.rapports.models import RapportLevee

    rapport = session.scalar(select(RapportLevee).where(RapportLevee.plan_id == e.plan_id))
    return {"rapport_id": rapport.id, "rapport_reference": rapport.reference} if rapport else {}


# ---------------------------------------------------------------------- suite 9, tâche 64 : actions attendues


class SourceAttenduOut(BaseModel):
    fichier: str
    citation: str


class AttenduOut(BaseModel):
    """Une action attendue (exercices/attendus.py). `delai_minutes` : valeur actuelle du réglage de l'administrateur."""

    code: str
    phase: str
    module: int | None
    acteur: str
    ordre: int
    fr: str
    ar: str
    sources: list[SourceAttenduOut]
    choix_application: bool
    choix: str | None
    delai: str | None
    delai_minutes: int | None
    depuis: str | None
    controle: str
    types: list[str] | None

    @classmethod
    def of(cls, a, minutes: dict[str, int]) -> "AttenduOut":
        return cls(
            code=a.code, phase=a.phase, module=a.module, acteur=a.acteur, ordre=a.ordre, fr=a.fr, ar=a.ar,
            sources=[SourceAttenduOut(fichier=s.fichier, citation=s.citation) for s in a.sources],
            choix_application=a.choix_application, choix=a.choix, delai=a.delai,
            delai_minutes=minutes.get(a.delai) if a.delai else None, depuis=a.depuis, controle=a.controle,
            types=sorted(a.types, key=lambda c: int(c[1:])) if a.types else None,
        )


class DerouleOut(BaseModel):
    type_code: str
    complet: bool
    modules_urgence: list[int]
    modules_releve: list[int]
    etapes: list[AttenduOut]


# ---------------------------------------------------------------------- suite 9, tâche 65 : bilan et note


class EtapeBilanOut(BaseModel):
    date: datetime
    action: str
    titre_fr: str
    titre_ar: str
    acteur: str | None = None


class ConstatOut(BaseModel):
    code: str
    module: int | None
    phase: str
    fr: str
    ar: str
    fait: bool | None
    le: datetime | None


class ConstatIn(BaseModel):
    code: str = Field(min_length=1, max_length=20)
    fait: bool


class RelectureIaOut(BaseModel):
    calcul_id: int
    langue: str
    fin_le: datetime | None
    constats: list[dict]


class BilanOut(BaseModel):
    """Suite 9, tâche 65 : bilan d'un exercice terminé. `portee` « tout » (autorité, SG, pilote) ou « module » (PCF ou
    PCO : seulement la note de son module). Les détails gardent chaque critère et chaque point perdu (fr et ar)."""

    exercice_id: int
    portee: Literal["tout", "module"]
    module: int | None
    version: str
    calculee_le: datetime | None
    global_: dict | None = Field(default=None, alias="global", serialization_alias="global")
    chaine: dict | None
    autorite: dict | None
    modules: list[dict]
    chronologie: list[EtapeBilanOut]
    commentaire_fr: str
    commentaire_ar: str
    relecture_ia: RelectureIaOut | None
    constats: list[ConstatOut]
    pilote: bool

    model_config = {"populate_by_name": True}


class NoteModuleOut(BaseModel):
    exercice_id: int
    type_code: str
    type_libelle: str
    territoire: str
    date_prevue: date
    termine_le: datetime | None
    module: int
    note: float
    detail: dict


# ---------------------------------------------------------------------- suite 9, tâche 68 : scénario de l'exercice


class ScenarioGenererIn(BaseModel):
    langue: Literal["fr", "ar"] = "fr"


class ScenarioValiderIn(BaseModel):
    approuver: bool
    # Commune du signalement de départ (exercice de wilaya ; pour une commune, c'est la commune de l'exercice).
    commune_id: int | None = None


class InjectionOut(BaseModel):
    id: int | None = None
    ordre: int
    phase: str
    nature: str
    nature_fr: str
    nature_ar: str
    minutes: int
    parametres: dict
    statut: str
    raison: str = ""
    heure_prevue: datetime | None = None
    injectee_le: datetime | None = None


class ScenarioOut(BaseModel):
    """Suite 9, tâche 68 : scénario de l'exercice, lu par le pilote seulement (les joueurs ne le voient jamais)."""

    exercice_id: int
    scenario_id: int
    statut: Literal["brouillon", "valide", "rejete"]
    source: Literal["ia", "regles"]
    type_code: str
    modules_cibles: dict
    modules_retires: list[int]
    etapes_ecartees: int
    signalement_depart: dict
    resume_ia: dict = Field(default_factory=dict)
    evenements: list[InjectionOut]
    demarre_le: datetime | None
    cree_le: datetime
    valide_le: datetime | None
