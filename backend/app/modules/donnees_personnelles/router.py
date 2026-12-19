"""Suite 4, tâche 27 : routes des données personnelles (loi 25-11).

- `GET /api/confidentialite` (publique) : ce que la notice « Confidentialité » et les pages légales doivent afficher
  et qui vient des réglages (responsable du traitement, contact, durées de conservation ; éditeur, directeur de la
  publication, hébergeur et numéro de déclaration à l'autorité nationale, tâche 61).
- `GET /api/moi/donnees`, `GET /api/moi/donnees/export` : toutes les données du compte connecté (art. 34).
- `GET` et `POST /api/moi/demandes` : demandes de rectification ou d'effacement (art. 35).
- `/api/admin/demandes-droits` : suivi par l'administrateur de la wilaya (dix jours, art. 35).
- `/api/admin/violations` : registre des violations de données de la wilaya (art. 38 et 43).
"""

import json
from datetime import date, datetime

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_own_account, require_permission
from app.core.access.permissions import Perm
from app.core.config import get_settings
from app.core.database import get_db
from app.core.piece_jointe import piece_jointe
from app.modules.auth.models import User
from app.modules.donnees_personnelles import referentiel as ref
from app.modules.donnees_personnelles.models import DemandeDroits, ViolationDonnees
from app.modules.donnees_personnelles.service import DonneesService, ViolationService
from app.modules.plans.repository import PlanRepository

public_router = APIRouter(prefix="/api/confidentialite", tags=["Données personnelles"])
moi_router = APIRouter(prefix="/api/moi", tags=["Données personnelles"])
admin_router = APIRouter(prefix="/api/admin", tags=["Données personnelles"])


class Libelle(BaseModel):
    code: str
    fr: str
    ar: str


def _libelles(table: dict[str, tuple[str, str]]) -> list[Libelle]:
    return [Libelle(code=code, fr=fr, ar=ar) for code, (fr, ar) in table.items()]


class ConfidentialiteOut(BaseModel):
    # Vides : la notice affiche « à renseigner par l'administrateur ».
    responsable_traitement: str | None
    contact_donnees: str | None
    duree_signalements_mois: int
    duree_comptes_inactifs_mois: int
    duree_journal_mois: int
    duree_ip_journal_acces_jours: int
    delai_reponse_jours: int = ref.DELAI_REPONSE_JOURS
    # Suite 5, tâche 33 : la notice décrit l'analyse des photos seulement quand elle est active.
    analyse_photo_active: bool = False
    # Pages légales (tâche 61) : mentions légales et déclaration (vides : « à renseigner par l'administrateur »).
    editeur_application: str | None = None
    responsable_publication: str | None = None
    hebergeur: str | None = None
    numero_declaration_anpdp: str | None = None


class ReferentielOut(BaseModel):
    types: list[Libelle]
    motifs: dict[str, list[Libelle]]
    decisions: list[Libelle]
    motifs_refus: list[Libelle]
    natures_violation: list[Libelle]
    mesures_violation: list[Libelle]


@public_router.get("", response_model=ConfidentialiteOut)
def confidentialite(db: Session = Depends(get_db)) -> ConfidentialiteOut:
    sortie = ConfidentialiteOut.model_validate(PlanRepository(db).parametres(), from_attributes=True)
    sortie.analyse_photo_active = get_settings().analyse_photo_active
    return sortie


@public_router.get("/referentiel", response_model=ReferentielOut)
def referentiel() -> ReferentielOut:
    return ReferentielOut(
        types=_libelles(ref.TYPES_DEMANDE),
        motifs={t: _libelles(m) for t, m in ref.MOTIFS_DEMANDE.items()},
        decisions=_libelles(ref.DECISIONS),
        motifs_refus=_libelles(ref.MOTIFS_REFUS),
        natures_violation=_libelles(ref.NATURES_VIOLATION),
        mesures_violation=_libelles(ref.MESURES_VIOLATION),
    )


# ---------------------------------------------------------------------- le compte connecté
# Ouvert à tout compte, même sans rôle (D9) : chacun a droit à ses données (art. 34 et 35).


@moi_router.get("/donnees")
def mes_donnees(db: Session = Depends(get_db), user: User = Depends(get_own_account)) -> dict:
    return DonneesService(db).consulter(user)


