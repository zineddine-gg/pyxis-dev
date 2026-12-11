"""Routes des renforts (OC-11) : demande de la Protection civile, validation par son PCF (L1), réponse du module,
missions des agents."""

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from app.core.access.dependencies import require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.modules.auth.models import User
from app.modules.demandes_pcf.models import MOTIFS_REFUS_PCF
from app.modules.interventions.models import MOTIFS_REJET_RENFORT
from app.modules.interventions.schemas import (
    EnvoiAgent,
    InterventionOut,
    ModuleRef,
    MotifIn,
    RenfortOut,
    RenfortRecuOut,
    TacheOut,
)
from app.modules.renforts.service import RenfortService

router = APIRouter(tags=["Renforts"])
_gerer = require_permission(Perm.INTERVENTION_GERER)
# L1 : le PCF (lecture des interventions seulement) demande lui-même ou valide la demande de son PCO ; le service
# vérifie qui agit (PCO de l'intervention ou PCF de la Protection civile du territoire).
_lire = require_permission(Perm.INTERVENTION_LIRE)

# Rayon du cercle : de 50 m à 10 km.
RAYON_MIN, RAYON_MAX = 50, 10_000


class MissionIn(BaseModel):
    """`code` : suggestion choisie (le texte peut avoir été modifié) ; sans code, mission écrite à la main."""

    code: str | None = Field(default=None, max_length=20)
    texte: str = Field(min_length=3, max_length=300)


class RenfortModuleIn(BaseModel):
    module_id: int
    missions: list[MissionIn] = Field(min_length=1, max_length=12)
    message: str | None = Field(default=None, max_length=1000)


class RenfortsIn(BaseModel):
    renforts: list[RenfortModuleIn] = Field(min_length=1, max_length=12)
    urgence: Literal["immediat", "des_que_possible"] = "des_que_possible"
    perimetre_rayon_m: int | None = Field(default=None, ge=RAYON_MIN, le=RAYON_MAX)
    rdv_lat: float | None = Field(default=None, ge=-90, le=90)
    rdv_lng: float | None = Field(default=None, ge=-180, le=180)
    rdv_texte: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _point_complet(self):
        if (self.rdv_lat is None) != (self.rdv_lng is None):
            raise ValueError("Le point de rendez-vous est incomplet.")
        return self


class SuggestionMissionOut(BaseModel):
    code: str
    texte: str
    origine: str
    reference: str


class OptionModuleOut(BaseModel):
    module: ModuleRef
    joignable: bool
    derniere: RenfortOut | None
    suggestions: list[SuggestionMissionOut]


class OptionsRenfortOut(BaseModel):
    type_code: str | None
    type_libelle: str | None
    modules: list[OptionModuleOut]


class ReponseIn(BaseModel):
    agents: list[int] = Field(default_factory=list)


class MissionMajIn(EnvoiAgent):
    etat: Literal["en_cours", "faite"]


class MoyenChoisiIn(BaseModel):
    """L4 : moyen de l'inventaire et quantité."""

    moyen_id: int
    quantite: int = Field(ge=1, le=9999)


class EnvoiPcfIn(BaseModel):
    """L4 : le PCF envoie ses agents (choisis par leur nom) et, s'il le veut, des moyens de son inventaire."""

    agents: list[int] = Field(default_factory=list, max_length=100)
    moyens: list[MoyenChoisiIn] = Field(default_factory=list, max_length=50)


class RefusPcfIn(BaseModel):
    """L4 : refus motivé du PCF (motif prédéfini ; précision obligatoire pour « autre »)."""

    motif_code: Literal[tuple(MOTIFS_REFUS_PCF)]  # type: ignore[valid-type]
    precision: str = Field(default="", max_length=500)


class RejetRenfortIn(BaseModel):
    """L1 : le PCF refuse de transmettre la demande de son PCO (motif prédéfini ; précision obligatoire pour « autre »)."""

    motif_code: Literal[tuple(MOTIFS_REJET_RENFORT)]  # type: ignore[valid-type]
    precision: str = Field(default="", max_length=500)


@router.get("/api/interventions/{intervention_id}/renforts/options", response_model=OptionsRenfortOut)
def options(intervention_id: int, db: Session = Depends(get_db), user: User = Depends(_lire)) -> OptionsRenfortOut:
    """Modules que la Protection civile peut demander, avec les missions suggérées pour ce type de catastrophe."""
    intervention, modules = RenfortService(db).options(intervention_id, user)
    type_ = intervention.signalement.type_ref
    return OptionsRenfortOut(
        type_code=intervention.signalement.type_code,
        type_libelle=type_.libelle if type_ else None,
        modules=[
            OptionModuleOut(
                module=ModuleRef.of(o["module"]),
                joignable=o["joignable"],
                derniere=RenfortOut.of(o["derniere"]) if o["derniere"] else None,
                suggestions=[
                    SuggestionMissionOut(code=s.code, texte=s.texte, origine=s.origine, reference=s.reference)
                    for s in o["suggestions"]
                ],
            )
            for o in modules
        ],
    )


