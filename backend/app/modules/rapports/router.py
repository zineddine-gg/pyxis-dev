"""Consultation des rapports de levée par leur destinataire et par l'autorité qui a levé le plan."""

from datetime import date, datetime

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, object_session

from app.core.access.dependencies import require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.core.piece_jointe import piece_jointe
from app.modules.auth.models import User
from app.modules.designations.historique import libelle_de
from app.modules.organismes.autorites import titre_autorite
from app.modules.plans.destinataires import conduit_crise
from app.modules.rapports.pdf import rapport_pdf, transmission_pdf
from app.modules.rapports.service import ORDRE_PHASES, PHASES_LIBELLE, RapportService

router = APIRouter(prefix="/api/rapports", tags=["Rapports de levée"])
comptes_rendus_router = APIRouter(prefix="/api/comptes-rendus", tags=["Rapports de levée"])
_lecture = require_permission(Perm.RAPPORT_LIRE)
_pcf = require_permission(Perm.COMPTE_RENDU_REDIGER)


def _par_phase(comptes_rendus: list) -> list:
    """Phase d'urgence d'abord, puis relèvement ; dans chaque phase, par numéro de module."""
    return sorted(comptes_rendus, key=lambda c: (ORDRE_PHASES.get(c.phase, 9), c.module.numero))


class CompteRenduOut(BaseModel):
    id: int
    # Rapport de levée : seulement après la levée (le compte rendu de la phase d'urgence le précède).
    rapport_id: int | None
    rapport: str | None
    plan_id: int
    plan: str
    plan_reference: str
    plan_actif: bool
    # Relecture des lots 0-1 : compte rendu d'un plan d'exercice (brouillon par l'IA coupé tant que le plan est actif).
    plan_exercice: bool = False
    # urgence (phase d'urgence) | rehabilitation
    phase: str
    phase_libelle: str
    module_numero: int
    module_nom: str
    redacteur: str | None
    # Titre du PCF qui rédige (« Directeur de la Santé et de la Population »), au niveau du plan.
    autorite: str = ""
    # OC-10 : rôle du rédacteur au semestre du plan déclenché (historique), vide à défaut.
    redacteur_libelle_epoque: str = ""
    etat: str
    actions: str
    ressources_humaines: str
    moyens_materiels: str
    bilan: str
    difficultes: str
    remis_le: datetime | None

    @classmethod
    def of(cls, c, rapport=None) -> "CompteRenduOut":
        session = object_session(c)
        epoque = libelle_de(session, c.redacteur_id, c.plan.periode_id) if session is not None else ""
        return cls(
            redacteur_libelle_epoque=epoque,
            id=c.id, rapport_id=rapport.id if rapport else None, rapport=rapport.reference if rapport else None,
            plan_id=c.plan_id, plan=c.plan.libelle, plan_reference=c.plan.reference, plan_actif=c.plan.actif, plan_exercice=bool(c.plan.exercice),
            phase=c.phase, phase_libelle=PHASES_LIBELLE.get(c.phase, c.phase), module_numero=c.module.numero, module_nom=c.module.nom, redacteur=c.redacteur.nom_complet if c.redacteur else None,
            autorite=titre_autorite(c.module.numero, c.plan.niveau), etat=c.etat, actions=c.actions, ressources_humaines=c.ressources_humaines, moyens_materiels=c.moyens_materiels,
            bilan=c.bilan, difficultes=c.difficultes, remis_le=c.remis_le,
        )


class CompteRenduIn(BaseModel):
    actions: str | None = Field(default=None, max_length=4000)
    ressources_humaines: str | None = Field(default=None, max_length=4000)
    moyens_materiels: str | None = Field(default=None, max_length=4000)
    bilan: str | None = Field(default=None, max_length=4000)
    difficultes: str | None = Field(default=None, max_length=4000)


class DemandeIaLangueIn(BaseModel):
    langue: str = Field(default="fr", pattern="^(fr|ar)$")


class BrouillonIaOut(BaseModel):
    actions: str = ""
    ressources_humaines: str = ""
    moyens_materiels: str = ""
    bilan: str = ""
    difficultes: str = ""


class SyntheseIaOut(BaseModel):
    synthese: str = ""
    points_cles: list[str] = Field(default_factory=list)
    recommandations: list[str] = Field(default_factory=list)


