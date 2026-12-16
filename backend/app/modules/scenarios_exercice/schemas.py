from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class GenererScenarioExerciceIn(BaseModel):
    type_risque: str = Field(min_length=2, max_length=120)
    territoire: str = Field(min_length=2, max_length=120)
    niveau: Literal["commune", "wilaya"] = "commune"
    duree_heures: int = Field(default=3, ge=1, le=24)
    modules_cibles: list[int] | None = None
    langue: Literal["fr", "ar"] = "fr"


class ValiderScenarioExerciceIn(BaseModel):
    approuver: bool
    commentaire: str | None = Field(default=None, max_length=1000)


class ScenarioExerciceOut(BaseModel):
    id: int
    titre: str
    type_risque: str
    territoire: str
    niveau: str
    duree_heures: int
    langue: str
    est_exercice: bool = True
    mention_exercice: str
    statut: Literal["brouillon", "valide", "rejete"]
    contenu: dict
    sources: list[str] = Field(default_factory=list)
    cree_par: str
    cree_le: datetime
    valide_par: str | None = None
    valide_le: datetime | None = None
    commentaire_validation: str | None = None

    @classmethod
    def of(cls, row) -> "ScenarioExerciceOut":
        mention = (row.contenu or {}).get(
            "mention_exercice",
            "EXERCICE — SIMULATION UNIQUEMENT (AUCUNE ALERTE RÉELLE)",
        )
        return cls(
            id=row.id,
            titre=row.titre,
            type_risque=row.type_risque,
            territoire=row.territoire,
            niveau=row.niveau,
            duree_heures=row.duree_heures,
            langue=row.langue,
            est_exercice=True,
            mention_exercice=mention,
            statut=row.statut,
            contenu=row.contenu or {},
            sources=list(row.sources or []),
            cree_par=row.cree_par.nom_complet if row.cree_par else "",
            cree_le=row.cree_le,
            valide_par=row.valide_par.nom_complet if row.valide_par else None,
            valide_le=row.valide_le,
            commentaire_validation=row.commentaire_validation,
        )


# ------------------------------------------------------------------ IA4 : Simulation d'entraînement


class LancerSimulationIn(BaseModel):
    plan_id: int | None = None
    vitesse: Literal["demo", "accelere", "temps_reel"] = "accelere"


class ReponseSimulationIn(BaseModel):
    module_code: str = Field(default="", max_length=60)
    action_realisee: str = Field(min_length=3, max_length=2000)


class ReponseSimulationOut(BaseModel):
    id: int
    auteur: str
    module_code: str
    action_realisee: str
    repondu_le: datetime
    delai_reponse_minutes: float

    @classmethod
    def of(cls, r) -> "ReponseSimulationOut":
        return cls(
            id=r.id,
            auteur=r.auteur.nom_complet if r.auteur else "",
            module_code=r.module_code or "",
            action_realisee=r.action_realisee,
            repondu_le=r.repondu_le,
            delai_reponse_minutes=float(r.delai_reponse_minutes or 0.0),
        )


class EvenementSimulationOut(BaseModel):
    id: int
    ordre: int
    horaire: str
    delai_minutes: int
    phase: str
    evenement: str
    modules_attendus: list[str]
    actions_a_jouer: list[str]
    resultat_attendu: str
    heure_prevue: datetime
    statut: Literal["programme", "envoye"]
    envoye_le: datetime | None = None
    reponses: list[ReponseSimulationOut] = Field(default_factory=list)

    @classmethod
    def of(cls, ev) -> "EvenementSimulationOut":
        return cls(
            id=ev.id,
            ordre=ev.ordre,
            horaire=ev.horaire,
            delai_minutes=ev.delai_minutes,
            phase=ev.phase,
            evenement=ev.evenement,
            modules_attendus=list(ev.modules_attendus or []),
            actions_a_jouer=list(ev.actions_a_jouer or []),
            resultat_attendu=ev.resultat_attendu or "",
            heure_prevue=ev.heure_prevue,
            statut=ev.statut,
            envoye_le=ev.envoye_le,
            reponses=[ReponseSimulationOut.of(r) for r in (ev.reponses or [])],
        )


class SimulationExerciceOut(BaseModel):
    id: int
    reference: str
    scenario_id: int
    scenario_titre: str
    type_risque: str
    territoire: str
    sources: list[str]
    plan_id: int | None = None
    plan_reference: str | None = None
    est_exercice: bool = True
    mention_exercice: str
    statut: Literal["en_cours", "terminee"]
    vitesse: str
    notifications_reelles_envoyees: int = 0
    lancee_par: str
    lancee_le: datetime
    cloturee_par: str | None = None
    cloturee_le: datetime | None = None
    evenements: list[EvenementSimulationOut] = Field(default_factory=list)
    bilan_ia: dict | None = None

    @classmethod
    def of(cls, sim) -> "SimulationExerciceOut":
        from app.modules.scenarios_exercice.simulation import MENTION_EXERCICE

        return cls(
            id=sim.id,
            reference=sim.reference,
            scenario_id=sim.scenario_id,
            scenario_titre=sim.scenario.titre if sim.scenario else "",
            type_risque=sim.scenario.type_risque if sim.scenario else "",
            territoire=sim.scenario.territoire if sim.scenario else "",
            sources=list(sim.scenario.sources or []) if sim.scenario else [],
            plan_id=sim.plan_id,
            plan_reference=sim.plan.reference if sim.plan else None,
            est_exercice=True,
            mention_exercice=MENTION_EXERCICE,
            statut=sim.statut,
            vitesse=sim.vitesse,
            notifications_reelles_envoyees=0,
            lancee_par=sim.lancee_par.nom_complet if sim.lancee_par else "",
            lancee_le=sim.lancee_le,
            cloturee_par=sim.cloturee_par.nom_complet if sim.cloturee_par else None,
            cloturee_le=sim.cloturee_le,
            evenements=[EvenementSimulationOut.of(e) for e in (sim.evenements or [])],
            bilan_ia=sim.bilan_ia,
        )
