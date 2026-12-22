"""Routes des évacuations (OC-12 C2, D28). Les droits (rôle et territoire) sont vérifiés par le service."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.access.dependencies import get_current_user
from app.core.database import get_db
from app.core.traduction import traduire_ar
from app.modules.auth.models import User
from app.modules.evacuations.anomalies_ia import AnomalieEvacuationIAService
from app.modules.evacuations.models import TYPES_EVACUATION_DECLENCHEMENT, AnomalieEvacuationIA
from app.modules.evacuations.schemas import (
    AnomalieEvacuationIAOut,
    AnomalieOut,
    CommuneOptionOut,
    DecisionIn,
    EvacuationIn,
    EvacuationNonFaiteIn,
    EvacuationOut,
    EvacuationPubliqueOut,
    LeveeIn,
    ModuleOptionOut,
    OptionsDeclenchementOut,
    OptionsEvacuationOut,
    RefusIn,
    SignalementAnomalieIn,
    TraitementAnomalieIn,
    VerificationAnomalieIAOut,
    VerifierAnomalieIAIn,
    ZoneOptionOut,
)
from app.modules.evacuations.service import EvacuationService, evacuations_publiques
from app.modules.organismes.repository import ModuleRepository
from app.modules.plans.schemas import PlanRef
from app.modules.territoires.schemas import TerritoireRef

plan_evacuations_router = APIRouter(prefix="/api/plans", tags=["Évacuations"])
evacuations_router = APIRouter(prefix="/api/evacuations", tags=["Évacuations"])
evacuations_ia_router = APIRouter(prefix="/api/anomalies-evacuation-ia", tags=["Évacuations"])
public_router = APIRouter(prefix="/api/public", tags=["Évacuations"])


@public_router.get("/evacuations", response_model=list[EvacuationPubliqueOut])
def public_evacuations(db: Session = Depends(get_db)) -> list[EvacuationPubliqueOut]:
    """BV-03 (décret 19-59, art. 16) : évacuations en cours des plans réels (route publique, lecture seule) : lieu à
    quitter, rayon, consignes et date. Rien sur les personnes ; jamais un exercice."""
    return [EvacuationPubliqueOut.of(e) for e in evacuations_publiques(db)]


def _out(service: EvacuationService, user: User, evacuations) -> list[EvacuationOut]:
    modules = {m.numero: m for m in ModuleRepository(service.db).list()}
    return [EvacuationOut.of(e, service, user, modules) for e in evacuations]


def _un(service: EvacuationService, user: User, evacuation) -> EvacuationOut:
    return _out(service, user, [evacuation])[0]


@plan_evacuations_router.get("/{plan_id}/evacuations", response_model=list[EvacuationOut])
def plan_evacuations(plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Évacuations du plan lisibles par le compte (l'autorité et la Protection civile : toutes ; un module prévenu :
    les évacuations décidées qui le concernent)."""
    service = EvacuationService(db)
    return _out(service, user, service.lister_plan(plan_id, user))


