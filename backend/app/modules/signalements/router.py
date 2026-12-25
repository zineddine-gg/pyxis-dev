"""Routes HTTP des signalements et des alertes de module."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_current_user, require_permission
from app.core.access.permissions import Perm
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import BusinessRuleError
from app.core.pagination import Page
from app.modules.auth.models import User
from app.modules.hors_ligne.service import ACTION_ID, Envoi
from app.modules.signalements.referentiels import Statut
from app.modules.signalements.schemas import (
    ActionsIaIn,
    ActionsIaOut,
    AlerteModuleOut,
    ConfirmationIn,
    CorrectionTypeIn,
    DetailGroupeOut,
    MembreGroupeOut,
    RattachementIn,
    RejetIn,
    SignalementIn,
    SignalementOut,
    SuggestionIn,
    SuggestionOut,
)
from app.modules.signalements.service import SignalementService
from app.modules.signalements.storage import PhotoStorage

router = APIRouter(prefix="/api/signalements", tags=["Signalements"])
module_router = APIRouter(prefix="/api/module", tags=["Modules"])


def get_service(db: Session = Depends(get_db)) -> SignalementService:
    settings = get_settings()
    return SignalementService(db, PhotoStorage(settings.upload_dir, settings.max_photo_mb))


GROUPE_MAX = 300  # signalements d'une carte envoyés à l'écran (le total est toujours donné)


def _alerte(service: SignalementService, signalement, user: User) -> AlerteModuleOut:
    return AlerteModuleOut.of(signalement, service.resumes([signalement], user).get(signalement.id))


def _blank_to_none(value: str | None) -> str | None:
    return value if value not in (None, "") else None


@router.post("/suggerer", response_model=SuggestionOut)
def suggest(
    data: SuggestionIn,
    user: User = Depends(get_current_user),
    service: SignalementService = Depends(get_service),
) -> SuggestionOut:
    """Suggère automatiquement la catégorie et la gravité d'un incident (D10)."""
    return service.suggerer(data)


@router.post("/suggest", response_model=SuggestionOut, include_in_schema=False)
def suggest_alias(
    data: SuggestionIn,
    user: User = Depends(get_current_user),
    service: SignalementService = Depends(get_service),
) -> SuggestionOut:
    return service.suggerer(data)


def _envoi(cle: str | None, fait_le: str | None, envoye_le: str | None) -> Envoi | None:
    """Suite 11, tâche 86 : clé (UUID créé par le téléphone) et heures du téléphone (ISO 8601). Une valeur mal formée
    est refusée (422) : le téléphone garde le signalement et le montre au citoyen."""
    if not (cle or "").strip():
        return None
    if not ACTION_ID.match(cle.strip()):
        raise BusinessRuleError("Clé d'envoi du signalement invalide.")

    def heure(valeur: str | None) -> datetime | None:
        if not (valeur or "").strip():
            return None
        try:
            lue = datetime.fromisoformat(valeur.strip().replace("Z", "+00:00"))
        except ValueError:
            raise BusinessRuleError("Heure du signalement invalide.") from None
        return lue if lue.tzinfo else lue.replace(tzinfo=UTC)

    return Envoi(action_id=cle.strip().lower(), fait_le=heure(fait_le), envoye_le=heure(envoye_le))


@router.post("", response_model=SignalementOut, status_code=status.HTTP_201_CREATED)
def create(
    categorie: str = Form(...),
    # Suite 10, tâche 74 (décision 6) : facultative avec une photo.
    description: str = Form(""),
    commune_id: str | None = Form(None),
    adresse: str | None = Form(None),
    latitude: str | None = Form(None),
    longitude: str | None = Form(None),
    source_position: str | None = Form(None),
    nombre_personnes: int = Form(0),
    degats: list[str] = Form(default_factory=list),
    photo: UploadFile | None = File(None),
    # Suite 11, tâche 86 : signalement fait hors ligne, envoyé au retour du réseau (clé unique, heures du téléphone).
    cle_envoi: str | None = Form(None),
    fait_le: str | None = Form(None),
    envoye_le: str | None = Form(None),
    service: SignalementService = Depends(get_service),
    user: User = Depends(require_permission(Perm.SIGNALEMENT_CREER)),
) -> SignalementOut:
    """Crée le signalement et l'envoie aux modules de premier envoi de la commune. Avec `cle_envoi`, un envoi rejoué
    rend le signalement déjà créé (pas de doublon)."""
    # Formulaire multipart (à cause de la photo) : la validation passe par le même schéma que le JSON.
    has_photo = photo is not None and bool(photo.filename)
    try:
        data = SignalementIn(
            categorie=categorie,
            description=description,
            avec_photo=has_photo,
            commune_id=_blank_to_none(commune_id),
            adresse=_blank_to_none(adresse),
            latitude=_blank_to_none(latitude),
            longitude=_blank_to_none(longitude),
            source_position=_blank_to_none(source_position),
            nombre_personnes=nombre_personnes,
            degats=[d for d in degats if d],
        )
    except ValidationError as exc:
        first = exc.errors()[0]
        raise BusinessRuleError(str(first.get("msg", "Données invalides.")).removeprefix("Value error, ")) from None

    signalement = service.create(
        user,
        data,
        photo.file if has_photo else None,
        photo.content_type if has_photo else None,
        envoi=_envoi(cle_envoi, fait_le, envoye_le),
    )
    # Suite 5, tâche 33 : le signalement est enregistré et routé ; l'analyse de sa photo (si elle est activée) est
    # seulement programmée, dans une transaction à part, pour la tâche de fond. Une erreur ici ne change rien.
    if has_photo and service.photo_a_analyser(signalement):
        from app.modules.analyse_photo.service import programmer_sans_risque

        programmer_sans_risque(service.db, signalement)
    return SignalementOut.of(signalement)


