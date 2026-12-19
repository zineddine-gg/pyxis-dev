"""Routes de la coordination de l'intervention : la Protection civile et tous les modules engagés (OC-12 C5, D31).

Sous le chemin des interventions ; une coordination se lit par l'identifiant du signalement confirmé (elle existe dès
la confirmation, avant toute intervention). Deux chemins, mêmes routes :
- `/api/interventions/coordination` : le chemin général, depuis l'élargissement à tous les modules engagés ;
- `/api/interventions/securite` : l'ancien chemin (module 2 seulement), gardé pour la compatibilité.
Ces routeurs doivent être déclarés AVANT celui des interventions : sinon `GET /api/interventions/coordination` serait
pris pour `GET /api/interventions/{intervention_id}`.
"""

from datetime import datetime

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from app.core.access.dependencies import require_permission
from app.core.access.permissions import Perm
from app.core.database import get_db
from app.core.pagination import Page
from app.modules.auth.models import User
from app.modules.coordination_securite.models import (
    CATEGORIE_DEFAUT,
    CATEGORIES,
    CONSIGNE_MAX,
    COTES,
    TEXTE_MAX,
    CoordinationSecurite,
    MessageSecurite,
)
from app.modules.coordination_securite.service import (
    ROLES_ECRITURE,
    SECOURS,
    STATUTS_ACTIFS,
    CoordinationSecuriteService,
    numero_auteur,
)
from app.modules.interventions.schemas import ModuleRef
from app.modules.signalements.models import Signalement
from app.modules.signalements.schemas import InterventionResume

router = APIRouter(prefix="/api/interventions/securite", tags=["Coordination de l'intervention"])
router_general = APIRouter(prefix="/api/interventions/coordination", tags=["Coordination de l'intervention"])

# Rayon du cercle : de 50 m à 10 km, comme le périmètre des renforts (OC-11).
RAYON_MIN, RAYON_MAX = 50, 10_000
# 13 modules au plus (art. 43 du décret 19-59).
DESTINATAIRES_MAX = 13


# ---------------------------------------------------------------------- entrées


class PerimetreIn(BaseModel):
    """Centre facultatif (par défaut le lieu du signalement), rayon en mètres, consigne courte facultative."""

    rayon_m: int = Field(ge=RAYON_MIN, le=RAYON_MAX)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    consigne: str | None = Field(default=None, max_length=CONSIGNE_MAX)

    @model_validator(mode="after")
    def _centre_complet(self):
        if (self.lat is None) != (self.lng is None):
            raise ValueError("Le centre du périmètre est incomplet.")
        return self


class MessageIn(BaseModel):
    """Texte (dicté ou choisi), type pris dans la liste, modules visés (numéros ; absent ou vide : tous)."""

    texte: str = Field(min_length=1, max_length=TEXTE_MAX)
    categorie: str = Field(default=CATEGORIE_DEFAUT, max_length=30)
    destinataires: list[int] | None = Field(default=None, max_length=DESTINATAIRES_MAX)

    @model_validator(mode="after")
    def _controles(self):
        if self.categorie not in CATEGORIES:
            raise ValueError("Type de message inconnu : choisissez-le dans la liste.")
        if self.destinataires and any(n < 1 or n > DESTINATAIRES_MAX for n in self.destinataires):
            raise ValueError("Numéro de module invalide.")
        return self


# ---------------------------------------------------------------------- sorties


class PersonneRef(BaseModel):
    """Nom seulement : pas de numéro ni d'adresse dans la coordination."""

    id: int
    nom_complet: str

    @classmethod
    def of(cls, u: User) -> "PersonneRef":
        return cls(id=u.id, nom_complet=u.nom_complet)