@moi_router.get("/donnees/export")
def exporter(db: Session = Depends(get_db), user: User = Depends(get_own_account)) -> Response:
    donnees = DonneesService(db).consulter(user, export=True)
    return Response(
        content=json.dumps(donnees, ensure_ascii=False, indent=2),
        media_type="application/json",
        headers=piece_jointe("mes-donnees.json"),  # suite 4, tâche 31 : en-tête commun de la tâche 25
    )


class DemandeIn(BaseModel):
    type: str
    motif: str
    # Précision dictée ou saisie, en plus du motif (obligatoire pour « Autre »).
    precision: str | None = Field(default=None, max_length=1000)


class DemandeOut(BaseModel):
    id: int
    type: str
    motif: str
    precision: str | None
    etat: str
    cree_le: datetime
    echeance: datetime
    traitee_le: datetime | None
    motif_refus: str | None
    reponse_precision: str | None


@moi_router.get("/demandes", response_model=list[DemandeOut])
def mes_demandes(db: Session = Depends(get_db), user: User = Depends(get_own_account)) -> list[DemandeDroits]:
    return DonneesService(db).mes_demandes(user)


@moi_router.post("/demandes", response_model=DemandeOut, status_code=status.HTTP_201_CREATED)
def demander(data: DemandeIn, db: Session = Depends(get_db), user: User = Depends(get_own_account)) -> DemandeDroits:
    return DonneesService(db).demander(user, data.type, data.motif, data.precision)


# ---------------------------------------------------------------------- l'administrateur de la wilaya


class DemandeAdminOut(DemandeOut):
    demandeur_id: int
    demandeur: str
    commune: str | None
    en_retard: bool

    @classmethod
    def of(cls, d: DemandeDroits) -> "DemandeAdminOut":
        from app.modules.donnees_personnelles.purge import _aware

        fin = d.traitee_le or datetime.now(_aware(d.echeance).tzinfo)
        user = d.demandeur
        return cls(
            **DemandeOut.model_validate(d, from_attributes=True).model_dump(),
            demandeur_id=user.id, demandeur=user.nom_complet,
            commune=user.territoire.nom if user.territoire else None,
            en_retard=_aware(fin) > _aware(d.echeance),
        )


class DecisionIn(BaseModel):
    decision: str
    motif_refus: str | None = None
    precision: str | None = Field(default=None, max_length=1000)


class DecisionOut(BaseModel):
    demande: DemandeAdminOut
    # Effacement : signalements gardés parce qu'un plan non levé couvre leur commune (effacés après la levée).
    signalements_gardes: int = 0


@admin_router.get("/demandes-droits", response_model=list[DemandeAdminOut])
def demandes(
    etat: str | None = None, db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.DONNEES_GERER)),
) -> list[DemandeAdminOut]:
    return [DemandeAdminOut.of(d) for d in DonneesService(db).demandes_admin(user, etat)]


@admin_router.post("/demandes-droits/{demande_id}/decision", response_model=DecisionOut)
def decider(
    demande_id: int, data: DecisionIn, db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.DONNEES_GERER)),
) -> DecisionOut:
    demande, gardes = DonneesService(db).decider(user, demande_id, data.decision, data.motif_refus, data.precision)
    return DecisionOut(demande=DemandeAdminOut.of(demande), signalements_gardes=gardes)


class ViolationIn(BaseModel):
    date_violation: date
    nature: str
    nature_precision: str | None = Field(default=None, max_length=1000)
    personnes_touchees: int = Field(ge=0, le=10_000_000)
    mesures: list[str]
    mesures_precision: str | None = Field(default=None, max_length=1000)
    autorite_prevenue: bool = False
    autorite_prevenue_le: date | None = None


class ViolationOut(ViolationIn):
    id: int
    cree_le: datetime
    modifie_le: datetime


@admin_router.get("/violations", response_model=list[ViolationOut])
def violations(
    db: Session = Depends(get_db), user: User = Depends(require_permission(Perm.DONNEES_GERER))
) -> list[ViolationDonnees]:
    return ViolationService(db).lister(user)


@admin_router.post("/violations", response_model=ViolationOut, status_code=status.HTTP_201_CREATED)
def ajouter_violation(
    data: ViolationIn, db: Session = Depends(get_db), user: User = Depends(require_permission(Perm.DONNEES_GERER))
) -> ViolationDonnees:
    return ViolationService(db).ajouter(user, data.model_dump())


@admin_router.put("/violations/{violation_id}", response_model=ViolationOut)
def modifier_violation(
    violation_id: int, data: ViolationIn, db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.DONNEES_GERER)),
) -> ViolationDonnees:
    return ViolationService(db).modifier(user, violation_id, data.model_dump())