@router.post("/api/interventions/{intervention_id}/renforts", response_model=InterventionOut)
def request(intervention_id: int, data: RenfortsIn, db: Session = Depends(get_db), user: User = Depends(_lire)) -> InterventionOut:
    """Le PCO de la Protection civile demande : la demande attend la validation de son PCF (L1). Le PCF qui demande
    lui-même valide implicitement."""
    return InterventionOut.of(RenfortService(db).demander(intervention_id, user, data))


@router.get("/api/demandes-renfort/a-valider", response_model=list[RenfortRecuOut])
def to_validate(db: Session = Depends(get_db), user: User = Depends(_lire)) -> list[RenfortRecuOut]:
    """L1 : demandes de renfort qui attendent la validation de ce PCF (module demandeur, même territoire)."""
    return [RenfortRecuOut.of(a) for a in RenfortService(db).a_valider(user)]


@router.post("/api/demandes-renfort/{renfort_id}/valider", response_model=RenfortRecuOut)
def validate(renfort_id: int, db: Session = Depends(get_db), user: User = Depends(_lire)) -> RenfortRecuOut:
    """L1 : le PCF valide : la demande est transmise au module demandé (son PCO et son PCF sont prévenus)."""
    return RenfortRecuOut.of(RenfortService(db).valider(renfort_id, user))


@router.post("/api/demandes-renfort/{renfort_id}/rejeter", response_model=RenfortRecuOut)
def reject(renfort_id: int, data: RejetRenfortIn, db: Session = Depends(get_db), user: User = Depends(_lire)) -> RenfortRecuOut:
    """L1 : le PCF refuse de transmettre, avec un motif prédéfini : le PCO qui a demandé est prévenu."""
    return RenfortRecuOut.of(RenfortService(db).rejeter(renfort_id, user, data.motif_code, data.precision))


@router.get("/api/demandes-renfort/recus", response_model=list[RenfortRecuOut])
def received(db: Session = Depends(get_db), user: User = Depends(require_permission(Perm.INTERVENTION_LIRE))) -> list[RenfortRecuOut]:
    """Demandes de renfort adressées au module du PCO."""
    return [RenfortRecuOut.of(a) for a in RenfortService(db).recus(user)]


@router.post("/api/demandes-renfort/{renfort_id}/accepter", response_model=RenfortRecuOut)
def accept(renfort_id: int, data: ReponseIn, db: Session = Depends(get_db), user: User = Depends(_gerer)) -> RenfortRecuOut:
    return RenfortRecuOut.of(RenfortService(db).accepter(renfort_id, user, data.agents))


@router.post("/api/demandes-renfort/{renfort_id}/refuser", response_model=RenfortRecuOut)
def refuse(renfort_id: int, data: MotifIn, db: Session = Depends(get_db), user: User = Depends(_gerer)) -> RenfortRecuOut:
    return RenfortRecuOut.of(RenfortService(db).refuser(renfort_id, user, data.motif))


@router.get("/api/demandes-renfort/a-decider", response_model=list[RenfortRecuOut])
def to_decide(db: Session = Depends(get_db), user: User = Depends(_lire)) -> list[RenfortRecuOut]:
    """L4 : renforts transmis au module de ce PCF, qui attendent sa décision (vide pour les autres comptes)."""
    return [RenfortRecuOut.of(a) for a in RenfortService(db).a_decider(user)]


@router.post("/api/demandes-renfort/{renfort_id}/envoyer", response_model=RenfortRecuOut)
def send_by_pcf(renfort_id: int, data: EnvoiPcfIn, db: Session = Depends(get_db), user: User = Depends(_lire)) -> RenfortRecuOut:
    """L4 : le PCF du module demandé accepte et envoie ses agents et ses moyens ; son module est engagé, son PCO
    dirige les agents sur place (et rejoint la tente du PCO s'il y en a une)."""
    moyens = [m.model_dump() for m in data.moyens]
    return RenfortRecuOut.of(RenfortService(db).envoyer_par_pcf(renfort_id, user, data.agents, moyens))


@router.post("/api/demandes-renfort/{renfort_id}/refus-pcf", response_model=RenfortRecuOut)
def refuse_by_pcf(renfort_id: int, data: RefusPcfIn, db: Session = Depends(get_db), user: User = Depends(_lire)) -> RenfortRecuOut:
    """L4 : le PCF du module demandé refuse avec un motif prédéfini (le PCO et le PCF de la Protection civile le
    savent)."""
    return RenfortRecuOut.of(RenfortService(db).refuser_par_pcf(renfort_id, user, data.motif_code, data.precision))


@router.patch("/api/missions-renfort/{mission_id}", response_model=TacheOut)
def update_mission(
    mission_id: int, data: MissionMajIn, db: Session = Depends(get_db), user: User = Depends(require_permission(Perm.AGENT_TACHES))
) -> TacheOut:
    """L'agent envoyé en renfort fait avancer une mission (accepté hors ligne, une seule fois par action)."""
    return TacheOut.of(RenfortService(db).maj_mission(mission_id, user, data.etat, data.envoi()))