class AlerteRef(BaseModel):
    """L'alerte, sans l'identité du citoyen qui l'a envoyée."""

    id: int
    reference: str
    commune_id: int | None
    commune: str
    type_code: str | None
    type_libelle: str | None
    gravite: int | None
    statut: str
    latitude: float | None
    longitude: float | None
    decide_le: datetime | None
    # Lot 1 (18/12) : alerte d'exercice (marque « EXERCICE ») et son exercice du programme.
    exercice: bool = False
    exercice_id: int | None = None

    @classmethod
    def of(cls, s: Signalement) -> "AlerteRef":
        return cls(
            id=s.id, reference=s.reference, commune_id=s.commune_id, commune=s.commune, type_code=s.type_code,
            type_libelle=s.type_ref.libelle if s.type_ref else None, gravite=s.gravite, statut=s.statut,
            latitude=s.latitude, longitude=s.longitude, decide_le=s.decide_le, exercice=bool(s.exercice),
            exercice_id=s.exercice_id,
        )


class PerimetreOut(BaseModel):
    lat: float
    lng: float
    rayon_m: int
    consigne: str | None
    maj_le: datetime | None
    maj_par: PersonneRef | None

    @classmethod
    def of(cls, c: CoordinationSecurite | None) -> "PerimetreOut | None":
        if c is None or c.perimetre_rayon_m is None or c.perimetre_lat is None or c.perimetre_lng is None:
            return None
        return cls(
            lat=c.perimetre_lat, lng=c.perimetre_lng, rayon_m=c.perimetre_rayon_m, consigne=c.perimetre_consigne,
            maj_le=c.perimetre_maj_le, maj_par=PersonneRef.of(c.perimetre_maj_par) if c.perimetre_maj_par else None,
        )


class MessageOut(BaseModel):
    id: int
    cote: str
    cote_libelle: str
    # Module auteur (numéro seul pour un ancien message dont le module n'était pas enregistré).
    module_numero: int | None
    module: ModuleRef | None
    auteur: PersonneRef
    categorie: str
    categorie_libelle: str
    # Numéros des modules visés ; vide : tous les modules engagés.
    destinataires: list[int]
    texte: str
    cree_le: datetime


class ModuleEngageOut(BaseModel):
    module: ModuleRef
    # secours (Protection civile) | renfort | type (case « Intervention » du type) | securite (module 2 associé) |
    # intervention
    motif: str
    pco: list[PersonneRef]


class CoordinationResumeOut(BaseModel):
    signalement: AlerteRef
    module_securite: ModuleRef | None
    associe_le: datetime | None
    # « secours » (PCO de la Protection civile), « securite » (PCO du module 2), « module » (PCO d'un autre module
    # engagé) ou « lecture » (PCF, autorité).
    mon_role: str
    mon_module: ModuleRef | None
    peut_ecrire: bool
    peut_definir_perimetre: bool
    perimetre: PerimetreOut | None
    # Messages que le compte peut lire.
    messages: int
    dernier_message_le: datetime | None
    modules_engages_nb: int


class CoordinationOut(CoordinationResumeOut):
    modules_engages: list[ModuleEngageOut]
    pco_secours: list[PersonneRef]
    pco_securite: list[PersonneRef]
    # Interventions des modules sur cette alerte.
    interventions: list[InterventionResume]
    fil: list[MessageOut]


def _cote_libelle(m: MessageSecurite) -> str:
    if m.cote == SECOURS or m.module is None:
        return COTES.get(m.cote, m.cote)
    return f"PCO du module {m.module.numero} ({m.module.nom})"


def _message(m: MessageSecurite) -> MessageOut:
    categorie = m.categorie or CATEGORIE_DEFAUT
    return MessageOut(
        id=m.id, cote=m.cote, cote_libelle=_cote_libelle(m), module_numero=numero_auteur(m),
        module=ModuleRef.of(m.module) if m.module else None, auteur=PersonneRef.of(m.auteur),
        categorie=categorie, categorie_libelle=CATEGORIES.get(categorie, categorie),
        destinataires=list(m.destinataires or []), texte=m.texte, cree_le=m.cree_le,
    )