class RapportResume(BaseModel):
    id: int
    reference: str
    plan_id: int
    plan: str
    niveau: str
    exercice: bool
    destinataire: str
    # Pour l'écran en arabe : rôle et territoire à part (le libellé ci-dessus est en français).
    destinataire_role: str
    destinataire_territoire: str | None = None
    auteur: str
    cree_le: datetime
    # Suite 13, tâche 103 : aucun compte du destinataire dans l'application ; l'autorité du plan le transmet elle-même.
    sans_destinataire: bool = False
    transmis_le: date | None = None
    transmis_par: str | None = None
    # Le compte connecté peut noter (ou corriger) la date de transmission.
    peut_noter_transmission: bool = False

    @classmethod
    def of(cls, r, user: User) -> "RapportResume":
        return cls(
            id=r.id, reference=r.reference, plan_id=r.plan_id, plan=r.plan.libelle, niveau=r.plan.niveau,
            exercice=r.plan.exercice, destinataire=r.destinataire_libelle,
            destinataire_role=r.destinataire_role,
            destinataire_territoire=r.destinataire_territoire.nom if r.destinataire_territoire else None, auteur=r.auteur.nom_complet, cree_le=r.cree_le,
            sans_destinataire=r.sans_destinataire, transmis_le=r.transmis_le,
            transmis_par=r.transmis_par.nom_complet if r.transmis_par else None,
            peut_noter_transmission=r.sans_destinataire and conduit_crise(user, r.plan.territoire, object_session(r)),
        )


class RapportOut(RapportResume):
    contenu: dict
    comptes_rendus: list[CompteRenduOut]

    @classmethod
    def of(cls, r, user: User) -> "RapportOut":
        return cls(**RapportResume.of(r, user).model_dump(), contenu=r.contenu,
                   comptes_rendus=[CompteRenduOut.of(c, r) for c in _par_phase(r.comptes_rendus)])


@router.get("", response_model=list[RapportResume])
def list_rapports(db: Session = Depends(get_db), user: User = Depends(_lecture)) -> list[RapportResume]:
    return [RapportResume.of(r, user) for r in RapportService(db).list(user)]


@router.get("/{rapport_id}", response_model=RapportOut)
def get_rapport(rapport_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> RapportOut:
    return RapportOut.of(RapportService(db).get_for(rapport_id, user), user)


class TransmissionIn(BaseModel):
    transmis_le: date


@router.put("/{rapport_id}/transmission", response_model=RapportOut)
def noter_transmission(rapport_id: int, data: TransmissionIn, db: Session = Depends(get_db),
                       user: User = Depends(_lecture)) -> RapportOut:
    """Suite 13, tâche 103 : date à laquelle l'autorité a transmis le rapport par ses canaux."""
    return RapportOut.of(RapportService(db).noter_transmission(rapport_id, user, data.transmis_le), user)


@router.get("/{rapport_id}/pdf")
def get_rapport_pdf(rapport_id: int, db: Session = Depends(get_db), user: User = Depends(_lecture)) -> Response:
    rapport = RapportService(db).get_for(rapport_id, user)
    return Response(
        content=rapport_pdf(rapport.contenu, transmission=transmission_pdf(rapport), comptes_rendus=[CompteRenduOut.of(c, rapport).model_dump()
                                                              for c in _par_phase(rapport.comptes_rendus)]),
        media_type="application/pdf",
        headers=piece_jointe(f"{rapport.reference}.pdf"),
    )


@router.post("/{rapport_id}/synthese-ia", response_model=SyntheseIaOut)
def synthese_ia_rapport(
    rapport_id: int,
    data: DemandeIaLangueIn = DemandeIaLangueIn(),
    db: Session = Depends(get_db),
    user: User = Depends(_lecture),
) -> SyntheseIaOut:
    return SyntheseIaOut(**RapportService(db).synthese_ia(user, rapport_id, langue=data.langue))


# ---------------------------------------------------------------------- comptes rendus des PCF


@comptes_rendus_router.get("", response_model=list[CompteRenduOut])
def my_module_reports(db: Session = Depends(get_db), user: User = Depends(_pcf)) -> list[CompteRenduOut]:
    service = RapportService(db)
    return [CompteRenduOut.of(c, service.repo.of_plan(c.plan_id)) for c in service.comptes_rendus_de(user)]


@comptes_rendus_router.patch("/{cr_id}", response_model=CompteRenduOut)
def save_module_report(cr_id: int, data: CompteRenduIn, db: Session = Depends(get_db), user: User = Depends(_pcf)) -> CompteRenduOut:
    service = RapportService(db)
    cr = service.rediger(user, cr_id, data.model_dump(exclude_unset=True))
    return CompteRenduOut.of(cr, service.repo.of_plan(cr.plan_id))


@comptes_rendus_router.post("/{cr_id}/remettre", response_model=CompteRenduOut)
def hand_in_module_report(cr_id: int, data: CompteRenduIn, db: Session = Depends(get_db), user: User = Depends(_pcf)) -> CompteRenduOut:
    service = RapportService(db)
    cr = service.rediger(user, cr_id, data.model_dump(exclude_unset=True), remettre=True)
    return CompteRenduOut.of(cr, service.repo.of_plan(cr.plan_id))


@comptes_rendus_router.post("/{cr_id}/brouillon-ia", response_model=BrouillonIaOut)
def draft_module_report_ai(
    cr_id: int,
    data: DemandeIaLangueIn = DemandeIaLangueIn(),
    db: Session = Depends(get_db),
    user: User = Depends(_pcf),
) -> BrouillonIaOut:
    return BrouillonIaOut(**RapportService(db).brouillon_ia(user, cr_id, langue=data.langue))