@plan_evacuations_router.get("/{plan_id}/evacuations/options", response_model=OptionsEvacuationOut)
def evacuation_options(plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Formulaire : modules (par défaut cochés), zones du référentiel du territoire du plan, communes."""
    service = EvacuationService(db)
    options = service.options(plan_id, user)
    plan = options["plan"]
    return OptionsEvacuationOut(
        plan=PlanRef.of(plan), role=options["role"],
        centre_latitude=plan.territoire.latitude, centre_longitude=plan.territoire.longitude,
        **_listes(service, options),
    )


@plan_evacuations_router.get("/evacuation-au-declenchement/options", response_model=OptionsDeclenchementOut)
def trigger_evacuation_options(type_code: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """L3 : formulaire de déclenchement du wali ou du P/APC (ou de son représentant) : ce type exige-t-il la zone
    d'évacuation, et quelles zones, communes et modules proposer."""
    service = EvacuationService(db)
    options = service.options_declenchement(user, type_code)
    territoire = options["territoire"]
    return OptionsDeclenchementOut(
        territoire=TerritoireRef.of(territoire), type_code=options["type"].code,
        au_declenchement=options["au_declenchement"], types_au_declenchement=sorted(TYPES_EVACUATION_DECLENCHEMENT),
        centre_latitude=territoire.latitude, centre_longitude=territoire.longitude, **_listes(service, options),
    )


def _listes(service: EvacuationService, options: dict) -> dict:
    ids_communes = {c.id for c in options["communes"]}
    return dict(
        modules=[ModuleOptionOut(**m) for m in options["modules"]],
        zones=[
            ZoneOptionOut(
                id=z.id, libelle=z.libelle, type_code=z.type_code, niveau=z.niveau, territoire=z.territoire.nom,
                territoire_id=z.territoire_id, territoire_type=z.territoire.type,
                # Zone de wilaya : communes du plan qu'elle concerne (seules choisissables) ; zone de commune : aucune
                # (la commune évacuée est la sienne).
                communes=sorted(service.surveillance.communes_de_la_zone(z) & ids_communes)
                if z.territoire.type == "wilaya" else [],
                latitude=z.latitude, longitude=z.longitude, rayon_m=z.rayon_m,
                territoire_latitude=z.territoire.latitude, territoire_longitude=z.territoire.longitude,
                etat_surveillance=z.etat_surveillance or "normale",
            )
            for z in options["zones"]
        ],
        communes=[CommuneOptionOut(id=c.id, nom=c.nom, latitude=c.latitude, longitude=c.longitude)
                  for c in options["communes"]],
    )


@plan_evacuations_router.post(
    "/{plan_id}/evacuations", response_model=EvacuationOut, status_code=status.HTTP_201_CREATED
)
def create_evacuation(
    plan_id: int, data: EvacuationIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    """L'autorité du plan décide directement une évacuation. L3 : la proposition par le PCO de la Protection civile
    est retirée (403)."""
    service = EvacuationService(db)
    return _un(service, user, service.creer(plan_id, user, data.model_dump()))


@evacuations_router.get("", response_model=list[EvacuationOut])
def list_evacuations(en_cours: bool = True, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Évacuations lisibles par le compte sur les plans de son territoire ; en cours (proposées ou décidées) par
    défaut."""
    service = EvacuationService(db)
    return _out(service, user, service.lister(user, en_cours))


@evacuations_router.get("/{evacuation_id}", response_model=EvacuationOut)
def get_evacuation(evacuation_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    service = EvacuationService(db)
    return _un(service, user, service.detail(evacuation_id, user))


@evacuations_router.post("/{evacuation_id}/decider", response_model=EvacuationOut)
def decide_evacuation(
    evacuation_id: int, data: DecisionIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    service = EvacuationService(db)
    return _un(service, user, service.decider(evacuation_id, user, data.model_dump()))


@evacuations_router.post("/{evacuation_id}/refuser", response_model=EvacuationOut)
def refuse_evacuation(
    evacuation_id: int, data: RefusIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    service = EvacuationService(db)
    return _un(service, user, service.refuser(evacuation_id, user, data.motif_code, data.precision))


@evacuations_router.post("/{evacuation_id}/lever", response_model=EvacuationOut)
def lift_evacuation(
    evacuation_id: int, data: LeveeIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    service = EvacuationService(db)
    return _un(service, user, service.lever(evacuation_id, user, data.motif_code, data.precision))


@evacuations_router.post("/{evacuation_id}/retirer", response_model=EvacuationOut)
def withdraw_evacuation(evacuation_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    service = EvacuationService(db)
    return _un(service, user, service.retirer(evacuation_id, user))


@evacuations_router.post("/{evacuation_id}/accuser-reception", response_model=EvacuationOut)
def acknowledge_evacuation(
    evacuation_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    service = EvacuationService(db)
    return _un(service, user, service.accuser(evacuation_id, user))


# ---------------------------------------------------------------------- L3 : « évacuation non faite »


@evacuations_router.post(
    "/{evacuation_id}/anomalies", response_model=AnomalieOut, status_code=status.HTTP_201_CREATED
)
def report_evacuation_not_done(
    evacuation_id: int, data: SignalementAnomalieIn, db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Le PCO ou le PCF de la Protection civile signale une évacuation en cours non faite ou pas commencée."""
    service = EvacuationService(db)
    return AnomalieOut.of(service.signaler(evacuation_id, user, data.model_dump()), service, user)


@evacuations_router.post("/anomalies/{anomalie_id}/traiter", response_model=AnomalieOut)
def treat_evacuation_anomaly(
    anomalie_id: int, data: TraitementAnomalieIn, db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """L'autorité du plan (ou son représentant) marque l'anomalie traitée, avec un motif prédéfini."""
    service = EvacuationService(db)
    return AnomalieOut.of(service.traiter(anomalie_id, user, data.motif_code, data.precision), service, user)


@plan_evacuations_router.get("/{plan_id}/anomalies-evacuation", response_model=list[AnomalieOut])
def plan_evacuation_anomalies(
    plan_id: int, ouvertes: bool = False, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    """Anomalies des évacuations du plan (badge de la console : `ouvertes=true`)."""
    service = EvacuationService(db)
    return [AnomalieOut.of(a, service, user) for a in service.anomalies_plan(plan_id, user, ouvertes)]


# ---------------------------------------------------------------------- IA3 : contrôle des évacuations par l'IA
# (loi 24-04, art. 3). Simple signalement au PCF : l'IA propose, elle ne décide rien. Chemins à part de L3.
# Lot 1 (18/12) : sur un plan d'exercice actif, l'IA d'aide est muette : le code de l'équipe IA n'est pas appelé
# (409 pour les actions, liste vide pour la lecture). Les droits de lecture du plan passent d'abord (404 comme avant).


def _ia_muette_sur_plan(service: AnomalieEvacuationIAService, plan_id: int, user: User) -> bool:
    plan = service._plan_lisible(plan_id, user)
    return bool(plan.exercice and plan.actif)


def _plan_exercice_actif(db: Session, plan_id: int | None) -> bool:
    from app.modules.plans.models import Plan

    plan = db.get(Plan, plan_id) if plan_id is not None else None
    return bool(plan is not None and plan.exercice and plan.actif)


def _refuser_ia_sur_exercice(service: AnomalieEvacuationIAService, plan_id: int, user: User) -> None:
    from app.modules.exercices.ia_muette import refuser_pendant_exercice

    refuser_pendant_exercice(_ia_muette_sur_plan(service, plan_id, user))


@plan_evacuations_router.get("/{plan_id}/anomalies-evacuation-ia", response_model=list[AnomalieEvacuationIAOut])
def list_plan_evacuation_anomalies_ia(
    plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    """Signalements IA d'anomalies d'évacuation du plan (autorité et Protection civile ; liste vide sinon)."""
    service = AnomalieEvacuationIAService(db)
    if _ia_muette_sur_plan(service, plan_id, user):
        return []
    return [AnomalieEvacuationIAOut.of(a, service, user) for a in service.lister_plan(plan_id, user)]


@plan_evacuations_router.post(
    "/{plan_id}/anomalies-evacuation-ia/non-faite", response_model=AnomalieEvacuationIAOut,
    status_code=status.HTTP_201_CREATED,
)
def declare_evacuation_non_faite_ia(
    plan_id: int, data: EvacuationNonFaiteIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    """La Protection civile déclare « évacuation non faite » ; l'IA signale l'anomalie au PCF (aucune action auto)."""
    service = AnomalieEvacuationIAService(db)
    _refuser_ia_sur_exercice(service, plan_id, user)
    anomalie = service.declarer_non_faite(plan_id, user, data.motif_code, data.precision, data.risque_loi_24_04)
    return AnomalieEvacuationIAOut.of(anomalie, service, user)


@plan_evacuations_router.post(
    "/{plan_id}/anomalies-evacuation-ia/verifier", response_model=VerificationAnomalieIAOut
)
def verify_plan_evacuation_anomaly_ia(
    plan_id: int, data: VerifierAnomalieIAIn | None = None, db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Contrôle IA (loi 24-04, art. 3) : détecte une évacuation manquante et la signale au PCF sans action auto."""
    service = AnomalieEvacuationIAService(db)
    _refuser_ia_sur_exercice(service, plan_id, user)
    res = service.verifier_plan(plan_id, user, data.risque_loi_24_04 if data else None)
    return VerificationAnomalieIAOut(
        anomalie_detectee=res["anomalie_detectee"],
        deja_signalee=res["deja_signalee"],
        anomalie=AnomalieEvacuationIAOut.of(res["anomalie"], service, user) if res["anomalie"] else None,
        raison=res["raison"],
        raison_ar=traduire_ar(res["raison"]),
        recommandation_humaine=res["recommandation_humaine"],
        recommandation_humaine_ar=traduire_ar(res["recommandation_humaine"]),
        risques_loi_24_04=res["risques_loi_24_04"],
        action_automatique=False,
        mention_gouvernance=res["mention_gouvernance"],
        mention_gouvernance_ar=traduire_ar(res["mention_gouvernance"]),
        sources=res["sources"],
    )


@evacuations_ia_router.get("", response_model=list[AnomalieEvacuationIAOut])
def list_evacuation_anomalies_ia(
    seulement_actives: bool = False, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    """Signalements IA d'anomalies d'évacuation sur les plans lisibles par le compte."""
    service = AnomalieEvacuationIAService(db)
    # Lot 1 : rien d'un plan d'exercice actif (l'IA d'aide est muette pendant l'exercice).
    return [AnomalieEvacuationIAOut.of(a, service, user) for a in service.lister(user, seulement_actives)
            if not _plan_exercice_actif(db, a.plan_id)]


@evacuations_ia_router.post("/{anomalie_id}/acquitter", response_model=AnomalieEvacuationIAOut)
def acknowledge_evacuation_anomaly_ia(
    anomalie_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    """Le PCF concerné prend connaissance du signalement IA d'anomalie d'évacuation."""
    service = AnomalieEvacuationIAService(db)
    anomalie = db.get(AnomalieEvacuationIA, anomalie_id)
    if anomalie is not None and _plan_exercice_actif(db, anomalie.plan_id):
        # Lot 1 : sur un plan d'exercice actif, l'IA d'aide est muette (409) ; les droits sont vus d'abord.
        from app.modules.exercices.ia_muette import refuser_pendant_exercice

        service._plan_lisible(anomalie.plan_id, user)
        refuser_pendant_exercice(True)
    return AnomalieEvacuationIAOut.of(service.acquitter(anomalie_id, user), service, user)