def _resume(
    service: CoordinationSecuriteService, user: User, s: Signalement, c: CoordinationSecurite | None, role: str
) -> dict:
    actif = s.statut in STATUTS_ACTIFS
    messages = service.fil(user, c)
    return dict(
        signalement=AlerteRef.of(s),
        module_securite=ModuleRef.of(service.securite) if service.securite else None,
        associe_le=c.associe_le if c is not None else None,
        mon_role=role,
        mon_module=ModuleRef.of(user.module) if user.module is not None else None,
        peut_ecrire=actif and role in ROLES_ECRITURE,
        peut_definir_perimetre=actif and role == SECOURS,
        perimetre=PerimetreOut.of(c),
        messages=len(messages),
        dernier_message_le=messages[-1].cree_le if messages else None,
        modules_engages_nb=len(service.modules_engages(s)),
    )


def _detail(
    service: CoordinationSecuriteService, user: User, s: Signalement, c: CoordinationSecurite | None, role: str
) -> CoordinationOut:
    return CoordinationOut(
        **_resume(service, user, s, c, role),
        modules_engages=[
            ModuleEngageOut(
                module=ModuleRef.of(m), motif=motif,
                pco=[PersonneRef.of(u) for u in service.pco_du_module(s, m)],
            )
            for m, motif in service.modules_engages(s)
        ],
        pco_secours=[PersonneRef.of(u) for u in service.pco_du_module(s, service.secours)],
        pco_securite=[PersonneRef.of(u) for u in service.pco_du_module(s, service.securite)],
        interventions=[
            InterventionResume(
                id=i.id, reference=i.reference, module_id=i.module_id, module_numero=i.module.numero,
                module_nom=i.module.nom, responsable=i.responsable.nom_complet, etat=i.etat,
            )
            for i in service.interventions(user, s, role)
        ],
        fil=[_message(m) for m in service.fil(user, c)],
    )


# ---------------------------------------------------------------------- routes (sur les deux chemins)


@router_general.get("", response_model=list[CoordinationResumeOut])
@router.get("", response_model=list[CoordinationResumeOut])
def list_coordinations(
    page: Page = Depends(),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.INTERVENTION_LIRE)),
) -> list[CoordinationResumeOut]:
    """Alertes confirmées où le compte coordonne (PCO d'un module engagé) ou qu'il peut lire."""
    service = CoordinationSecuriteService(db)
    return [
        CoordinationResumeOut(**_resume(service, user, s, c, role))
        for s, c, role in service.lister(user, page.limit, page.offset)
    ]


@router_general.get("/{signalement_id}", response_model=CoordinationOut)
@router.get("/{signalement_id}", response_model=CoordinationOut)
def coordination_detail(
    signalement_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.INTERVENTION_LIRE)),
) -> CoordinationOut:
    """Périmètre partagé, modules engagés et leurs PCO, interventions et fil commun (messages visibles du compte)."""
    service = CoordinationSecuriteService(db)
    return _detail(service, user, *service.lire(signalement_id, user))


@router_general.put("/{signalement_id}/perimetre", response_model=CoordinationOut)
@router.put("/{signalement_id}/perimetre", response_model=CoordinationOut)
def set_perimeter(
    signalement_id: int,
    data: PerimetreIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.INTERVENTION_GERER)),
) -> CoordinationOut:
    """La Protection civile pose ou modifie le périmètre de sécurité ; les PCO des modules engagés sont prévenus."""
    service = CoordinationSecuriteService(db)
    service.definir_perimetre(signalement_id, user, data.rayon_m, data.lat, data.lng, data.consigne)
    return _detail(service, user, *service.lire(signalement_id, user))


@router_general.post("/{signalement_id}/messages", response_model=CoordinationOut, status_code=status.HTTP_201_CREATED)
@router.post("/{signalement_id}/messages", response_model=CoordinationOut, status_code=status.HTTP_201_CREATED)
def post_message(
    signalement_id: int,
    data: MessageIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission(Perm.INTERVENTION_GERER)),
) -> CoordinationOut:
    """Message d'un PCO engagé à tous les modules engagés, ou à certains ; les PCO visés sont prévenus."""
    service = CoordinationSecuriteService(db)
    service.ecrire(signalement_id, user, data.texte, data.categorie, data.destinataires)
    return _detail(service, user, *service.lire(signalement_id, user))
