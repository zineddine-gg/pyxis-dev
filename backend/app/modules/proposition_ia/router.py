"""Routes de la proposition de moyens (suite 7, tâche 50). Les droits sont contrôlés dans service.py : seul le PCO du
module, sur un signalement qu'il voit (403, 404, 409)."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.access.dependencies import require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.modules.auth.models import User
from app.modules.proposition_ia import referentiel as ref
from app.modules.proposition_ia.models import PropositionMoyens
from app.modules.proposition_ia.service import PropositionService

router = APIRouter(tags=["Proposition de moyens"])
_pco = require_permission(Perm.INTERVENTION_GERER)


class Libelle(BaseModel):
    code: str
    fr: str
    ar: str


class AgentPropose(BaseModel):
    agent_id: int
    nom: str
    distance_km: float | None


class TacheProposee(BaseModel):
    code: str
    priorite: int


class MoyenPropose(BaseModel):
    type: str
    quantite: int


class MissionRenfort(BaseModel):
    code: str
    texte: str


class RenfortPropose(BaseModel):
    module_id: int
    module_numero: int
    module_nom: str
    module_nom_ar: str
    agents: int
    moyens: list[MoyenPropose]
    missions: list[MissionRenfort]


class Retrait(BaseModel):
    partie: str
    motif: str


class PropositionOut(BaseModel):
    id: int
    signalement_id: int
    statut: str
    mode: str
    repli: str | None
    exercice: bool
    agents: list[AgentPropose]
    taches: list[TacheProposee]
    renforts: list[RenfortPropose]
    retirees: list[Retrait]
    manques: list[str]
    # Pour changer un nom : agents libres (liste prédéfinie), les plus proches d'abord.
    agents_libres: list[AgentPropose]
    cree_le: datetime
    valide_le: datetime | None
    resultat: dict | None
    avis: str | None
    avis_motif: str | None

    @classmethod
    def of(cls, p: PropositionMoyens, libres: list[dict]) -> "PropositionOut":
        lignes = p.lignes or {}
        return cls(
            id=p.id, signalement_id=p.signalement_id, statut=p.statut, mode=p.mode, repli=p.repli, exercice=p.exercice,
            agents=[AgentPropose(**a) for a in lignes.get("agents", [])],
            taches=[TacheProposee(**t) for t in lignes.get("taches", [])],
            renforts=[RenfortPropose(**r) for r in lignes.get("renforts", [])],
            retirees=[Retrait(**r) for r in p.retirees or []], manques=list(p.manques or []),
            agents_libres=[AgentPropose(**a) for a in libres], cree_le=p.cree_le, valide_le=p.valide_le,
            resultat=p.resultat, avis=p.avis, avis_motif=p.avis_motif,
        )


class TacheIn(BaseModel):
    code: str = Field(max_length=12)
    priorite: int


class MoyenIn(BaseModel):
    type: Literal[tuple(ref.TYPES_MOYEN)]  # type: ignore[valid-type]
    quantite: int = Field(ge=1, le=ref.QUANTITE_MOYEN_MAX)


class RenfortIn(BaseModel):
    module_id: int
    agents: int = Field(ge=1, le=ref.AGENTS_PAR_LIGNE_MAX)
    moyens: list[MoyenIn] = Field(default_factory=list, max_length=len(ref.TYPES_MOYEN))


class ValidationIn(BaseModel):
    """Lignes cochées par le PCO (nombres et noms changés dans les listes prédéfinies)."""

    agents: list[int] = Field(default_factory=list, max_length=ref.AGENTS_PAR_LIGNE_MAX)
    taches: list[TacheIn] = Field(default_factory=list, max_length=20)
    renforts: list[RenfortIn] = Field(default_factory=list, max_length=ref.RENFORTS_MAX)


class AvisIn(BaseModel):
    avis: str = Field(max_length=12)
    motif: str = Field(max_length=32)
    precision: str = Field(default="", max_length=ref.PRECISION_MAX)


class ReferentielOut(BaseModel):
    # Tâches du module du compte (missions types du canevas ORSEC).
    taches: list[Libelle]
    priorites: list[Libelle]
    types_moyen: list[Libelle]
    motifs_retrait: list[Libelle]
    manques: list[Libelle]
    motifs_avis: dict[str, list[Libelle]]


def _sortie(service: PropositionService, p: PropositionMoyens, user: User) -> PropositionOut:
    signalement = service.interventions.signalements.get_for(p.signalement_id, user)
    libres = service.agents_libres(user, signalement, p.exercice) if p.statut != "validee" else []
    return PropositionOut.of(p, libres)


@router.post("/api/signalements/{signalement_id}/proposition-moyens", response_model=PropositionOut)
def proposer(signalement_id: int, db: Session = Depends(get_db), user: User = Depends(_pco)) -> PropositionOut:
    """Proposition de l'IA (ou des règles simples, « sans IA ») : rien n'est envoyé."""
    service = PropositionService(db)
    return _sortie(service, service.proposer(signalement_id, user), user)


@router.get("/api/signalements/{signalement_id}/proposition-moyens", response_model=PropositionOut | None)
def derniere(signalement_id: int, db: Session = Depends(get_db), user: User = Depends(_pco)) -> PropositionOut | None:
    service = PropositionService(db)
    p = service.derniere(signalement_id, user)
    return _sortie(service, p, user) if p else None


@router.post("/api/propositions-moyens/{proposition_id}/valider", response_model=PropositionOut)
def valider(proposition_id: int, data: ValidationIn, db: Session = Depends(get_db), user: User = Depends(_pco)) -> PropositionOut:
    """Le clic du PCO : mêmes services que l'envoi d'agents et la demande de renfort à la main."""
    service = PropositionService(db)
    return _sortie(service, service.valider(proposition_id, user, data), user)


@router.put("/api/propositions-moyens/{proposition_id}/avis", response_model=PropositionOut)
def avis(proposition_id: int, data: AvisIn, db: Session = Depends(get_db), user: User = Depends(_pco)) -> PropositionOut:
    service = PropositionService(db)
    return _sortie(service, service.donner_avis(proposition_id, user, data.avis, data.motif, data.precision), user)


@router.get("/api/propositions-moyens/referentiel", response_model=ReferentielOut)
def referentiel(user: User = Depends(_pco)) -> ReferentielOut:
    def libelles(d: dict) -> list[Libelle]:
        return [Libelle(code=str(c), fr=fr, ar=ar) for c, (fr, ar) in d.items()]

    taches = ref.taches_du_module(user.module.numero) if user.module else []
    return ReferentielOut(
        taches=[Libelle(code=t["code"], fr=t["fr"], ar=t["ar"]) for t in taches],
        priorites=libelles(ref.PRIORITES), types_moyen=libelles(ref.TYPES_MOYEN),
        motifs_retrait=libelles(ref.MOTIFS_RETRAIT), manques=libelles(ref.MANQUES),
        motifs_avis={a: libelles(m) for a, m in ref.MOTIFS_AVIS.items()},
    )