@router.get("/mes", response_model=list[SignalementOut])
def mine(
    statut: Statut | None = None,
    page: Page = Depends(),
    service: SignalementService = Depends(get_service),
    user: User = Depends(require_permission(Perm.SIGNALEMENT_LIRE_PROPRES)),
) -> list[SignalementOut]:
    return [SignalementOut.of(s) for s in service.mine(user, statut, page.limit, page.offset)]


@router.get("/{signalement_id}", response_model=AlerteModuleOut | SignalementOut)
def detail(
    signalement_id: int,
    service: SignalementService = Depends(get_service),
    user: User = Depends(get_current_user),
) -> AlerteModuleOut | SignalementOut:
    signalement = service.lire(signalement_id, user)
    if signalement.auteur_id == user.id:
        return SignalementOut.of(signalement)
    service.marquer_lu(signalement, user)
    return _alerte(service, signalement, user)


@router.get("/{signalement_id}/groupe", response_model=DetailGroupeOut)
def groupe(
    signalement_id: int,
    service: SignalementService = Depends(get_service),
    user: User = Depends(require_permission(Perm.MODULE_ALERTES_LIRE)),
) -> DetailGroupeOut:
    """Signalements réunis sur une carte, pour les modules qui la voient : le principal, puis les autres du plus ancien
    au plus récent. Au-delà de `GROUPE_MAX`, les plus récents (ceux que le PCO n'a pas encore lus)."""
    principal, membres = service.groupe(signalement_id, user)
    return DetailGroupeOut(
        principal_id=principal.id, principal_reference=principal.reference, total=1 + len(membres),
        signalements=[MembreGroupeOut.of(s) for s in [principal, *membres[-(GROUPE_MAX - 1):]]],
    )


@router.post("/{signalement_id}/rattacher", response_model=AlerteModuleOut)
def rattacher(
    signalement_id: int,
    data: RattachementIn,
    service: SignalementService = Depends(get_service),
    user: User = Depends(require_permission(Perm.SIGNALEMENT_VALIDER)),
) -> AlerteModuleOut:
    """Même catastrophe : la carte à vérifier rejoint l'autre (PCO de la Protection civile)."""
    return _alerte(service, service.rattacher(signalement_id, data.principal_id, user), user)


@router.post("/{signalement_id}/detacher", response_model=AlerteModuleOut)
def detacher(
    signalement_id: int,
    service: SignalementService = Depends(get_service),
    user: User = Depends(require_permission(Perm.SIGNALEMENT_VALIDER)),
) -> AlerteModuleOut:
    """Autre catastrophe : le signalement quitte la carte et reprend la sienne, à vérifier."""
    return _alerte(service, service.detacher(signalement_id, user), user)


@router.post("/{signalement_id}/actions-ia", response_model=ActionsIaOut)
def actions_ia(
    signalement_id: int,
    data: ActionsIaIn,
    service: SignalementService = Depends(get_service),
    user: User = Depends(require_permission(Perm.MODULE_ALERTES_LIRE)),
) -> ActionsIaOut:
    """Propositions de mesures par l'IA (EQ02-385) ; consultatives, jamais appliquées."""
    return service.actions_ia(signalement_id, user, data.categorie, data.gravite)


@router.get("/{signalement_id}/photo", response_class=FileResponse)
def photo(
    signalement_id: int,
    service: SignalementService = Depends(get_service),
    user: User = Depends(get_current_user),
) -> FileResponse:
    return FileResponse(service.photo_path(signalement_id, user))


@router.post("/{signalement_id}/confirmer", response_model=AlerteModuleOut)
def confirm(
    signalement_id: int,
    data: ConfirmationIn,
    service: SignalementService = Depends(get_service),
    user: User = Depends(require_permission(Perm.SIGNALEMENT_VALIDER)),
) -> AlerteModuleOut:
    signalement = service.confirmer(signalement_id, user, data.gravite, data.motif, data.categorie)
    return _alerte(service, signalement, user)


@router.post("/{signalement_id}/rejeter", response_model=AlerteModuleOut)
def reject(
    signalement_id: int,
    data: RejetIn,
    service: SignalementService = Depends(get_service),
    user: User = Depends(require_permission(Perm.SIGNALEMENT_VALIDER)),
) -> AlerteModuleOut:
    signalement = service.rejeter(
        signalement_id, user, data.motif, data.nature, data.signalements_volontaires, data.version)
    return _alerte(service, signalement, user)


@router.post("/{signalement_id}/corriger-type", response_model=AlerteModuleOut)
def corriger_type(
    signalement_id: int,
    data: CorrectionTypeIn,
    service: SignalementService = Depends(get_service),
    user: User = Depends(require_permission(Perm.SIGNALEMENT_VALIDER)),
) -> AlerteModuleOut:
    """Suite 7, tâche 49 : le PCO de la Protection civile corrige le type (d'après la photo, un appel ou un constat)."""
    return _alerte(
        service, service.corriger_type(signalement_id, user, data.categorie, data.motif, data.precision), user
    )


@module_router.get("/alertes", response_model=list[AlerteModuleOut])
def module_alerts(
    statut: Statut | None = None,
    page: Page = Depends(),
    service: SignalementService = Depends(get_service),
    user: User = Depends(require_permission(Perm.MODULE_ALERTES_LIRE)),
) -> list[AlerteModuleOut]:
    """Alertes de son module et de son territoire (responsable, directeur)."""
    alertes = service.alertes_module(user, statut, page.limit, page.offset)
    resumes = service.resumes(alertes, user)
    return [AlerteModuleOut.of(s, resumes.get(s.id)) for s in alertes]
